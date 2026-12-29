#!/usr/bin/env bash
# Runs the Mac's determinism probe (workflows/mac-probe.yml) and waits for it, starting it again while
# GitHub has no Mac free. GitHub cancels a job no machine takes within 15 minutes, which failed ci
# six times on 2026-12-23 and 24 with nothing wrong in the code. Only that is tried again: a Mac that
# took the job and did not pass it fails here at once. Writes run=<the run a Mac took> to GITHUB_OUTPUT
# and the run it waits on to RUNNER_TEMP/mac-run, for ci.yml to cancel if it is cancelled itself.
# Needs REPO, REF, SHA and gh's GH_TOKEN. Tested by fit/tests/test_mac_probe.py.
set -euo pipefail

tries="${TRIES:-20}"  # 20 queues of 15 minutes: five hours, inside a job's six
pause="${PAUSE:-20}"  # seconds between looks
refused=0

try=1
while ((try <= tries)); do
  if ! run="$(gh api -X POST "repos/$REPO/actions/workflows/mac-probe.yml/dispatches" \
    -f "ref=$REF" -f "inputs[sha]=$SHA" -F return_run_details=true -q .workflow_run_id)"; then
    refused=$((refused + 1))
    if ((refused == 10)); then
      echo "::error::GitHub would not start mac-probe.yml, ten times over; its answers are above"
      exit 1
    fi
    sleep $((pause * 3 * refused))
    continue
  fi
  refused=0
  echo "$run" > "$RUNNER_TEMP/mac-run"
  echo "try $try: https://github.com/$REPO/actions/runs/$run"
  # A look that fails (a network blip) is only looked at again; the job's own time limit ends it.
  until conclusion="$(gh api "repos/$REPO/actions/runs/$run" -q '.conclusion // ""')" && [ -n "$conclusion" ]; do
    sleep "$pause"
  done
  # The job says whether a Mac took it: the run says only "failure" either way.
  until job="$(gh api "repos/$REPO/actions/runs/$run/jobs" -q '.jobs[0] | [.conclusion, .runner_name // ""] | @tsv')"; do
    sleep "$pause"
  done
  IFS=$'\t' read -r ended runner <<< "$job"
  if [ "$ended" != cancelled ] || [ -n "$runner" ]; then
    echo "run=$run" >> "$GITHUB_OUTPUT"
    if [ "$conclusion" = success ]; then exit 0; fi
    echo "::error::The probe ended '$ended' on a Mac: https://github.com/$REPO/actions/runs/$run"
    exit 1
  fi
  echo "try $try: no Mac took it"
  try=$((try + 1))
done
echo "::error::GitHub had no Mac free in $tries tries. Nothing is known to be wrong: re-run this job later."
exit 1
