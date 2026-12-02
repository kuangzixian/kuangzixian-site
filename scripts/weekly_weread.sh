#!/usr/bin/env bash
# Weekly reading sync: fetch from WeChat Reading, rebuild, deploy to Cloudflare Pages, commit, push.
# Needs WEREAD_API_KEY in the environment and a working wrangler login (see docs/weread-sync.md).
# DRY=1 prints the steps without running them.
set -euo pipefail
cd "$(dirname "$0")/.."

run() { if [[ "${DRY:-}" == "1" ]]; then echo "+ $*"; else "$@"; fi; }

export CLOUDFLARE_ACCOUNT_ID="${CLOUDFLARE_ACCOUNT_ID:-5c671af519baf38ea22b836d9430674a}"

run git pull origin main
run python3 scripts/sync_weread.py        # exits non-zero (and stops here) if a category needs a translation
run python3 scripts/build_dist.py
run mkdir -p node_modules/.cache
run npx --yes wrangler pages deploy dist --project-name kuangzixian --branch main --commit-dirty=true

if [[ "${DRY:-}" == "1" ]]; then
  echo "+ git add -A && git commit -m 'Sync reading data from WeChat Reading' && git push origin main"
elif [[ -n "$(git status --porcelain)" ]]; then
  git add -A
  git commit -m "Sync reading data from WeChat Reading ($(date +%F))"
  git push origin main
else
  echo "No changes to commit."
fi
