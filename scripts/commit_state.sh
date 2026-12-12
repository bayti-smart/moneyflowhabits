#!/usr/bin/env bash
set -e
git config user.name "moneyflow-bot"
git config user.email "moneyflow-bot@users.noreply.github.com"
git add -A data reports
git diff --cached --quiet && exit 0
git commit -m "$1"
for i in 1 2 3 4; do
  git pull --rebase --autostash origin "$GITHUB_REF_NAME" && git push origin "HEAD:$GITHUB_REF_NAME" && exit 0
  sleep 6
done
exit 1
