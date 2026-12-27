#!/usr/bin/env bash
# Run only from the disposable Actions checkout. The release is outside it.
set -euo pipefail
: "${GITHUB_RUN_ID:?}" "${GITHUB_RUN_ATTEMPT:?}" "${INCOMING_HISTORY:?}"
[[ $GITHUB_RUN_ID =~ ^[0-9]+$ && $GITHUB_RUN_ATTEMPT =~ ^[0-9]+$ ]]
[[ ${GITHUB_ACTIONS:-} == true ]]
test -z "$(git status --porcelain --untracked-files=no)"
ledger=data/history/public_history.json
branch="history/pending-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
test -f "$INCOMING_HISTORY"
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
for attempt in 1 2 3 4; do
  git fetch origin refs/heads/main
  git reset --hard FETCH_HEAD
  python -m white_list_archive.publishing.public_history \
    --ledger "$ledger" --merge "$INCOMING_HISTORY"
  if git diff --quiet -- "$ledger"; then
    echo 'All release evidence is already preserved.'
    exit 0
  fi
  git add -- "$ledger"
  git commit -m "Preserve approved aggregates from run $GITHUB_RUN_ID/$GITHUB_RUN_ATTEMPT"
  if [[ ${HISTORY_VIA_PR:-false} == true ]]; then break; fi
  if git push origin HEAD:refs/heads/main; then exit 0; fi
  # A ruleset can change after checkout. Retry only on an actual race.
  tip=$(git ls-remote --refs origin refs/heads/main | cut -f1)
  if [[ $tip == "$(git rev-parse HEAD^)" ]]; then break; fi
done
git push origin "HEAD:refs/heads/$branch"
echo "::warning::History queued on $branch. Integration on main is pending."
echo "Pending history PR from $branch at $(git rev-parse HEAD). See AGENTS.md." >> "$GITHUB_STEP_SUMMARY"
