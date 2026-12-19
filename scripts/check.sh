#!/usr/bin/env bash
# Verify the suite through its single port: the proxy, the sign-in in front of
# every tool, and each tool behind it, running the version this release pins.
#
#   ./scripts/check.sh              the suite installed here (SUITE_PORT from .env)
#   BASE=https://host:8080 ./scripts/check.sh  another one
#
# Over https, trusting the lab's certificate authority (certs/lab-suite-ca.crt),
# so the certificate is checked too: it must be valid for the name used here.
#
# Signed out, the proxy answers every tool page itself, by sending the visitor
# to sign in, so a page's redirect says nothing about the tool behind it. Each
# tool is therefore checked at its health route, the one address that reaches
# it without signing in, and its answer must be its own.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# A value from .env, read as text: the file is never run.
env_value() {
  [[ -f "$ROOT/.env" ]] || return 0
  sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$ROOT/.env" | tail -1 | tr -d "\r\"'"
}

SUITE_PORT="${SUITE_PORT:-$(env_value SUITE_PORT)}"

# With a university certificate (certs/.provided) the certificate names the
# server, not localhost, so https://localhost can never pass. The name on the
# certificate is used instead, still reaching this machine (--resolve), so the
# certificate is checked as visitors see it and a public DNS answer is not needed.
RESOLVE=()
if [[ -z "${BASE:-}" && -f "$ROOT/certs/.provided" && -r "$ROOT/certs/suite.crt" ]] && command -v openssl >/dev/null 2>&1; then
  cert_name="$(openssl x509 -in "$ROOT/certs/suite.crt" -noout -ext subjectAltName 2>/dev/null \
    | grep -o 'DNS:[^,[:space:]]*' | head -1 | cut -d: -f2)"
  if [[ -n "$cert_name" && "$cert_name" != \** ]]; then
    port="${SUITE_PORT:-8080}"
    if [[ "$port" == 443 ]]; then BASE="https://$cert_name"; else BASE="https://$cert_name:$port"; fi
    RESOLVE=(--resolve "$cert_name:$port:127.0.0.1" --resolve "$cert_name:80:127.0.0.1")
  fi
fi
BASE="${BASE:-https://localhost:${SUITE_PORT:-8080}}"
fail=0

# Every request trusts the lab's authority, or, with a university certificate
# (certs/.provided), the computer's own trusted ones.
CA="$ROOT/certs/lab-suite-ca.crt"
# On Windows (Git Bash) curl uses Schannel, which also asks for the
# certificate's revocation status. The lab's own authority publishes no
# revocation list, so that question can never be answered and every request
# fails (CERT_TRUST_REVOCATION_STATUS_UNKNOWN). The certificate is still checked
# against the lab's authority; only the revocation lookup is skipped.
CA_OPTS=()
if [[ -f "$CA" && ! -f "$ROOT/certs/.provided" ]]; then
  CA_OPTS=(--cacert "$CA")
  command curl --version 2>/dev/null | grep -qi schannel && CA_OPTS+=(--ssl-no-revoke)
fi
# Written so that an empty list is not "unbound" to bash before 4.4 (macOS has 3.2) under set -u.
curl() { command curl ${CA_OPTS[@]+"${CA_OPTS[@]}"} ${RESOLVE[@]+"${RESOLVE[@]}"} "$@"; }

ok()  { printf '  \033[32mok\033[0m   %-18s %s\n' "$1" "$2"; }
bad() { printf '  \033[31mFAIL\033[0m %-18s %s\n' "$1" "$2"; fail=1; }

# The version a component should be: an override in .env (MOCLO_VERSION and
# the like), else the pin in docker-compose.yml.
pinned() {
  local var="$1" image="$2" v
  v="${!var:-$(env_value "$var")}"
  [[ -n "$v" ]] || v="$(sed -n "s|.*/${image}:\${${var}:-\([^}]*\)}.*|\1|p" "$ROOT/docker-compose.yml" | head -1)"
  echo "$v"
}

# A route that must answer with this status code, as a browser asks for a page.
route() {
  local path="$1" want="$2" label="$3" code
  code="$(curl -s -o /dev/null -H 'Accept: text/html' -w '%{http_code}' "${BASE}${path}")"
  if [[ "$code" == "$want" ]]; then ok "$path" "$label ($code)"; else bad "$path" "$label (got $code, wanted $want)"; fi
}

# A page behind the sign-in: signed out, the proxy must send it to sign in.
gated() {
  local path="$1" label="$2" answer code where
  answer="$(curl -s -o /dev/null -H 'Accept: text/html' -w '%{http_code} %{redirect_url}' "${BASE}${path}")"
  code="${answer%% *}"; where="${answer#* }"
  if [[ "$code" == 302 && "$where" == *"/account/login?next="* ]]; then
    ok "$path" "$label: sends a signed-out visitor to sign in"
  else
    bad "$path" "$label: wanted a redirect to /account/login, got $code ${where:-}"
  fi
}

# A tool, reached through the proxy at its health route: healthy, and the
# version pinned, when the tool reports one.
tool() {
  local path="$1" label="$2" var="${3:-}" image="${4:-}" body want got
  body="$(curl -s -H 'Accept: application/json' "${BASE}${path}")"
  if [[ "$body" != *'"status":"healthy"'* && "$body" != *'"status": "healthy"'* ]]; then
    bad "$path" "$label is not answering healthy: ${body:-no answer}"
    return
  fi
  if [[ -z "$var" ]]; then ok "$path" "$label: healthy"; return; fi
  want="$(pinned "$var" "$image")"
  got="$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' <<<"$body")"
  if [[ -z "$want" || "$got" == "$want" ]]; then
    ok "$path" "$label: healthy, version ${got:-?}"
  else
    bad "$path" "$label: running version ${got:-?}, but this release pins $want (pull and restart it: ./install.sh)"
  fi
}

