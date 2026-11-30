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

# The container is asked about by name rather than through `docker compose ps
# --status running --services`, which needs a newer Compose than some hosts
# have: on an older one it prints nothing and this script refused to run on a
# suite that was up. The name is fixed by container_name in docker-compose.yml.
MOCLO_CONTAINER=moclo-library-tool
if [ "$(docker inspect -f '{{.State.Running}}' "$MOCLO_CONTAINER" 2>/dev/null)" != "true" ]; then
    echo "The MoClo container ($MOCLO_CONTAINER) is not running." >&2
    echo "Start the suite first, then run this again:  ./install.sh --yes" >&2
    exit 1
fi

if [ "${1:-}" = "--apply" ]; then
    echo "Backing the suite up first, so there is a way back from this."
    docker compose run --rm backup now
    echo
fi

# The script is piped in: the image carries the application, not this repository.
docker exec -i "$MOCLO_CONTAINER" python - "$@" < scripts/repair_moclo_parts.py
