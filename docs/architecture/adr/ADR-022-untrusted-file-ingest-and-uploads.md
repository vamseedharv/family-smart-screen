# ADR-022: Untrusted file ingest: isolated decode worker, no client paths, phone upload code, USB import
Date: 2026-12-10 · Status: Proposed (pending Gate 1; upload auth pending human decision H-SEC-2 = PRD Q19; file types per PRD v0.4 A-25) · Deciders: solution-architect, security-reviewer (+ human for H-SEC-2)
Threat model: DF-04, AC-07, AC-08, AC-16, §5.7 · Controls: SEC-14 (Gate-P11), SEC-15 (Gate-P2; applies to P10, P11), SEC-16 (P1-B contract rule; Gate-P2 ingest), SEC-17 (Gate-P11)

## Context
Photos arrive from local folders (P2), USB sticks and phone uploads (P11) and, if approved, Google (P10). Image decoders (libjpeg, libwebp, libheif, Pillow's C code) have a history of memory-corruption bugs; libwebp CVE-2023-4863 is the reference case. ARCH v0.1 decoded "in a worker" thread **inside the backend process**, which holds `FC_SECRET_KEY` and the DB. PRD A-18 allowed uploads from any LAN peer without a PIN, so one crafted file from a guest phone could become code execution as `fc` (DF-04). Upload floods could fill the SD card and stop reminder writes. Symlinks and FIFOs on a USB stick or in a photo folder can point at `family.db` (AC-16).

## Options considered
1. **Decode in a thread of the backend process with Pillow's bomb limit.** Fast; one decoder bug exposes all secrets.
2. **Decode in a separate, short-lived, sandboxed worker process.** Small cost per batch; a decoder bug lands in a process with no secrets, no network and rlimits.
3. **Refuse all untrusted formats except baseline JPEG.** Narrower surface, but phones and folders also produce PNG and WebP. (PRD A-25 settles the middle ground: JPEG, PNG and WebP; HEIC rejected.)

For uploads: (A) a one-time upload code shown on the kiosk; (B) no PIN, as in PRD A-18.

## Decision
**Allowed formats (all sources: folders, USB, upload, admin member photo; PRD A-25):** JPEG, PNG, WebP, by magic bytes. Folder and USB scans skip other files and log a count; uploads report a per-file code.

**Decode isolation (SEC-15), option 2, for every source.**
- **On the Pi (DF-24 fix, Gate-P2):** decoding runs in a **separate system user `fc-decode`** through a socket-activated systemd unit pair (ADR-018): `fc-decode.socket` (a Unix socket at `/run/family-companion/decode.sock`, mode 0660, group `fc`, `Accept=yes`) and `fc-decode@.service` (one short-lived process per connection). The backend opens the file itself (it owns the data and the photo roots), **streams the bytes** over the socket with a small header (declared format, size), and receives the re-encoded derivatives back over the same socket; it then writes them into place. The worker therefore needs **no filesystem access to data at all**:
  - `User=fc-decode` (no groups), `InaccessiblePaths=/var/lib/family-companion /etc/family-companion /home`, no `ReadWritePaths` (only `PrivateTmp`), `ProtectSystem=strict`, `PrivateNetwork=yes`, `RestrictAddressFamilies=AF_UNIX`, `IPAddressDeny=any`, `NoNewPrivileges`, empty capabilities, `SystemCallFilter=@system-service`, `MemoryMax=768M`, `CPUQuota=100%`, `RuntimeMaxSec=30`, `LimitCORE=0`, plus the input limits below. The environment holds no secrets.
  - The backend side caps the input stream (30 MB per file), times out after 30 s, and treats any malformed reply as `upload.decode_failed`.
  - This closes DF-24: a decoder exploit runs as a user that cannot read `backend.env`, `family.db`, photos or the network, and dies within 30 s.
- **In dev and CI (Windows/Linux/macOS):** the same protocol runs over a local `subprocess` with a clean environment and rlimits where the OS supports them. Same uid, so no secret isolation; acceptable because dev data is synthetic. The protocol is identical, so the tests exercise the real code path.
- Alternative kept viable (if the human rejects a fifth user, PRD Q29): the same-uid worker confined with Landlock (Linux ≥ 5.13; Bookworm's 6.x kernel has it) so it can read only its stdin/socket and write nothing. Same protocol, no extra user.
- In the worker: `Image.open(fp, formats=ALLOWED)`; `Image.MAX_IMAGE_PIXELS = 50_000_000` with `DecompressionBombWarning` raised as an error; first frame only; reject any side > 12 000 px. **Re-encode** every derivative to JPEG or WebP and **strip EXIF, XMP and GPS**; only `taken_at` and orientation are parsed into the DB. OpenCV (P10) receives only decoded numpy arrays, never `cv2.imread` on untrusted files.
- The worker runs under the heavy-task arbiter's `image` lease (ADR-008), so it never competes with STT or the LLM; reminders never wait on it.

**No client-supplied paths (SEC-16).**
- No request schema contains a filesystem path (`*_path`, `local_path`); local media references are ids. This is a **contract rule from P1** and is checked by a contract test.
- All paths are server-generated under `FC_DATA_DIR` or the configured photo and media roots; every file operation does `resolve()` + `is_relative_to(root)`.
- Ingest and import use `os.scandir` with `follow_symlinks=False`; they skip symlinks, hidden files, FIFOs and device files; depth ≤ 8.

**Phone upload (SEC-14, Gate-P11) — pending human decision H-SEC-2**
- **Option A (recommended, designed for):** `POST /api/v1/upload-codes` (kiosk or admin) shows a one-time 6-digit code / QR on the kiosk, valid 15 minutes. `POST /api/v1/uploads/session` (public, JSON, Origin-checked) exchanges it for an upload-only cookie `fc_upload` (`HttpOnly; SameSite=Strict; Path=/api/v1/uploads`, 15 min). `POST /api/v1/uploads/photos` requires `uploadToken`. Codes are single-use; 5 wrong codes from one client address → that address is blocked for 5 min (429), separate from the admin PIN lockout (PRD US-085).
- **Option B (kept viable):** keep PRD A-18. `uploadPhotos` becomes `x-auth: public`, the two code endpoints are dropped, and DF-04 is accepted with the limits and isolation below only. No other contract change.
- Both options: ≤ 30 MB per file, ≤ 20 files per request, ≤ 60 files per hour per IP; Pending quota (500 files / 2 GB); a free-space floor (reject with 507 if the data partition has < 1 GB or < 10 % free) so uploads can never starve reminder writes; magic-byte allow-list **JPEG, PNG, WebP** for every source (PRD A-25); **HEIC is rejected** with `upload.heic_not_supported` and a guidance message (phone camera "Most Compatible" / share as JPEG); no SVG, GIF or TIFF; bodies streamed to disk; server-generated names in a staging directory outside any served path; Pending thumbnails shown only in admin; Pending never on the kiosk (US-083).

**USB import (SEC-17, Gate-P11).**
- Mounting goes through a narrow helper (a udisks2 polkit rule for `fc`, or one root-owned script with a single sudoers line) with `ro,nosuid,nodev,noexec`, filesystem types vfat/exfat/ext4/ntfs3 only. No desktop auto-open. Import starts only on an admin action (`POST /admin/photos/import/usb`).
- Caps: 5 000 files, per-file size, total size. Files are copied to staging, then go through the decode worker. Unmount after import.

## Consequences
- A decoder exploit runs as `fc-decode`, in a process that cannot read the Fernet key, the DB, photos or env files, has no network and lives at most 30 s (DF-24 closed by design; verify at Gate-P2).
- Socket activation starts one worker process per file or batch, costing about 100–300 ms on a Pi; derivatives are generated in batches under the `image` lease, so this is off every latency path.
- HEIC is out (A-25), so no `pillow-heif`/libheif decoder ships: a smaller decoder surface. Adding HEIC later is a PRD change plus one allow-list entry and one optional dependency, with no other contract change.

## Verification
Gate-P2: the malicious-image corpus (decompression bomb, truncated, polyglot JPEG/HTML, oversize dimensions, animated) is rejected or neutralised with the worker killed by its rlimit and the backend unaffected; derivatives have no EXIF/GPS; a symlink in a photo folder pointing at `family.db` is skipped; path-traversal suite green. Gate-P11: upload limits, free-space floor (507), code single-use and lockout, USB mount options (`findmnt`).

## Amendment 2026-12-10 (T6.1, threat model v1.1)
- **DF-24 (Medium, Gate-P2):** the worker now runs as the separate user `fc-decode` via `fc-decode.socket` + `fc-decode@.service`, receiving bytes over a Unix socket instead of reading files, with no access to the data dir, env files or network (see "Decode isolation" above). This adds a fifth system user; PRD Q29 (H-SEC-11) should say five users. Landlock confinement of a same-uid worker is the documented alternative.
