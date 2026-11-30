#!/usr/bin/env bash
# Repair MoClo parts whose stored sequence is not the DNA they describe.
#
# Until MoClo 1.25.1, a finished Level 1 plasmid registered as a part, and the
# Guide Designer's Level 0 guide modules, were stored as whole plasmids under
# the overhangs of the fragment they release. The fix stops new ones being
# written; this repairs the ones already in the library.
#
#   ./scripts/repair-moclo-parts.sh           # dry run: says what it would change
#   ./scripts/repair-moclo-parts.sh --apply   # writes, after backing the parts db up
#
# Runs inside the running MoClo container, so it uses the tool's own digest and
# the live databases. Deploy MoClo 1.25.1 or newer first.
set -euo pipefail

cd "$(dirname "$0")/.."

if ! docker compose ps --status running --services 2>/dev/null | grep -qx moclo; then
    echo "The moclo service is not running. Start the suite first: ./install.sh --yes" >&2
    exit 1
fi

if [ "${1:-}" = "--apply" ]; then
    echo "Backing the suite up first, so there is a way back from this."
    docker compose run --rm backup now
    echo
fi

# The script is piped in: the image carries the application, not this repository.
docker compose exec -T moclo python - "$@" < scripts/repair_moclo_parts.py
