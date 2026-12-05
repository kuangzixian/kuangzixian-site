#!/usr/bin/env bash
# Update 国家队动向 data, rebuild the site, deploy to Cloudflare Pages, and push the data commit.
# Run after each trading day (e.g. Tue–Sat 08:30 Asia/Shanghai). Safe to re-run.
#   bash scripts/guojiadui/deploy.sh          # deploy only when new data arrived
#   bash scripts/guojiadui/deploy.sh --force  # deploy even if nothing changed
# Uses the wrangler login on this machine (or CLOUDFLARE_API_TOKEN if set).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
DATA="data/guojiadui/flows.json"
FORCE="${1:-}"

echo "==> git pull origin main"
git pull --ff-only origin main

before="$(sha1sum "$DATA" 2>/dev/null | cut -d' ' -f1 || true)"
echo "==> Updating ETF flow data"
python3 scripts/guojiadui/update.py
after="$(sha1sum "$DATA" | cut -d' ' -f1)"

if [[ "$before" == "$after" && "$FORCE" != "--force" ]]; then
  echo "No new data; nothing to deploy."
  exit 0
fi

echo "==> Building"
python3 scripts/build_dist.py

echo "==> Deploying to Cloudflare Pages (kuangzixian, main)"
npx --yes wrangler pages deploy dist --project-name kuangzixian --branch main --commit-dirty=true

if ! git diff --quiet -- "$DATA"; then
  last="$(python3 -c 'import json;print(json.load(open("data/guojiadui/flows.json"))["dates"][-1])')"
  git add -- "$DATA"
  git commit -m "国家队动向: data through $last" -- "$DATA"
  git push origin main
fi
echo "Done."
