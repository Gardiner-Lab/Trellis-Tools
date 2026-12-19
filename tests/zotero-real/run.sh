#!/bin/bash
# The Zotero plugin in a real Zotero, in a throwaway profile and data folder (your own library is not
# touched; a Zotero window opens while it runs). A test plugin (driver/) adds two references and a
# note, uses the right-click menu and the settings pane, connects (confirming the code as user ana),
# sends, and disconnects, then quits Zotero. Results and screenshots go to the output folder.
#
#   tests/zotero-real/run.sh https://127.0.0.1:18449 path/to/lab-suite-ca.crt [output folder]
#
# The suite needs a user ana / ana-password-1. Zotero must not be running.
#
# With TRELLIS_TEST_BROWSER=1 it also checks the notebook's Cite button: while Zotero is connected, its
# web server answers on 127.0.0.1:23119, the driver writes cite-ready in the output folder and waits
# (up to 5 minutes) for cite-done, so a browser test can search this library from the notebook page.
set -euo pipefail
SUITE=${1:?suite address}; CA=${2:?the lab CA certificate (PEM)}; OUT=${3:-$(mktemp -d)}
HERE=$(cd "$(dirname "$0")" && pwd); PLUGIN="$HERE/../../portal/plugins/zotero"
ZOTERO=${ZOTERO:-/Applications/Zotero.app/Contents/MacOS/zotero}
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/profile/extensions" "$WORK/data" "$WORK/plugin" "$OUT"
cp -R "$PLUGIN/." "$WORK/plugin/"; rm -f "$WORK/plugin/updates.json"
echo "$WORK/plugin/" > "$WORK/profile/extensions/trellis-zotero@gardiner-lab.github.io"
echo "$HERE/driver/" > "$WORK/profile/extensions/trellis-zotero-test@local.test"
for p in '"extensions.autoDisableScopes", 0' '"extensions.enabledScopes", 15' '"extensions.update.enabled", false' \
  '"app.update.enabled", false' '"app.update.auto", false' '"extensions.zotero.firstRun2", false' \
  '"extensions.zotero.firstRunGuidance", false' '"extensions.zotero.sync.autoSync", false' \
  '"extensions.zotero.automaticScraperUpdates", false' '"extensions.zotero.reportTranslationFailure", false' \
  '"extensions.zotero.retractions.enabled", false' '"extensions.zotero.httpServer.enabled", true' \
  '"datareporting.policy.dataSubmissionEnabled", false'; do echo "user_pref($p);" >> "$WORK/profile/user.js"; done
export TRELLIS_TEST_OUT="$OUT" TRELLIS_TEST_SUITE="$SUITE" TRELLIS_TEST_BROWSER="${TRELLIS_TEST_BROWSER:-}"
TRELLIS_TEST_CA=$(openssl x509 -in "$CA" -outform DER | base64 | tr -d '\n'); export TRELLIS_TEST_CA
"$ZOTERO" --profile "$WORK/profile" -datadir "$WORK/data" -no-remote -ZoteroDebugText > "$OUT/zotero.log" 2>&1 &
ZP=$!; ( sleep 600; kill $ZP 2>/dev/null && echo "Zotero did not finish in 10 minutes" ) & W=$!; disown $W
wait $ZP || true; kill $W 2>/dev/null || true
python3 - "$OUT/results.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
bad = [r for r in d['results'] if not r['ok']]
for r in d['results']:
    print('ok  ' if r['ok'] else 'FAIL', r['name'])
print(f"{len(d['results'])} checks, {len(bad)} failed")
sys.exit(1 if bad else 0)
PY
