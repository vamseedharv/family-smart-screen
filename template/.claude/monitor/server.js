#!/usr/bin/env node
// Team Monitor - a zero-dependency local dashboard for the Claude Code agent team.
// Usage (from the project root):  node .claude/monitor/server.js   then open http://localhost:4317
// Reads: .claude/logs/events.jsonl (written by the log-event hook), ~/.claude/teams, ~/.claude/tasks,
//        .claude/agents/*.md, docs/approvals.md, docs/qa/bugs/*.md. Read-only. Binds to 127.0.0.1 only.
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');

const ROOT = path.resolve(process.argv[2] || process.env.CLAUDE_PROJECT_DIR || path.join(__dirname, '..', '..'));
const PORT = Number(process.env.MONITOR_PORT || 4317);
const LOG = path.join(ROOT, '.claude', 'logs', 'events.jsonl');
const HOME_CLAUDE = path.join(os.homedir(), '.claude');
const WORKING_WINDOW_MS = 90 * 1000;
const MAX_EVENTS = 6000;

function readLines(file, max) {
  try {
    const txt = fs.readFileSync(file, 'utf8');
    const lines = txt.split('\n').filter(Boolean);
    return lines.slice(-max).map((l) => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean);
  } catch { return []; }
}

function readJson(file) { try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return null; } }
function listDir(dir) { try { return fs.readdirSync(dir); } catch { return []; } }

function projectRoles() {
  return listDir(path.join(ROOT, '.claude', 'agents')).filter((f) => f.endsWith('.md')).map((f) => f.replace(/\.md$/, '')).sort();
}

function gates() {
  let txt = '';
  try { txt = fs.readFileSync(path.join(ROOT, 'docs', 'approvals.md'), 'utf8'); } catch { return []; }
  return txt.split('\n').filter((l) => /^\|\s*Gate\s*\d/i.test(l)).map((l) => {
    const c = l.split('|').map((s) => s.trim());
    return { gate: c[1], meaning: c[2], status: c[3] || 'Pending', date: c[4] || '' };
  });
}

