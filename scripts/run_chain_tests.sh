#!/usr/bin/env bash
# W5-13 / W5-22: run the T3 functional and T4 security suites and write the JUnit file.
#
#   bash scripts/run_chain_tests.sh                       # Anvil (registered network)
#   bash scripts/run_chain_tests.sh ethereum:local:test   # EthTester, pilot only (no Anvil needed)
#
# Run inside environment 2 (WSL, ~/gp-chain). The JUnit file records git_commit, run_type,
# run_date and network as testsuite properties (tests/conftest.py). Only a clean checkout of the
# m2-freeze tag on Anvil is final and goes to results/raw/T3_T4_tests.xml: that is the registered
# run (Week 5 plan, W5-13). Every other run is a pilot and goes to results/logs/pilot/.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/gp-chain/bin:$PATH"

NETWORK="${1:-ethereum:local:foundry}"
COMMIT="$(git rev-parse --short=7 HEAD)"
if git tag --points-at HEAD | grep -qx m2-freeze \
   && [ -z "$(git status --porcelain --untracked-files=no)" ] \
   && [ "$NETWORK" = "ethereum:local:foundry" ]; then
  RUN_TYPE=final
  JUNIT=results/raw/T3_T4_tests.xml
else
  RUN_TYPE=pilot
  JUNIT="results/logs/pilot/T3_T4_tests_${COMMIT}.xml"
fi

mkdir -p results/raw results/logs/pilot
LOG="results/logs/T3_T4_tests_${RUN_TYPE}_${COMMIT}.log"
TESTS=(tests/test_T3_functional.py)
[ -f tests/test_T4_security.py ] && TESTS+=(tests/test_T4_security.py)

echo "T3/T4 suite | commit ${COMMIT} | ${RUN_TYPE} | ${NETWORK} | -> ${JUNIT}" | tee "$LOG"
ape test "${TESTS[@]}" --network "$NETWORK" \
  --junitxml="$JUNIT" \
  -o junit_suite_name="T3_T4_${RUN_TYPE}_${COMMIT}" \
  --hypothesis-seed=20261125 -p no:warnings -rA 2>&1 | tee -a "$LOG"
