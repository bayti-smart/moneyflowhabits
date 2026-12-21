#!/usr/bin/env bash
git config user.name "moneyflow-bot"
git config user.email "moneyflow-bot@users.noreply.github.com"
git add -A data reports
git diff --cached --quiet && exit 0
git commit -qm "$1"
for i in 1 2 3 4 5 6; do
  if git pull --rebase -X theirs origin "$GITHUB_REF_NAME" && git push origin "HEAD:$GITHUB_REF_NAME"; then exit 0; fi
  git rebase --abort 2>/dev/null
  sleep $((i * 5))
done
exit 1