function bugs() {
  const out = { open: 0, bySeverity: {}, list: [] };
  const dir = path.join(ROOT, 'docs', 'qa', 'bugs');
  for (const f of listDir(dir)) {
    if (!/^BUG-\d+.*\.md$/i.test(f)) continue;
    let t = ''; try { t = fs.readFileSync(path.join(dir, f), 'utf8'); } catch { continue; }
    const title = (t.match(/^#\s*(.+)$/m) || [])[1] || f;
    const sev = ((t.match(/Severity:\s*([A-Za-z]+)/) || [])[1] || 'Unknown');
    const status = ((t.match(/Status:\s*([A-Za-z ]+?)(\s*[·|]|$)/m) || [])[1] || 'Open').trim();
    const isOpen = !/^(Verified|Closed|Fixed)$/i.test(status);
    if (isOpen) { out.open++; out.bySeverity[sev] = (out.bySeverity[sev] || 0) + 1; }
    out.list.push({ file: f, title, severity: sev, status, open: isOpen });
  }
  return out;
}

function teamFiles(teamNames) {
  // Live team config + task list written by Claude Code for agent teams
  const members = [];
  const tasks = [];
  const teams = new Set(teamNames);
  // also pick up the most recently modified team dirs
  for (const d of listDir(path.join(HOME_CLAUDE, 'teams'))) {
    try { if (Date.now() - fs.statSync(path.join(HOME_CLAUDE, 'teams', d)).mtimeMs < 24 * 3600e3) teams.add(d); } catch {}
  }
  for (const team of teams) {
    const cfg = readJson(path.join(HOME_CLAUDE, 'teams', team, 'config.json'));
    if (cfg && Array.isArray(cfg.members)) {
      for (const m of cfg.members) members.push({ team, name: m.name, type: m.agentType || m.agent_type || m.type, model: m.model });
    }
    const tdir = path.join(HOME_CLAUDE, 'tasks', team);
    for (const f of listDir(tdir)) {
      if (!f.endsWith('.json')) continue;
      const t = readJson(path.join(tdir, f));
      if (!t || typeof t !== 'object') continue;
      tasks.push({
        team,
        id: String(t.id ?? f.replace(/\.json$/, '')),
        subject: t.subject || t.title || t.description || '(untitled)',
        status: t.status || 'pending',
        owner: t.owner || t.assignee || '',
        blockedBy: t.blockedBy || t.blocked_by || [],
      });
    }
  }
  return { members, tasks, teams: [...teams] };
}

function buildState() {
  const events = readLines(LOG, MAX_EVENTS);
  const now = Date.now();

  // Pass 1: learn names for agent ids and sessions
  const nameById = {}; const nameBySession = {}; const teamNames = new Set();
  for (const e of events) {
    if (e.team) teamNames.add(e.team);
    const nm = e.teammate || (e.event === 'SubagentStart' || e.event === 'SubagentStop' ? e.agent_type : undefined);
    if (nm) {
      if (e.agent_id) nameById[e.agent_id] = nm;
      else if (e.teammate) nameBySession[e.session] = e.teammate;
    }
    if (e.agent_id && e.agent_type && !nameById[e.agent_id]) nameById[e.agent_id] = e.agent_type;
  }
  // lead = most recent session that the human typed into and that isn't a known teammate
  let leadSession = null;
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i];
    if (!e.agent_id && !nameBySession[e.session] && (e.event === 'UserPromptSubmit' || e.event === 'SessionStart')) { leadSession = e.session; break; }
  }
  const nameOf = (e) => {
    if (e.agent_id) return nameById[e.agent_id] || `agent ${String(e.agent_id).slice(0, 6)}`;
    if (nameBySession[e.session]) return nameBySession[e.session];
    if (!leadSession || e.session === leadSession) return 'lead';
    return `lead (earlier session ${String(e.session || '').slice(0, 6)})`;
  };

  // Pass 2: aggregate per agent and derive task board from events
  const agents = {};
  const evTasks = {};
  const feed = [];
  const get = (n) => (agents[n] ||= { name: n, status: 'idle', toolCount: 0, tasksCompleted: 0, messages: 0, current: '', tool: '', lastEvent: '', lastTs: null, firstTs: null });

  for (const e of events) {
    const n = nameOf(e);
    const a = get(n);
    a.firstTs ||= e.ts; a.lastTs = e.ts; a.lastEvent = e.event;
    if (e.event === 'PreToolUse') {
      a.toolCount++; a.tool = e.tool || ''; a.current = e.summary || e.tool || '';
      if (e.tool === 'SendMessage') a.messages++;
      if (e.task && e.task.id != null) {
        const t = (evTasks[e.task.id] ||= { id: String(e.task.id), subject: '', status: 'pending', owner: '' });
        if (e.task.subject) t.subject = e.task.subject;
        if (e.task.status) t.status = e.task.status;
        if (e.task.owner) t.owner = e.task.owner;
      }
    }
    if (e.event === 'TaskCreated' && e.task_id != null) {
      const t = (evTasks[e.task_id] ||= { id: String(e.task_id), subject: '', status: 'pending', owner: '' });
      t.subject = e.task_subject || t.subject;
    }
    if (e.event === 'TaskCompleted' && e.task_id != null) {
      const t = (evTasks[e.task_id] ||= { id: String(e.task_id), subject: e.task_subject || '', status: 'pending', owner: '' });
      t.status = 'completed'; t.owner = t.owner || n; a.tasksCompleted++;
    }
    if (e.event === 'SubagentStart' && e.agent_id) { const s = get(nameById[e.agent_id] || e.agent_type || 'subagent'); s.kind = 'subagent'; }
    feed.push({ ts: e.ts, agent: n, event: e.event, tool: e.tool, summary: e.summary || e.task_subject || '' });
  }

  for (const a of Object.values(agents)) {
    const age = a.lastTs ? now - Date.parse(a.lastTs) : Infinity;
    if (a.lastEvent === 'Notification') a.status = 'waiting';
    else if (['TeammateIdle', 'Stop', 'SessionEnd'].includes(a.lastEvent)) a.status = 'idle';
    else if (a.lastEvent === 'SubagentStop') a.status = 'done';
    else a.status = age < WORKING_WINDOW_MS ? 'working' : 'idle';
    a.kind ||= a.name.startsWith('lead') ? 'lead' : 'teammate';
    a.ageSec = Number.isFinite(age) ? Math.round(age / 1000) : null;
  }

  // Roster: every role in .claude/agents shows up even before it is spawned
  for (const r of projectRoles()) if (!agents[r]) agents[r] = { name: r, status: 'not-started', kind: 'teammate', toolCount: 0, tasksCompleted: 0, messages: 0, current: '', ageSec: null };
  if (!agents.lead) agents.lead = { name: 'lead', status: 'not-started', kind: 'lead', toolCount: 0, tasksCompleted: 0, messages: 0, current: '', ageSec: null };

  const tf = teamFiles([...teamNames]);
  const tasks = tf.tasks.length ? tf.tasks : Object.values(evTasks);
  for (const m of tf.members) if (agents[m.name]) agents[m.name].model = m.model;

  const order = { waiting: 0, working: 1, idle: 2, done: 3, 'not-started': 4 };
  const agentList = Object.values(agents).sort((x, y) => (x.kind === 'lead' ? -1 : y.kind === 'lead' ? 1 : 0) || order[x.status] - order[y.status] || x.name.localeCompare(y.name));

  return {
    project: path.basename(ROOT),
    root: ROOT,
    now: new Date(now).toISOString(),
    logFound: fs.existsSync(LOG),
    teams: tf.teams,
    agents: agentList,
    tasks,
    taskSource: tf.tasks.length ? 'team task list' : 'hook events',
    feed: feed.slice(-400).reverse(),
    gates: gates(),
    bugs: bugs(),
  };
}

const HTML = path.join(__dirname, 'dashboard.html');
http.createServer((req, res) => {
  if (req.url.startsWith('/api/state')) {
    let body;
    try { body = JSON.stringify(buildState()); } catch (err) { res.writeHead(500); return res.end(String(err)); }
    res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
    return res.end(body);
  }
  if (req.url === '/favicon.ico') { res.writeHead(204); return res.end(); }
  if (req.url === '/' || req.url.startsWith('/index')) {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    return fs.createReadStream(HTML).pipe(res);
  }
  res.writeHead(404); res.end('not found');
}).listen(PORT, '127.0.0.1', () => {
  console.log(`Team Monitor for "${path.basename(ROOT)}" -> http://localhost:${PORT}`);
  console.log(`Reading ${LOG}`);
  console.log('Leave this window open. Ctrl+C to stop.');
});
