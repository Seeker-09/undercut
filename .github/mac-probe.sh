#!/usr/bin/env bash
# Runs the Mac's determinism probe (workflows/mac-probe.yml) and waits for it, starting it again while
# GitHub has no Mac free. GitHub cancels a job no machine takes within 15 minutes, which failed ci
# six times between 2026-12-23 and 24 with nothing wrong in the code. Only that is tried again: a Mac that took the
# job and did not pass it fails here at once. Writes run=<the run that passed> to GITHUB_OUTPUT.
# Needs REPO, REF, SHA and gh's GH_TOKEN. Tested by fit/tests/test_mac_probe.py.
set -euo pipefail

tries="${TRIES:-20}"  # 20 queues of 15 minutes: five hours, inside a job's six
pause="${PAUSE:-20}"  # seconds between looks

for ((try = 1; try <= tries; try++)); do
  if ! run="$(gh api -X POST "repos/$REPO/actions/workflows/mac-probe.yml/dispatches" \
    -f "ref=$REF" -f "inputs[sha]=$SHA" -F return_run_details=true -q .workflow_run_id)"; then
    echo "try $try: GitHub did not start the run"
    sleep "$pause"
    continue
  fi
  echo "try $try: https://github.com/$REPO/actions/runs/$run"
  # A look that fails (a network blip) is only looked at again; the job's own time limit ends it.
  until conclusion="$(gh api "repos/$REPO/actions/runs/$run" -q '.conclusion // ""')" && [ -n "$conclusion" ]; do
    sleep "$pause"
  done
  if [ "$conclusion" = success ]; then
    echo "run=$run" >> "$GITHUB_OUTPUT"
    exit 0
  fi
  until runner="$(gh api "repos/$REPO/actions/runs/$run/jobs" -q '.jobs[0].runner_name // ""')"; do
    sleep "$pause"
  done
  if [ "$conclusion" != cancelled ] || [ -n "$runner" ]; then
    echo "::error::The probe ended '$conclusion' on a Mac: https://github.com/$REPO/actions/runs/$run"
    exit 1
  fi
  echo "try $try: no Mac took it"
done
echo "::error::GitHub had no Mac free in $tries tries. Nothing is known to be wrong: re-run this job later."
exit 1
