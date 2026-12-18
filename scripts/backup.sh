#!/usr/bin/env bash
# STUB. The real backup (encrypted, with a safe-restore drill and a systemd timer) is US-089 /
# ADR-026 in P11. It exists now only because REQ section 10 lists scripts/backup.sh.
# It deliberately does nothing so nobody mistakes an unencrypted copy for a backup.
echo "backup.sh is a stub until P11 (US-089, ADR-026): no backup was made." >&2
exit 64
