# ADR-020: `/media` authorization: same-origin fetch metadata or admin cookie, plus content-hash URLs
Date: 2026-12-10 · Status: Proposed (pending Gate 1) · Deciders: solution-architect, security-reviewer
Threat model: DF-18 · Controls: SEC-41 (Gate-P2; contract scheme fixed before the Gate 1 freeze), SEC-16, SEC-20

## Context
The T4 contract protected `/media/photos/{photo_id}/{variant}`, `/media/members/{member_id}/photo` and `/media/files/{media_item_id}` with `kioskClient`, which needs the `X-FC-Client` header. `<img>` and `<video>` elements **cannot send custom headers**, so the kiosk could not load media as written. The likely shortcut, exempting `/media` from auth, would make children's photos and member portraits public on the LAN from P11, and the IDs are sequential integers, so they are trivial to enumerate (DF-18).

## Options considered
1. **Exempt `/media`; rely on loopback-only binding.** Breaks the moment LAN binding is on (P11); rejected.
2. **Fetch every image with `fetch()` + header and render from a `blob:` URL.** Works, but costs memory and CPU on a Pi for full-screen photo transitions, defeats the browser cache, and complicates video Range requests.
3. **Signed, expiring URLs (HMAC token in the query).** Strong, but tokens leak through logs and copy-paste, and they need rotation and expiry handling in the UI.
4. **Fetch-metadata + loopback for the kiosk, the existing `fc_admin` cookie for admin, and an unguessable content hash in every URL.** Chromium sends `Sec-Fetch-Site` on every subresource load; the admin cookie (SameSite=Strict) is sent on same-origin `<img>` loads. The hash makes URLs non-enumerable and doubles as the cache key.

## Decision
Option 4. A dedicated scheme `mediaSameOrigin` in `openapi.yaml`, accepted **only** on `/media/*`:
- **Kiosk path:** TCP peer is loopback **and** `Host` is in the allow-list (ADR-017) **and** `Sec-Fetch-Site: same-origin` (or `none`, for a direct navigation in the kiosk). Any other value (`cross-site`, `same-site`) or a missing header → 401.
- **Admin path:** a valid `fc_admin` session cookie (kiosk Admin mode from P3; phone from P11).
- **Never public**, including on the LAN from P11. A LAN request without the cookie → 401.
- **Content-hash URLs.** Every `/media` URL the API returns carries `?h=<hash>` (hex, 16–64 chars, a truncated SHA-256 of the stored derivative). The server compares it with the stored hash; missing or mismatched → **404** (not 403, so existence is not revealed). The hash changes whenever the file changes, so responses are `Cache-Control: private, max-age=31536000, immutable`.
- **Resolution through the DB only (SEC-16).** `/media/{kind}/{id}` looks the file up by id; the path is server-generated under the data root and checked with `resolve()` + `is_relative_to(root)`. No client-supplied path exists in any schema.
- **Content type** comes from the DB and is never sniffed; `X-Content-Type-Options: nosniff` (SEC-20). Derivatives are re-encoded JPEG/WebP (ADR-022), so no SVG/HTML polyglot can be served.
- **Range** (only `/media/files`, local video/music): a single `bytes=start-[end]` range, ≤ 8 MiB per 206 response; multi-range or out-of-bounds → 416.
- **Pending uploads** are never served under `/media` until approved; admin review thumbnails are served only with `adminSession`.

## Consequences
- The kiosk keeps plain `<img src>` / `<video src>` with normal browser caching; no blob plumbing.
- `Sec-Fetch-Site` is a browser-set header, not a secret. A non-browser local process could forge it, but such a process is already on the device (out of scope per SA-3); LAN peers are stopped by the loopback condition and the cookie requirement, and enumeration is stopped by the hash.
- Every API payload that references media must include the hashed URL (for example `photo.url`, `member.photo_url`). Clients never build media URLs themselves.
- Firefox and Safari also send fetch metadata, so the phone admin path would work with them too, but it uses the cookie anyway.

## Verification (Gate-P2)
LAN request without the cookie → 401; kiosk `<img>` loads; wrong or missing `h` → 404; `Sec-Fetch-Site: cross-site` from loopback → 401; id enumeration with a valid-looking random hash → 404; content type equals the DB value; multi-range → 416.
