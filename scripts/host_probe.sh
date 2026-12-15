#!/usr/bin/env bash
# Marvin reachability probe for paper-portfolio routines (5x Mode).
# Run this ON Marvin (machineId 394debd9-d085-43e0-b11a-c6d68039a7c6), once, at the start of a run.
# Prints exactly one line: MARVIN_OK or MARVIN_DOWN. Always exits 0.
# A hung SSD makes even "ls" block, so the check runs under a hard timeout (default 8 s).
# Works on macOS (no GNU timeout needed) and Linux.
# If the Marvin machine itself cannot be reached, the shell call fails or times out: treat that as MARVIN_DOWN.
#
# Usage: bash scripts/host_probe.sh [timeout_seconds]
# PAPER_PROBE_TARGET overrides the checked path (testing only).

TARGET="${PAPER_PROBE_TARGET:-/Volumes/Marvin SSD/Projects/paper-portfolio/.git}"
LIMIT="${1:-8}"

ls "$TARGET" >/dev/null 2>&1 &
pid=$!
# Watchdog: waits up to LIMIT seconds, then kills the listing if it is still running.
(
  end=$((SECONDS + LIMIT))
  while [ "$SECONDS" -lt "$end" ]; do
    kill -0 "$pid" 2>/dev/null || exit 0
    sleep 0.25
  done
  kill -9 "$pid" 2>/dev/null
) >/dev/null 2>&1 &
wpid=$!

if wait "$pid" 2>/dev/null; then
  kill "$wpid" 2>/dev/null
  echo MARVIN_OK
else
  echo MARVIN_DOWN
fi
exit 0
