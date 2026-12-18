#!/usr/bin/env node
// Observability hook for the Team Monitor dashboard.
// Appends one compact JSON line per Claude Code hook event to .claude/logs/events.jsonl.
// It NEVER blocks or fails a tool call: it always exits 0, even on errors.
'use strict';
const fs = require('fs');
const path = require('path');

const MAX_BYTES = 5 * 1024 * 1024; // rotate the log at 5 MB

function short(s, n = 160) {
  if (s == null) return undefined;
  s = String(s).replace(/\s+/g, ' ').trim();
  return s.length > n ? s.slice(0, n - 1) + '…' : s;
}

function rel(p, root) {
  if (!p) return undefined;
  try { const r = path.relative(root, p); return r && !r.startsWith('..') ? r.replace(/\\/g, '/') : p; } catch { return p; }
}

function summarize(e, root) {
  const ti = e.tool_input || {};
  switch (e.hook_event_name) {
    case 'PreToolUse':
    case 'PostToolUse': {
      const t = e.tool_name || '';
      if (t === 'Bash' || t === 'PowerShell') return short(ti.description || ti.command);
      if (['Read', 'Write', 'Edit', 'MultiEdit', 'NotebookEdit'].includes(t)) return rel(ti.file_path || ti.notebook_path, root);
      if (t === 'Grep' || t === 'Glob') return short(ti.pattern);
      if (t === 'Agent' || t === 'Task') return short(`${ti.subagent_type || 'agent'}: ${ti.description || ''}`);
      if (t === 'SendMessage') return short(`→ ${ti.to || ti.recipient || ''}: ${ti.message || ti.content || ti.summary || ''}`);
      if (t.startsWith('Task')) {
        const id = ti.taskId ?? ti.task_id ?? ti.id;
        if (t === 'TaskCreate') return short(`new task: ${ti.subject || ''}${ti.owner ? ' → ' + ti.owner : ''}`);
        if (id != null) return short(`task #${id}${ti.status ? ' → ' + ti.status : ''}${ti.owner ? ' (' + ti.owner + ')' : ''}`);
        return short(ti.subject || t);
      }
      if (t === 'WebSearch') return short(ti.query);
      if (t === 'WebFetch') return short(ti.url);
      if (t.startsWith('mcp__playwright')) return short(t.replace('mcp__playwright__', 'browser: ') + (ti.url ? ' ' + ti.url : ''));
      return short(JSON.stringify(ti), 120);
    }
    case 'TaskCreated':
    case 'TaskCompleted': return short(`#${e.task_id} ${e.task_subject || ''}`);
    case 'SubagentStop': return short(e.last_assistant_message, 200);
    case 'Notification': return short(e.message);
    case 'UserPromptSubmit': return short(e.prompt, 120);
    default: return undefined;
  }
}

let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => { raw += c; });
process.stdin.on('end', () => {
  try {
    const e = JSON.parse(raw || '{}');
    const root = process.env.CLAUDE_PROJECT_DIR || e.cwd || process.cwd();
    const dir = path.join(root, '.claude', 'logs');
    fs.mkdirSync(dir, { recursive: true });
    const file = path.join(dir, 'events.jsonl');
    try { if (fs.statSync(file).size > MAX_BYTES) fs.renameSync(file, file + '.1'); } catch { /* no file yet */ }

    const rec = {
      ts: new Date().toISOString(),
      event: e.hook_event_name,
      session: e.session_id,
      agent_id: e.agent_id,
      agent_type: e.agent_type,
      teammate: e.teammate_name,
      tool: e.tool_name,
      task_id: e.task_id,
      task_subject: e.task_subject,
      team: e.team_name,
      summary: summarize(e, root),
    };
    // Task tool calls (TaskCreate/TaskUpdate/...) carry status and owner changes for the task board
    const ti = e.tool_input || {};
    if (e.hook_event_name === 'PreToolUse' && /^Task(Create|Update)$/.test(e.tool_name || '')) {
      rec.task = {
        id: ti.taskId ?? ti.task_id ?? ti.id,
        subject: short(ti.subject, 140),
        status: ti.status,
        owner: ti.owner,
      };
    }
    Object.keys(rec).forEach((k) => rec[k] === undefined && delete rec[k]);
    fs.appendFileSync(file, JSON.stringify(rec) + '\n');
  } catch { /* never break Claude Code */ }
  process.exit(0);
});
setTimeout(() => process.exit(0), 3000); // safety net
