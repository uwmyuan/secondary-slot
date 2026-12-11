#!/bin/bash
# Run formal crace calibration for the three remaining algorithms sequentially.
# Sequential by design: all four target runners append to the same
# calibration_trials.csv, so concurrent processes could interleave rows.
# Resumable: crace keeps its own recovery state in <algo>/exec/logs.
set -u
CRACE="C:/ProgramData/anaconda3/Scripts/crace.exe"
BASE="c:/Users/admin/WorkBuddy/container/supplemental_evidence_20261201/03_configs/crace"

echo "START $(date -u +%Y-%m-%dT%H:%M:%SZ)"
for algo in ppo dqn ga; do
  echo "=== $algo START $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
  cd "$BASE/$algo" || exit 1
  "$CRACE" --scenario scenario.txt > formal_stdout.txt 2> formal_stderr.txt
  echo "$algo EXIT=$? $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  tail -6 formal_stdout.txt
done
echo "ALL_DONE $(date -u +%Y-%m-%dT%H:%M:%SZ)"
