"""
Which cassettes and plasmids were built from a part that held a whole plasmid.

scripts/repair-moclo-parts.sh repairs the PARTS. Anything already assembled
from a broken one keeps what was spliced into it — a backbone it should never
have had, and the recognition sites that came with it — because an assembly is
stored as the sequence it produced, not recomputed from its parts.

This reads the databases and says nothing about them; it changes nothing.

    sudo docker exec -i moclo-library-tool python - < scripts/list_affected_constructs.py

What counts as wrong depends on what the thing is:

  * a cassette is a chain of released inserts, so it carries no recognition
    site at all;
  * a Level 2 plasmid is finished, so it carries none either;
  * a Level 1 plasmid SHOULD carry two BpiI sites — that is its backbone
    holding the unit, ready for the next level — so two is right and more is
    not.

Anything listed here is worth rebuilding from the repaired parts.
"""

import json
import os
import sqlite3

SITES = ('GGTCTC', 'GAGACC', 'GAAGAC', 'GTCTTC')
BSAI, BPII = ('GGTCTC', 'GAGACC'), ('GAAGAC', 'GTCTTC')


def counts(seq):
    s = (seq or '').upper()
    return {site: s.count(site) for site in SITES if s.count(site)}, len(s)


def as_text(hits):
    return ', '.join(f'{k} x{v}' for k, v in sorted(hits.items())) or 'none'


def level_of(metadata):
    try:
        return str(json.loads(metadata or '{}').get('moclo_level', '')) or '?'
    except (TypeError, ValueError):
        return '?'


def main():
    db = sqlite3.connect(
        f"file:{os.environ.get('DATABASE_PATH', '/data/moclo.db')}?mode=ro", uri=True)

    suspect = []

    rows = db.execute('select name, assembled_sequence from cassettes').fetchall()
    for name, seq in rows:
        hits, length = counts(seq)
        if hits:
            suspect.append(('cassette', name, length, hits,
                            'a cassette carries no recognition site'))
    print(f'Cassettes: {len(rows)} checked')

    rows = db.execute(
        'select name, assembled_sequence, metadata from final_plasmids').fetchall()
    for name, seq, metadata in rows:
        hits, length = counts(seq)
        level = level_of(metadata)
        bpii = sum(hits.get(m, 0) for m in BPII)
        bsai = sum(hits.get(m, 0) for m in BSAI)
        if level == '1':
            # Its backbone flanks the unit with one inward pair, so two BpiI
            # sites are right and more came in with something. Fewer is not a
            # fault: a minimal or demo acceptor has none to begin with, and a
            # Level 1 plasmid that cannot be cut for Level 2 is a separate
            # matter from one carrying a backbone it should never have had.
            if bpii > 2 or bsai:
                suspect.append(('Level 1 plasmid', name, length, hits,
                                f'{bpii} BpiI and {bsai} BsaI sites; its own backbone '
                                f'accounts for two BpiI, so the rest came in with a part'))
        elif hits:
            suspect.append((f'Level {level} plasmid', name, length, hits,
                            'a finished plasmid carries no recognition site'))
    print(f'Plasmids:  {len(rows)} checked\n')

    if not suspect:
        print('Nothing here was built from a part that held a whole plasmid.')
        return

    print(f'{len(suspect)} construct(s) to look at:\n')
    for kind, name, length, hits, why in suspect:
        print(f'  {name}')
        print(f'      {kind}, {length} bp — {as_text(hits)}')
        print(f'      {why}')
    print('\nRebuild these from the repaired parts; the stored sequence is what it was')
    print('assembled as, and repairing a part does not go back and change it.')


if __name__ == '__main__':
    main()