echo "Checking ${BASE}"
echo "The proxy and the sign-in:"
code="$(curl -s -o /dev/null -w '%{http_code}' "${BASE}/suite-health")"
if [[ "$code" == 200 ]]; then ok "https" "the certificate is trusted for ${BASE#https://}"
else bad "https" "no trusted https answer ($code): see docs/HTTPS.md, or run ./scripts/make-certs.sh"; fi
answer="$(command curl ${RESOLVE[@]+"${RESOLVE[@]}"} -s -o /dev/null -w '%{http_code} %{redirect_url}' "${BASE/https:/http:}/parts")"
if [[ "${answer%% *}" == 301 && "${answer#* }" == https://* ]]; then ok "http" "plain http goes on to https"
else bad "http" "plain http should be sent to https (got $answer)"; fi
route "/lab-suite-ca.crt"  200 "the lab's certificate, to trust, before signing in"
route "/suite-health"     200 "proxy"
route "/account/login"    200 "sign-in page"
route "/account/register" 200 "registration page"
gated "/"                 "landing page"
gated "/tools.json"       "tool list"
gated "/parts"            "MoClo pages"
gated "/editor/editor"    "Sequence Editor pages"
gated "/notebook/"        "Lab Notebook pages"
gated "/seeds/"           "Seed Bank pages"
gated "/stocks/"          "Lab Stocks pages"
gated "/booking/"         "Booking pages"
gated "/map/"             "Lab Map pages"
gated "/genome/"          "Genome Browser pages"
gated "/terminal/"        "HPC Terminal pages"
route "/editor"           301 "/editor goes to /editor/"
route "/notebook"         301 "/notebook goes to /notebook/"
route "/seeds"            301 "/seeds goes to /seeds/"
route "/stocks"           301 "/stocks goes to /stocks/"
route "/booking"          301 "/booking goes to /booking/"
route "/map"              301 "/map goes to /map/"
route "/genome"           301 "/genome goes to /genome/"
route "/terminal"         301 "/terminal goes to /terminal/"

echo "Each tool, behind the proxy:"
tool "/account/health"  "sign-in service"   SUITE_VERSION    lab-suite-portal
tool "/health"          "MoClo Library Tool"
tool "/editor/health"   "Sequence Editor"    EDITOR_VERSION   plasmid-editor
tool "/notebook/health" "Lab Notebook"      NOTEBOOK_VERSION lab-notebook
tool "/seeds/health"    "Seed Bank"         SEEDS_VERSION    seed-bank
tool "/stocks/health"   "Lab Stocks"        STOCKS_VERSION   lab-stocks
tool "/booking/health"  "Booking"           BOOKING_VERSION  lab-booking
tool "/map/health"      "Lab Map"           MAP_VERSION      lab-map
tool "/genome/health"   "Genome Browser"    GENOME_VERSION   genome-browser
tool "/terminal/health" "HPC Terminal"      TERMINAL_VERSION hpc-terminal
tool "/backup/health"   "backup console"    SUITE_VERSION    lab-suite-backup

# Inside the server, Docker says how this install's containers are. A health
# route answers from what the tool has already loaded, so a container whose
# files were taken from under it still looks healthy above: it fails only when
# it next opens a file (a lazy import, an export, a conversion), as when
# Docker's storage is moved or remounted under running containers. So each
# container must be running
# and able to list its own /usr/bin; `docker compose up -d --force-recreate`
# rebuilds the ones that cannot, and leaves the data volumes alone.
project="${COMPOSE_PROJECT_NAME:-$(env_value COMPOSE_PROJECT_NAME)}"
[[ -n "$project" ]] || project="$(sed -n 's/^name:[[:space:]]*//p' "$ROOT/docker-compose.yml" | head -1 | tr -d "\r\"'")"
if command -v docker >/dev/null 2>&1; then
  if ! containers="$(docker ps -a --filter "label=com.docker.compose.project=$project" \
      --filter "label=com.docker.compose.oneoff=False" --format '{{.Names}} {{.State}}' 2>/dev/null)"; then
    echo "Inside the server: skipped, Docker did not answer (run with sudo where Docker needs it)."
  elif [[ -n "$containers" ]]; then
    echo "Inside the server:"
    broken=0
    while read -r name state; do
      [[ -n "$name" ]] || continue
      if [[ "$state" != running ]]; then bad "$name" "not running ($state)"; continue; fi
      files="$(MSYS_NO_PATHCONV=1 docker exec "$name" ls -A /usr/bin 2>/dev/null | wc -l | tr -d ' ')"
      if [[ "${files:-0}" -gt 0 ]]; then ok "$name" "running, its files are there"
      else bad "$name" "running, but its own files are gone"; broken=1; fi
    done <<<"$(sort <<<"$containers")"
    # The file converter has no route through the proxy, so its health is asked here.
    state="$(docker inspect -f '{{.State.Health.Status}}' lab-converter 2>/dev/null)"
    if [[ "$state" == healthy ]]; then ok "converter" "file converter: healthy"
    else bad "converter" "file converter: ${state:-not running}"; fi
    if [[ "$broken" == 1 ]]; then
      echo "  A container without its files keeps serving what it had loaded, then fails." >&2
      echo "  Rebuild them from their images (the data volumes are kept):" >&2
      echo "    docker compose up -d --force-recreate" >&2
    fi
  fi
fi

if [[ "$fail" == 0 ]]; then
  echo "All routes answered."
else
  echo "Some checks failed; see 'docker compose ps' and 'docker compose logs <service>'." >&2
fi
exit "$fail"
