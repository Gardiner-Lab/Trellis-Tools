"""
Repair MoClo parts whose stored sequence is not the DNA they describe.

Until MoClo 1.25.1 two code paths wrote a part holding a whole plasmid while
declaring the overhangs of the fragment that plasmid RELEASES:

  * a finished Level 1 plasmid, registered as a part for Level 2 — it carried
    its pICH47xxx backbone and both BpiI sites into every Level 2 product;
  * the Guide Designer's Level 0 guide modules — the whole ~2 kb module
    plasmid, declaring TGCA..AAAC, which are the overhangs the guide OLIGOS are
    ordered with and not the module's array fusion sites.

Nothing downstream looks at a sequence: the cassette chain walks the declared
overhangs, and the assembler drops the shared 4 bp scar by slicing
sequence[4:]. So such a part chains "correctly", is spliced in four bases short
at a junction nothing checked, and drags a backbone along with it.

This script digests each suspect part the way the tool now does, and stores
what the enzyme releases. It reads the repaired sequence out of the part's own
stored sequence (which is where the whole plasmid ended up), falling back to
the plasmid the part was cut from.

    Dry run (prints what it would change, writes nothing):
        ./scripts/repair-moclo-parts.sh
    Apply, after backing the parts database up beside itself:
        ./scripts/repair-moclo-parts.sh --apply

A part is only repaired when the digest is unambiguous: exactly one inward
pair of sites, nothing of that enzyme left inside what they release, and the
release shorter than what is stored. Anything else is listed for a human and
left alone. Nothing is ever deleted, and the plasmids are not touched.
"""

import argparse
import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime

sys.path.insert(0, '/app')

try:
    from app.services.restriction_sites import released_fragment, features_in_fragment
except ImportError:  # pragma: no cover - depends on the image it runs in
    sys.exit(
        "ERROR: this image has no released_fragment(); it predates MoClo 1.25.1.\n"
        "       Deploy the fix first, then run the repair."
    )

MOTIFS = {'BsaI': ('GGTCTC', 'GAGACC'), 'BpiI': ('GAAGAC', 'GTCTTC')}


def enzymes_for(level):
    """The enzyme that releases a part of this level, best guess first."""
    if level == '0':
        return ('BsaI', 'BpiI')
    if level in ('1', '2', '3'):
        return ('BpiI', 'BsaI')
    return ('BpiI', 'BsaI')


def carries_its_overhangs(seq, oh5, oh3):
    return bool(seq) and bool(oh5) and bool(oh3) and seq[:4] == oh5 and seq[-4:] == oh3


def sites_inside(seq, enzyme):
    fwd, rev = MOTIFS[enzyme]
    return seq.count(fwd) + seq.count(rev)


# A repaired part looks perfectly ordinary afterwards: right sequence, right
# overhangs, nothing to suggest it ever held anything else. But anyone who
# built a cassette or a plasmid from it BEFORE the repair built it from the
# wrong DNA, and those products are still in the library, still wrong, and
# untouched by this script. So each repaired part carries a notice saying what
# changed and what to check. The marker line is what the tool matches on to
# show the notice on the part's page; the prose under it is for the person
# reading the record, and for the GenBank file, where the marker goes along
# too. Written into `comments` because it is the one field that already holds
# a part's history and is shown in full.
REPAIR_MARKER = 'PART REPAIRED'
# Where the notice stops and whatever the part already said begins. An explicit
# terminator rather than "up to the first blank line": the notice is several
# paragraphs, so any rule based on blank lines truncates it, and a part's own
# comments can start with anything at all.
REPAIR_END = '(end of repair notice)'


def repair_notice(stamp, enzyme, old_len, new_len, old_overhangs, new_overhangs,
                  overhangs_changed):
    """The notice stamped onto a repaired part, as the person will read it."""
    lines = [
        f'{REPAIR_MARKER} {stamp} — check anything built from this part before this date.',
        '',
        f'This part held {old_len} bp: the whole plasmid, not the DNA the record '
        f'describes. It now holds the {new_len} bp fragment {enzyme} releases from '
        f'that plasmid, overhangs included.',
    ]
    if overhangs_changed:
        lines.append(
            f'Its declared overhangs were {old_overhangs}, which the sequence did not '
            f'carry; they are now {new_overhangs}, read from the digest.')
    lines += [
        '',
        'Any cassette, construct or plasmid assembled from this part before the date '
        'above was built from the old sequence and is NOT corrected by this repair. '
        'Check those, and reassemble them if they matter. The part itself is correct '
        'from here on; nothing about the physical DNA in your freezer has changed.',
        REPAIR_END,
    ]
    return '\n'.join(lines)


def with_notice(existing, notice):
    """
    Add the notice to a part's comments without losing what was there.

    The notice goes first: it is the thing to read before trusting the record.
    A part repaired twice keeps both notices rather than silently replacing the
    first, because each names a different date to check against.
    """
    existing = (existing or '').strip()
    return f'{notice}\n\n{existing}' if existing else notice


