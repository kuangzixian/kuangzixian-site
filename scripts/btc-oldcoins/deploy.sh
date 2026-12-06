#!/usr/bin/env bash
# Update the BTC 老钱包 (dormant bitcoin) data, rebuild the site, deploy to Cloudflare Pages,
# and push the data commit. Safe to re-run; suggested every 3 hours.
#   bash scripts/btc-oldcoins/deploy.sh            # deploy only when new data arrived
#   bash scripts/btc-oldcoins/deploy.sh --force    # deploy even if nothing changed
# Extra args after the flag go to update.py, e.g. `deploy.sh "" --budget 1800`.
# Last stdout line is a one-line SUMMARY for alerting (largest new 10y+ event, early-miner spends).
# Exit codes: 0 ok (incl. "nothing new" and "another update is running"), non-zero on failure.
# Uses the wrangler login on this machine (or CLOUDFLARE_API_TOKEN if set).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
DATA="data/btc-oldcoins/oldcoins.json"
STAMP="scripts/btc-oldcoins/cache/last_deployed.sha1"
FORCE="${1:-}"
shift || true

echo "==> git pull origin main" >&2
git pull --ff-only origin main >&2

echo "==> Scanning new blocks" >&2
set +e
out="$(python3 scripts/btc-oldcoins/update.py "$@")"
rc=$?
set -e
summary="$(printf '%s\n' "$out" | grep '^SUMMARY:' | tail -1)"
if [[ $rc -eq 75 ]]; then
  # A long backfill is running; still publish whatever it has saved so far.
  summary="SUMMARY: busy (another update is running); publishing current snapshot"
elif [[ $rc -ne 0 ]]; then
  echo "${summary:-SUMMARY: FAILED update.py exit $rc}"
  exit "$rc"
fi

mkdir -p "$(dirname "$STAMP")"
now_sha="$(sha1sum "$DATA" | cut -d' ' -f1)"
last_sha="$(cat "$STAMP" 2>/dev/null || true)"
if [[ "$now_sha" == "$last_sha" && "$FORCE" != "--force" ]]; then
  echo "No new data; nothing to deploy." >&2
  echo "$summary"
  exit 0
fi

echo "==> Building" >&2
python3 scripts/build_dist.py >&2

echo "==> Deploying to Cloudflare Pages (kuangzixian, main)" >&2
npx --yes wrangler pages deploy dist --project-name kuangzixian --branch main --commit-dirty=true >&2
echo "$now_sha" > "$STAMP"

if ! git diff --quiet -- "$DATA" scripts/btc-oldcoins/labels.json 2>/dev/null || [[ -n "$(git ls-files --others --exclude-standard -- "$DATA")" ]]; then
  last="$(python3 -c 'import json;d=json.load(open("data/btc-oldcoins/oldcoins.json"));print(d["ranges"][-1][1])')"
  git add -- "$DATA" scripts/btc-oldcoins/labels.json
  git commit -q -m "BTC 老钱包: data through block $last" -- "$DATA" scripts/btc-oldcoins/labels.json
  git push -q origin main >&2
fi
echo "$summary"