def best_release(sources, enzymes, declared):
    """
    Digest each candidate source with each enzyme and return the first clean
    release, preferring one whose overhangs are the ones the part declares.

    `sources` is a list of (label, sequence). A clean release has no site of
    the same enzyme left inside it and is shorter than what it came from.
    """
    clean = []
    for label, src in sources:
        if not src:
            continue
        for enzyme in enzymes:
            rel = released_fragment(src, enzyme=enzyme)
            if not rel or rel['internal_sites'] or len(rel['sequence']) >= len(src):
                continue
            clean.append((label, enzyme, src, rel))
    if not clean:
        return None
    matching = [c for c in clean
                if (c[3]['overhang_5prime'], c[3]['overhang_3prime']) == declared]
    return (matching or clean)[0]


def plan(parts_db, moclo_db):
    """Work out, for every part, whether and how it can be repaired."""
    plasmids = {}
    try:
        for pid, seq in moclo_db.execute(
                'select id, assembled_sequence from final_plasmids'):
            plasmids[pid] = (seq or '').upper()
    except sqlite3.Error:
        pass  # a parts-only database is fine; the fallback is just unavailable

    repairs, unfixable = [], []
    rows = parts_db.execute(
        'select id, name, sequence, overhang_5prime, overhang_3prime, '
        'level, size, features, plasmid_id, comments from parts'
    ).fetchall()

    for pid, name, seq, oh5, oh3, level, size, features, plasmid_id, comments in rows:
        seq = (seq or '').upper()
        oh5 = (oh5 or '').upper()
        oh3 = (oh3 or '').upper()
        level = (level or '').strip()
        enzymes = enzymes_for(level)

        ends_wrong = not carries_its_overhangs(seq, oh5, oh3)
        cuts_itself = sites_inside(seq, enzymes[0]) > 0
        if not (ends_wrong or cuts_itself):
            continue

        sources = [('its own stored sequence', seq)]
        if plasmid_id and plasmid_id in plasmids:
            sources.append(('the plasmid it was cut from', plasmids[plasmid_id]))

        found = best_release(sources, enzymes, (oh5, oh3))
        if not found:
            unfixable.append((name, len(seq), f'{oh5}..{oh3}',
                              'no single clean pair of sites to cut it out'))
            continue

        label, enzyme, src, rel = found
        try:
            old_features = json.loads(features) if features else []
        except (TypeError, ValueError):
            old_features = []

        repairs.append({
            'id': pid,
            'name': name,
            'enzyme': enzyme,
            'source': label,
            'old_len': len(seq),
            'new_len': len(rel['sequence']),
            'old_overhangs': f'{oh5}..{oh3}',
            'new_overhangs': f"{rel['overhang_5prime']}..{rel['overhang_3prime']}",
            'overhangs_change': (rel['overhang_5prime'], rel['overhang_3prime']) != (oh5, oh3),
            'sequence': rel['sequence'],
            'oh5': rel['overhang_5prime'],
            'oh3': rel['overhang_3prime'],
            'features': features_in_fragment(old_features, rel, len(src)),
            'comments': comments,
            'old_size': size,
            # You pipette the whole plasmid the part is supplied in; that is the
            # size the reaction calculator needs, not the released fragment's.
            'size': size or len(src),
        })

    return repairs, unfixable


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--apply', action='store_true',
                    help='write the repairs (otherwise nothing is changed)')
    ap.add_argument('--also-overhangs', action='store_true',
                    help='also repair parts whose declared overhangs are wrong as well as '
                         'their sequence. Held back by default: where the overhangs agree '
                         'with the digest, two independent signals say what the part is, '
                         'and where they do not, only the digest does.')
    ap.add_argument('--skip', action='append', metavar='NAME', default=[],
                    help='leave this part alone, by exact name; repeatable. For a part the '
                         'digest reads differently from how a person reads it, so the plan '
                         'is wrong about it. The `level` column is NULL for most of the '
                         'library, and a part whose level is unknown is digested with BpiI '
                         'by default — which is the wrong enzyme for a Level 0 part, and '
                         'reads a fragment out of it that is not the part. Repairing the '
                         'rest should not wait on the one that has to be read by hand.')
    ap.add_argument('--parts-db', default=os.environ.get('PARTS_DATABASE_PATH',
                                                         '/data/parts.db'))
    ap.add_argument('--moclo-db', default=os.environ.get('DATABASE_PATH',
                                                         '/data/moclo.db'))
    args = ap.parse_args()

    parts_db = sqlite3.connect(args.parts_db)
    moclo_db = sqlite3.connect(f'file:{args.moclo_db}?mode=ro', uri=True)

    repairs, unfixable = plan(parts_db, moclo_db)
    if args.skip:
        skipped = [r['name'] for r in repairs if r['name'] in args.skip]
        repairs = [r for r in repairs if r['name'] not in args.skip]
        missing = [n for n in args.skip if n not in skipped]
        if skipped:
            print(f'Skipping by name: {", ".join(skipped)}.\n')
        if missing:
            # Say so rather than silently repair something the caller meant to hold
            # back because they spelled it differently.
            print(f'WARNING: --skip named {", ".join(missing)}, which is not in the '
                  f'repair plan. Check the spelling.\n')
    total = parts_db.execute('select count(*) from parts').fetchone()[0]

    print(f'{total} parts in {args.parts_db}\n')
    if not repairs and not unfixable:
        print('Every part carries the DNA it describes. Nothing to repair.')
        return 0

    if repairs:
        print(f'{len(repairs)} part(s) to repair:\n')
        for r in repairs:
            print(f"  {r['name']}")
            print(f"      {r['old_len']} bp -> {r['new_len']} bp "
                  f"({r['enzyme']} digest of {r['source']})")
            if r['overhangs_change']:
                print(f"      overhangs {r['old_overhangs']} -> {r['new_overhangs']}  "
                      f"** the stored overhangs were wrong too **")
            else:
                print(f"      overhangs {r['new_overhangs']} (unchanged — they were right)")
            if not r['old_size']:
                print(f"      size recorded as {r['size']} bp, the plasmid it is supplied in")
        changed_overhangs = [r for r in repairs if r['overhangs_change']]
        if changed_overhangs:
            print(f"\n  {len(changed_overhangs)} of those have wrong overhangs as well as a wrong"
                  f"\n  sequence, so only the digest says what they are — where the overhangs"
                  f"\n  agree, they corroborate it. Read those lines, then pass --also-overhangs"
                  f"\n  to repair them too; without it they are left as they are.")

    if unfixable:
        print(f'\n{len(unfixable)} part(s) look wrong but cannot be repaired automatically:\n')
        for name, length, overhangs, why in unfixable:
            print(f'  {name}  ({length} bp, {overhangs}) — {why}')
        print('\n  Open each in the tool and replace it by hand.')

    if not args.apply:
        if repairs:
            print('\nDry run: nothing was changed. Pass --apply to write these repairs.')
        else:
            # Only the ones no digest can read are left; --apply has nothing to do.
            print('\nNothing here can be repaired automatically, so there is nothing '
                  'for --apply to write.')
        return 0

    if not args.also_overhangs:
        held = [r for r in repairs if r['overhangs_change']]
        repairs = [r for r in repairs if not r['overhangs_change']]
        if held:
            print(f'\nHolding back {len(held)} part(s) whose overhangs would change: '
                  f'{", ".join(r["name"] for r in held)}.'
                  f'\nRun again with --also-overhangs once you have read those lines.')

    if not repairs:
        print('\nNothing was written.')
        return 0

    stamp = datetime.now().strftime('%Y-%m-%d_%H%M%S')
    backup = f'{args.parts_db}.before-repair-{stamp}'
    with sqlite3.connect(backup) as copy:
        parts_db.backup(copy)
    shutil.copystat(args.parts_db, backup) if os.path.exists(args.parts_db) else None
    print(f'\nParts database copied to {backup}')

    day = datetime.now().strftime('%Y-%m-%d')
    with parts_db:
        for r in repairs:
            notice = repair_notice(day, r['enzyme'], r['old_len'], r['new_len'],
                                   r['old_overhangs'], r['new_overhangs'],
                                   r['overhangs_change'])
            parts_db.execute(
                'update parts set sequence = ?, overhang_5prime = ?, overhang_3prime = ?, '
                'features = ?, size = ?, comments = ? where id = ?',
                (r['sequence'], r['oh5'], r['oh3'],
                 json.dumps(r['features']) if r['features'] else None,
                 r['size'], with_notice(r['comments'], notice), r['id'])
            )
    print(f'{len(repairs)} part(s) repaired.')

    # Prove it: read them back and check each one now carries its own overhangs.
    bad = []
    for r in repairs:
        seq, oh5, oh3 = parts_db.execute(
            'select sequence, overhang_5prime, overhang_3prime from parts where id = ?',
            (r['id'],)).fetchone()
        if not carries_its_overhangs((seq or '').upper(), oh5, oh3):
            bad.append(r['name'])
    if bad:
        print('ERROR: these parts still do not carry their overhangs: ' + ', '.join(bad))
        return 1
    print('Checked: every repaired part now begins and ends on its own overhangs.')

    # The parts are right now; what was built from them while they were wrong is
    # not, and this script does not touch assemblies. Say so plainly, name the
    # parts, and point at the script that lists what was built from each — the
    # repair is only half the job if nobody is told to go and look.
    print(f"\n  NOTICE — {len(repairs)} part(s) changed, dated {day}:")
    for r in repairs:
        print(f"    {r['name']}: {r['old_len']} bp -> {r['new_len']} bp"
              + (f", overhangs {r['old_overhangs']} -> {r['new_overhangs']}"
                 if r['overhangs_change'] else ''))
    print(f"""
  Each of those now carries a "{REPAIR_MARKER}" note in its comments, shown on
  its page in the tool, so whoever opens it next sees what changed.

  Anything assembled from them BEFORE today was built from the old sequence and
  is NOT repaired by this: cassettes, constructs and plasmids keep the sequence
  they were assembled with. To see what is affected:

      ./scripts/list_affected_constructs.py

  Tell the people whose parts these are. The DNA in the freezer is unchanged —
  it is the records that were wrong.""")
    return 0


if __name__ == '__main__':
    sys.exit(main())
