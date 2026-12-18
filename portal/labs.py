"""
The labs that use the suite, their registration codes, and who is in which.

Kept here, in the sign-in service's own database (suite.db), so that one
registration page and one set of codes serve every tool. Each tool reads who
is in which lab from here; none keeps a copy of its own.

Someone may belong to several labs, with a role in each: member, lab lead, or
lab admin (a lab lead who also adds people to the lab and takes them out). They
join their first lab by registering; administrators and the lab's lab admins
add them to more (lab_members). The older members table keeps each person's
first lab and their role there, for tools that read only one.

Every lab has its own registration code, which this service generates: someone
joining picks their lab and gives that lab's code. A lab without a code takes
nobody new. The very first account of an empty installation needs no code,
since there is no administrator yet to hand one out.

Labs can be put in a chair group (a university chair, a department: labs that
work together) by an administrator; the labs of a chair group see each other's
stocks in Lab Stocks. A lab is in one at most.

Codes are stored readable rather than hashed, because administrators and lab
leads need to see them to hand them out. They are a gate against strangers,
not passwords: everyone who registers still chooses their own.
"""

import hmac
import os
import secrets
import sqlite3
import uuid
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlsplit

import identifiers

# A lab admin is a lab lead who also adds people to the lab and takes them out.
# Stored as a lab lead with members.lab_admin set, so every tool, which reads
# only whether someone leads a lab, gives a lab admin all a lab lead has.
ROLES = ('admin', 'lab_admin', 'lab_lead', 'member')
MAX_NAME_LENGTH = 100
# Words that read well aloud, for a code that is easy to pass on.
_WORDS = ('amber', 'basil', 'cedar', 'delta', 'ember', 'fern', 'garnet', 'hazel', 'iris',
          'juniper', 'kelp', 'lotus', 'maple', 'nectar', 'olive', 'petal', 'quartz', 'reed',
          'sage', 'thyme', 'umber', 'violet', 'willow', 'yarrow', 'zinnia', 'clover',
          'birch', 'moss', 'poppy', 'tulip', 'orchid', 'lilac')

SCHEMA = """
CREATE TABLE IF NOT EXISTS labs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    registration_code TEXT,
    code_updated_by TEXT,
    code_updated_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    -- and chair_group_id and ror (see _LAB_ADDED)
);
-- Labs that work together, and see each other's stocks: chosen by an administrator.
CREATE TABLE IF NOT EXISTS chair_groups (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- Label stock the lab buys that is not in the tools' own list (LabTAG's), measured
-- once by whoever has the roll and then printed on by everyone: the tag, the spot or
-- cap beside it (0 for none), the gap between them, all in millimetres, and what DYMO
-- Connect calls the roll, where that is known. Lab Stocks and the Seed Bank read this
-- table; the labels page writes it.
CREATE TABLE IF NOT EXISTS label_stocks (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    tag_w REAL NOT NULL,
    tag_h REAL NOT NULL,
    spot REAL NOT NULL DEFAULT 0,
    gap REAL NOT NULL DEFAULT 0,
    dymo_label TEXT NOT NULL DEFAULT '',
    orientation TEXT NOT NULL DEFAULT 'Landscape',
    created_by TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- Who is in which lab, and who leads it. By username, the directory's key.
-- Administrators are the directory's own (MoClo's users.is_admin).
CREATE TABLE IF NOT EXISTS members (
    username TEXT PRIMARY KEY,
    lab_id TEXT REFERENCES labs(id),
    role TEXT NOT NULL DEFAULT 'member',
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- Everyone's labs, with their role in each: 'member' or 'lab_lead', and
-- lab_admin for a lab lead who also adds people to the lab and takes them out.
CREATE TABLE IF NOT EXISTS lab_members (
    username TEXT NOT NULL,
    lab_id TEXT NOT NULL REFERENCES labs(id),
    role TEXT NOT NULL DEFAULT 'member',
    lab_admin INTEGER NOT NULL DEFAULT 0,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (username, lab_id)
);
-- Added columns are put into older databases by prepare() (see _ADDED).
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
-- People who have left: their account and labs are kept, so their work stays
-- where it is and their labs' leads and lab admins keep seeing it, but they no
-- longer sign in and are left out of the tools' lists of people. The tools read
-- this table. archived_at is UTC, as '2026-10-23T15:00:00Z'.
CREATE TABLE IF NOT EXISTS archived (
    username TEXT PRIMARY KEY,
    archived_at TEXT NOT NULL,
    archived_by TEXT
);
-- The name shown for someone, beside the username they sign in with, which stays
-- as it is (every tool records work under it). Set by themselves, an
-- administrator, or a lab admin of their lab. The tools may read this table.
CREATE TABLE IF NOT EXISTS display_names (
    username TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    updated_by TEXT,
    updated_at TEXT NOT NULL
);
-- What the world outside knows someone by: their ORCID iD, as 0000-0002-1825-0097
-- (https://orcid.org/ in front of it is their page). Typed in by themselves or an
-- administrator and checked for its form only (identifiers.py), not by signing in
-- at ORCID. No two accounts hold the same one. By username, spelled as the
-- directory spells it; a row only while there is something to keep, so it folds
-- into the accounts table when that moves here. The tools may read this table.
CREATE TABLE IF NOT EXISTS people (
    username TEXT PRIMARY KEY,
    orcid TEXT UNIQUE,
    set_by TEXT,
    set_at TEXT NOT NULL
);
-- Wrong passwords, by account and address, for limiting guesses (portal.py).
CREATE TABLE IF NOT EXISTS signin_failures (
    username TEXT NOT NULL,
    address TEXT NOT NULL,
    at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS signin_failures_by ON signin_failures (username, address, at);
-- A password someone else chose for this person (an administrator's reset, or the
-- account a lab admin or administrator made for them): it signs them in once, to
-- choose their own, and nothing else opens until they have (portal.py, must_change).
CREATE TABLE IF NOT EXISTS password_set_by_other (
    username TEXT PRIMARY KEY,
    set_by TEXT NOT NULL,
    set_at TEXT NOT NULL
);
-- Who changed whose access, and when: passwords set, accounts made and removed,
-- labs joined and left, roles and administrators changed. Kept for good; the people
-- concerned and the lab admins of the labs concerned can read it (access_log()).
-- No lab data is recorded here, only who did what to which account.
CREATE TABLE IF NOT EXISTS access_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT,
    lab_id TEXT,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS access_log_target ON access_log (target, at);
"""


# Columns added to members after the first release: (name, declaration).
_ADDED = [
    # A lab lead who may also add people to the lab and take them out of it.
    ('lab_admin', 'INTEGER NOT NULL DEFAULT 0'),
]
# And to labs: the chair group a lab is in, if any; and the lab's own ROR id, as
# https://ror.org/04pp8hn57, for a lab that belongs to another institution than
# the installation's (see "ORCID and ROR" below). Empty for most.
_LAB_ADDED = [('chair_group_id', 'TEXT REFERENCES chair_groups(id)'), ('ror', 'TEXT')]


def db_path() -> Path:
    return Path(os.environ.get('SUITE_DB', '/suite/suite.db'))


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _clean(text: str) -> str:
    return ' '.join((text or '').split())


def normalise(code: str) -> str:
    """Codes are read out and typed by hand: case and surrounding space do not count."""
    return _clean(code).lower()


# ---------------------------------------------------------------------------
# Hosting settings
# ---------------------------------------------------------------------------
#
# What an administrator sets on the dashboard's Hosting tab, kept in settings
# under these keys. Until they set one, .env's value counts (the variable
# named), so an installation behaves as before until someone changes it there.

HOSTING = {
    'public_url': 'SUITE_PUBLIC_URL',
    'allow_registration': 'ALLOW_REGISTRATION',
    'require_registration_code': 'REQUIRE_REGISTRATION_CODE',
}


def _no(value: str) -> bool:
    return value.lower() in ('0', 'false', 'no')


def hosting_setting(key: str) -> Optional[str]:
    """The administrator's value, else .env's, else None."""
    try:
        with connect() as conn:
            value = _setting(conn, f'hosting.{key}')
    except sqlite3.Error:
        value = None
    return value if value is not None else os.environ.get(HOSTING[key])


def hosting_set_in_dashboard(key: str) -> bool:
    with connect() as conn:
        return _setting(conn, f'hosting.{key}') is not None


def set_hosting(key: str, value: Optional[str]) -> None:
    """Sets one; None goes back to .env's."""
    if key not in HOSTING:
        raise KeyError(key)
    with connect() as conn:
        if value is None:
            conn.execute('DELETE FROM settings WHERE key = ?', (f'hosting.{key}',))
        else:
            conn.execute('INSERT INTO settings (key, value) VALUES (?, ?) '
                         'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (f'hosting.{key}', value))


# ---------------------------------------------------------------------------
# The HPC Terminal's networks
# ---------------------------------------------------------------------------
#
# The networks the HPC Terminal may connect to, set by an administrator on the
# dashboard (settings 'terminal.networks', JSON: [{"network", "note"}], with who
# changed it last in 'terminal.networks.changed'). The terminal reads them from
# here on every check. Until one is saved, TERMINAL_ALLOWED_NETWORKS in .env
# counts, else private networks only. TERMINAL_NETWORK_LIMIT in .env, if set, is
# a bound no entry here may go beyond: set on the server, not here.

TERMINAL_NETWORKS = 'terminal.networks'


def terminal_network_limit() -> list:
    import ipaddress
    raw = os.environ.get('TERMINAL_NETWORK_LIMIT', '').strip()
    return [ipaddress.ip_network(p.strip(), strict=False) for p in raw.split(',') if p.strip()]


def clean_terminal_network(text: str) -> str:
    """A network in CIDR form (a single address is /32 or /128); ValueError with a reason when it may not be one."""
    import ipaddress
    text = (text or '').strip()
    try:
        net = ipaddress.ip_network(text, strict=False)
    except ValueError:
        raise ValueError(f'{text or "(empty)"} is not a network: write it as 192.168.2.0/24, or one address as 192.168.2.19')
    if net.prefixlen == 0:
        raise ValueError(f'{net} is every address there is: name the lab\u2019s networks')
    if net.version == 4 and net.prefixlen < 8:
        raise ValueError(f'{net} is too wide: name the lab\u2019s networks (/8 or narrower)')
    if net.is_loopback or net.is_link_local or net.is_multicast or net.is_unspecified:
        raise ValueError(f'{net} is the server itself, link-local or multicast: not a network of machines')
    limit = terminal_network_limit()
    if limit and not any(net.version == l.version and net.subnet_of(l) for l in limit):
        raise ValueError(f'{net} is outside what the server allows (TERMINAL_NETWORK_LIMIT: '
                         f'{", ".join(str(l) for l in limit)})')
    return str(net)


def terminal_networks() -> Optional[dict]:
    """What the dashboard has saved: {'networks': [{network, note}], 'changed': {by, at}}, or None."""
    import json
    try:
        with connect() as conn:
            raw = _setting(conn, TERMINAL_NETWORKS)
            changed = _setting(conn, TERMINAL_NETWORKS + '.changed')
    except sqlite3.Error:
        return None
    if raw is None:
        return None
    try:
        return {'networks': json.loads(raw), 'changed': json.loads(changed) if changed else None}
    except ValueError:
        return None


def set_terminal_networks(entries: Optional[list], by: str) -> None:
    """Saves the list (already cleaned); None goes back to .env's."""
    import json
    import time
    with connect() as conn:
        if entries is None:
            conn.execute('DELETE FROM settings WHERE key IN (?, ?)', (TERMINAL_NETWORKS, TERMINAL_NETWORKS + '.changed'))
            return
        for key, value in ((TERMINAL_NETWORKS, json.dumps(entries)),
                           (TERMINAL_NETWORKS + '.changed', json.dumps({'by': by, 'at': time.strftime('%Y-%m-%d %H:%M')}))):
            conn.execute('INSERT INTO settings (key, value) VALUES (?, ?) '
                         'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (key, value))


def teaching_accounts() -> set:
    """Shared accounts for teaching (demo/accounts.py): their passwords are not changed from the dashboard."""
    try:
        with connect() as conn:
            value = _setting(conn, 'demo.accounts')
    except sqlite3.Error:
        value = None
    return {u for u in (value or '').split(',') if u}


def demo_login() -> Optional[dict]:
    """The demo login the sign-in page offers, when its operator chose to (DEMO_SHOW_ON_LOGIN=1), else None."""
    try:
        with connect() as conn:
            password = _setting(conn, 'demo.login_password')
    except sqlite3.Error:
        return None
    accounts = sorted(teaching_accounts())
    return {'username': 'demo' if 'demo' in accounts else accounts[0], 'password': password}         if password and accounts else None


def set_teaching_accounts(usernames: List[str], shown_password: Optional[str] = None) -> None:
    """Marks these accounts as shared teaching accounts; a password given is offered on the sign-in page."""
    with connect() as conn:
        conn.execute("INSERT INTO settings (key, value) VALUES ('demo.accounts', ?) "
                     'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (','.join(usernames),))
        if shown_password:
            conn.execute("INSERT INTO settings (key, value) VALUES ('demo.login_password', ?) "
                         'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (shown_password,))
        else:
            conn.execute("DELETE FROM settings WHERE key = 'demo.login_password'")


# --- The teaching demo's own corner -------------------------------------------
#
# The demo (demo/accounts.py) is one chair group whose labs and accounts are for
# showing and teaching. It is recorded here as the 'demo.chair_group' setting, so
# every tool can tell, from suite.db, who is in the demo: someone whose labs are
# all in that chair group. They see the demo's data and nothing of the real labs'
# - no suite-wide records, nothing shared in from a real lab, no list of the real
# accounts - whatever any tool would otherwise show everyone (each tool applies
# this to its own data, reading the same setting).

def set_demo_chair_group(group_id: Optional[str]) -> None:
    with connect() as conn:
        if group_id:
            conn.execute("INSERT INTO settings (key, value) VALUES ('demo.chair_group', ?) "
                         'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (str(group_id),))
        else:
            conn.execute("DELETE FROM settings WHERE key = 'demo.chair_group'")


def demo_chair_group() -> Optional[str]:
    try:
        with connect() as conn:
            return _setting(conn, 'demo.chair_group') or None
    except sqlite3.Error:
        return None


def demo_lab_ids() -> set:
    """The ids of the demo's labs: those in its chair group (none when there is no demo)."""
    group = demo_chair_group()
    if not group:
        return set()
    return {str(lab['id']) for lab in all_labs() if str(lab.get('chair_group_id') or '') == group}


def in_demo(username: Optional[str]) -> bool:
    """In the demo: in a lab, and every lab of theirs one of the demo's."""
    demo = demo_lab_ids()
    mine = {str(m['lab_id']) for m in labs_of(username)} if username and demo else set()
    return bool(mine) and mine <= demo


def code_required() -> bool:
    """Off (the Hosting tab, or REQUIRE_REGISTRATION_CODE=false) turns codes off entirely."""
    return not _no(hosting_setting('require_registration_code') or 'true')


def registration_open() -> bool:
    return not _no(hosting_setting('allow_registration') or 'true')


def clean_public_url(url: str) -> str:
    """
    The suite's address as people reach it: https, a host, and at most a path
    (the suite at /, or behind a prefix). '' clears it.
    """
    url = (url or '').strip()
    if not url:
        return ''
    parts = urlsplit(url if '://' in url else f'https://{url}')
    if parts.scheme not in ('https', 'http') or not parts.hostname or parts.query or parts.fragment \
            or parts.username or parts.password or any(c.isspace() for c in url):
        raise ValueError('Give the address as people reach it, e.g. https://lab.example.org')
    return f"{parts.scheme}://{parts.netloc.lower()}{parts.path.rstrip('/')}"


def public_url() -> str:
    """Where people reach the suite (the Hosting tab, or SUITE_PUBLIC_URL); '' when unset."""
    try:
        return clean_public_url(hosting_setting('public_url') or '')
    except ValueError:
        return ''


def default_lab_name() -> str:
    return _clean(os.environ.get('DEFAULT_LAB_SOURCE', ''))


# ---------------------------------------------------------------------------
# Labs
# ---------------------------------------------------------------------------

def all_labs() -> List[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            'SELECT labs.*, cg.name AS chair_group, (SELECT COUNT(*) FROM lab_members m WHERE m.lab_id = labs.id '
            'AND m.username NOT IN (SELECT username FROM archived)) AS members, '
            '(SELECT COUNT(*) FROM lab_members m WHERE m.lab_id = labs.id '
            'AND m.username IN (SELECT username FROM archived)) AS archived_members '
            'FROM labs LEFT JOIN chair_groups cg ON cg.id = labs.chair_group_id ORDER BY labs.name COLLATE NOCASE')]


def get(lab_id: str) -> Optional[dict]:
    return next((lab for lab in all_labs() if lab['id'] == lab_id), None)


def by_name(name: str) -> Optional[dict]:
    name = _clean(name).casefold()
    return next((lab for lab in all_labs() if lab['name'].casefold() == name), None)


def generate_code() -> str:
    """Three words and a number, e.g. "maple-orchid-reed-42", unused by any lab."""
    taken = {normalise(lab['registration_code']) for lab in all_labs() if lab['registration_code']}
    while True:
        code = '-'.join([secrets.choice(_WORDS) for _ in range(3)]
                        + [str(secrets.randbelow(90) + 10)])
        if code not in taken:
            return code


def create(name: str, by: str) -> dict:
    """A new lab, with a code of its own so it can take members at once."""
    name = _clean(name)
    if not name:
        raise ValueError('Give the lab a name')
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f'A lab name must be at most {MAX_NAME_LENGTH} characters')
    if by_name(name):
        raise ValueError(f'There is already a lab called "{name}"')
    lab_id = str(uuid.uuid4())
    with connect() as conn:
        conn.execute('INSERT INTO labs (id, name) VALUES (?, ?)', (lab_id, name))
    new_code(lab_id, by)
    return get(lab_id)


# ---------------------------------------------------------------------------
# Chair groups
# ---------------------------------------------------------------------------

def chair_groups() -> List[dict]:
    """Every chair group, with its labs (by name)."""
    with connect() as conn:
        groups = [dict(r) for r in conn.execute('SELECT * FROM chair_groups ORDER BY name COLLATE NOCASE')]
        for g in groups:
            g['labs'] = [r['name'] for r in conn.execute(
                'SELECT name FROM labs WHERE chair_group_id = ? ORDER BY name COLLATE NOCASE', (g['id'],))]
    return groups


def _chair_name(name: str, other_than: Optional[str] = None) -> str:
    name = _clean(name)
    if not name:
        raise ValueError('Give the chair group a name')
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f'A chair group name must be at most {MAX_NAME_LENGTH} characters')
    with connect() as conn:
        taken = conn.execute('SELECT id FROM chair_groups WHERE name = ? COLLATE NOCASE', (name,)).fetchone()
    if taken and taken['id'] != other_than:
        raise ValueError(f'There is already a chair group called "{name}"')
    return name


def create_chair_group(name: str, by: str) -> dict:
    name = _chair_name(name)
    group_id = str(uuid.uuid4())
    with connect() as conn:
        conn.execute('INSERT INTO chair_groups (id, name, created_by) VALUES (?, ?, ?)', (group_id, name, by))
    return next(g for g in chair_groups() if g['id'] == group_id)


def rename_chair_group(group_id: str, name: str) -> None:
    name = _chair_name(name, group_id)
    with connect() as conn:
        if conn.execute('UPDATE chair_groups SET name = ? WHERE id = ?', (name, group_id)).rowcount == 0:
            raise LookupError('No such chair group')


def delete_chair_group(group_id: str) -> None:
    """The chair group goes; its labs stay, in none."""
    with connect() as conn:
        conn.execute('UPDATE labs SET chair_group_id = NULL WHERE chair_group_id = ?', (group_id,))
        if conn.execute('DELETE FROM chair_groups WHERE id = ?', (group_id,)).rowcount == 0:
            raise LookupError('No such chair group')


# ---------------------------------------------------------------------------
# Label stock the lab buys itself
# ---------------------------------------------------------------------------

# The tools' own list covers LabTAG's labels. A lab that buys another roll measures it
# once here, and both Lab Stocks and the Seed Bank offer it to everyone. Millimetres,
# because that is what a ruler and a supplier's page give.
MAX_LABEL_MM = 300


def label_stocks() -> List[dict]:
    """Every label the lab has measured, in the order they are offered."""
    with connect() as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM label_stocks ORDER BY name COLLATE NOCASE')]


def _label_fields(fields: dict, other_than: Optional[str] = None) -> dict:
    """What a label stock holds, checked: a name of its own, and sizes a label could have."""
    name = _clean(fields.get('name') or '')
    if not name:
        raise ValueError('Give the label a name')
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f'A label name must be at most {MAX_NAME_LENGTH} characters')
    with connect() as conn:
        taken = conn.execute('SELECT id FROM label_stocks WHERE name = ? COLLATE NOCASE', (name,)).fetchone()
    if taken and taken['id'] != other_than:
        raise ValueError(f'There is already a label called "{name}"')

    def size(key: str, least: float) -> float:
        raw = fields.get(key)
        try:
            value = round(float(raw), 2)
        except (TypeError, ValueError):
            raise ValueError(f'{key.replace("_", " ")}: give a size in millimetres') from None
        if value < least or value > MAX_LABEL_MM:
            raise ValueError(f'{key.replace("_", " ")}: a size from {least} to {MAX_LABEL_MM} mm')
        return value

    orientation = _clean(fields.get('orientation') or 'Landscape')
    if orientation not in ('Portrait', 'Landscape'):
        raise ValueError('Orientation is Portrait or Landscape')
    dymo_label = _clean(fields.get('dymo_label') or '')
    if len(dymo_label) > MAX_NAME_LENGTH:
        raise ValueError(f'A DYMO label name must be at most {MAX_NAME_LENGTH} characters')
    return {
        'name': name,
        'tag_w': size('tag_w', 1),          # the printed part: at least a millimetre
        'tag_h': size('tag_h', 1),
        'spot': size('spot', 0),            # the cap or spot beside it; 0 when there is none
        'gap': size('gap', 0),
        'dymo_label': dymo_label,
        'orientation': orientation,
    }


def create_label_stock(fields: dict, by: str) -> dict:
    checked = _label_fields(fields)
    stock_id = str(uuid.uuid4())
    with connect() as conn:
        conn.execute(
            'INSERT INTO label_stocks (id, name, tag_w, tag_h, spot, gap, dymo_label, orientation, created_by) '
            'VALUES (:id, :name, :tag_w, :tag_h, :spot, :gap, :dymo_label, :orientation, :by)',
            {**checked, 'id': stock_id, 'by': by})
    return next(s for s in label_stocks() if s['id'] == stock_id)


def update_label_stock(stock_id: str, fields: dict) -> dict:
    with connect() as conn:
        if not conn.execute('SELECT 1 FROM label_stocks WHERE id = ?', (stock_id,)).fetchone():
            raise LookupError('No such label')
    checked = _label_fields(fields, stock_id)
    with connect() as conn:
        conn.execute(
            'UPDATE label_stocks SET name = :name, tag_w = :tag_w, tag_h = :tag_h, spot = :spot, '
            'gap = :gap, dymo_label = :dymo_label, orientation = :orientation WHERE id = :id',
            {**checked, 'id': stock_id})
    return next(s for s in label_stocks() if s['id'] == stock_id)


def delete_label_stock(stock_id: str) -> None:
    """The label goes from the list. Anything already printed on it is unaffected."""
    with connect() as conn:
        if conn.execute('DELETE FROM label_stocks WHERE id = ?', (stock_id,)).rowcount == 0:
            raise LookupError('No such label')


def set_chair_group(lab_id: str, group_id: Optional[str]) -> None:
    """Puts the lab in this chair group, or (None) in none."""
    with connect() as conn:
        if group_id and not conn.execute('SELECT 1 FROM chair_groups WHERE id = ?', (group_id,)).fetchone():
            raise LookupError('No such chair group')
        if conn.execute('UPDATE labs SET chair_group_id = ? WHERE id = ?', (group_id or None, lab_id)).rowcount == 0:
            raise LookupError('No such lab')


def ensure(name: str, by: str) -> Optional[dict]:
    """The lab of that name, created if need be; None for an empty name."""
    return by_name(name) or (create(name, by) if _clean(name) else None)


def rename(lab_id: str, name: str) -> None:
    name = _clean(name)
    if not name:
        raise ValueError('Give the lab a name')
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f'A lab name must be at most {MAX_NAME_LENGTH} characters')
    other = by_name(name)
    if other and other['id'] != lab_id:
        raise ValueError(f'There is already a lab called "{name}"')
    with connect() as conn:
        conn.execute('UPDATE labs SET name = ? WHERE id = ?', (name, lab_id))


def delete(lab_id: str) -> None:
    """Only a lab nobody belongs to; members are never left without one."""
    lab = get(lab_id)
    if lab is None:
        raise LookupError('No such lab')
    if lab['members']:
        raise ValueError(f'"{lab["name"]}" still has members; move them to another lab first')
    if lab['archived_members']:
        raise ValueError(f'People who left are archived in "{lab["name"]}": it keeps their work for the lab')
    with connect() as conn:
        conn.execute('DELETE FROM labs WHERE id = ?', (lab_id,))


def _set_code(lab_id: str, code: Optional[str], by: str) -> None:
    with connect() as conn:
        conn.execute('UPDATE labs SET registration_code = ?, code_updated_by = ?, '
                     'code_updated_at = CURRENT_TIMESTAMP WHERE id = ?', (code, by, lab_id))


def new_code(lab_id: str, by: str) -> str:
    """A fresh code for this lab. The old one stops working at once."""
    code = generate_code()
    _set_code(lab_id, code, by)
    return code


def close(lab_id: str, by: str) -> None:
    """Remove the lab's code, so nobody new can join it."""
    _set_code(lab_id, None, by)


def check(lab_ref: str, code: str, anyone_registered: bool) -> dict:
    """
    The lab this person may join, or ValueError (unknown or missing lab) or
    PermissionError (closed lab, wrong code) saying why not.
    """
    lab = get(lab_ref) or by_name(lab_ref)
    if not code_required() or not anyone_registered:
        # No codes in use, or the very first account: any lab name will do,
        # and it becomes a lab an administrator can manage.
        if lab is None:
            if not _clean(lab_ref):
                raise ValueError('Choose the lab you work in')
            lab = create(lab_ref, 'registration')
        return lab
    if lab is None:
        raise ValueError('Choose your lab from the list')
    if not lab['registration_code']:
        raise PermissionError(f'{lab["name"]} is not taking new members: it has no registration '
                              'code. Ask an administrator.')
    if not hmac.compare_digest(normalise(code).encode(),
                               normalise(lab['registration_code']).encode()):
        raise PermissionError(f'That is not the registration code for {lab["name"]}. '
                              'Ask your lab lead or an administrator for it.')
    return lab


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

RANK = {'member': 0, 'lab_lead': 1, 'lab_admin': 2}


def _role(row) -> str:
    return 'lab_admin' if row['role'] == 'lab_lead' and row['lab_admin'] else row['role']


def all_lab_members() -> Dict[str, List[dict]]:
    """username -> their labs, first joined first: [{'lab_id', 'lab', 'role'}]."""
    with connect() as conn:
        rows = conn.execute(
            'SELECT lab_members.username, lab_members.lab_id, lab_members.role, lab_members.lab_admin, '
            'labs.name AS lab FROM lab_members JOIN labs ON labs.id = lab_members.lab_id '
            'ORDER BY lab_members.joined_at, lab_members.rowid').fetchall()
    out: Dict[str, List[dict]] = {}
    for r in rows:
        out.setdefault(r['username'], []).append({'lab_id': r['lab_id'], 'lab': r['lab'], 'role': _role(r)})
    return out


def labs_of(username: str) -> List[dict]:
    return all_lab_members().get(username, [])


def role_in(username: str, lab_id: str) -> Optional[str]:
    """Their role in this lab, or None when they are not in it."""
    return next((m['role'] for m in labs_of(username) if m['lab_id'] == lab_id), None)


def memberships() -> Dict[str, dict]:
    """
    username -> {'username', 'lab_id', 'lab', 'role'}: everyone's first lab and
    their role there, as the members table keeps it for tools reading one lab.
    """
    return {u: {'username': u, **ms[0]} for u, ms in all_lab_members().items()}


def membership(username: str) -> dict:
    return memberships().get(username) or {'lab_id': None, 'lab': None, 'role': 'member'}


def _sync(conn, username: str) -> None:
    """The members table: this person's first lab and their role there, or nothing."""
    first = conn.execute('SELECT * FROM lab_members WHERE username = ? ORDER BY joined_at, rowid LIMIT 1',
                         (username,)).fetchone()
    if first is None:
        conn.execute('DELETE FROM members WHERE username = ?', (username,))
        conn.execute('DELETE FROM password_set_by_other WHERE username = ?', (username,))
        return
    conn.execute('INSERT INTO members (username, lab_id, role, lab_admin) VALUES (?, ?, ?, ?) '
                 'ON CONFLICT(username) DO UPDATE SET lab_id = excluded.lab_id, role = excluded.role, '
                 'lab_admin = excluded.lab_admin', (username, first['lab_id'], first['role'], first['lab_admin']))


def add(username: str, lab_id: str, role: str = 'member') -> None:
    """Add someone to a lab (another of theirs), with a role there. Already in it: the role changes."""
    if get(lab_id) is None:
        raise ValueError('Choose one of the labs')
    if role not in RANK:
        raise ValueError('Choose lab admin, lab lead or member')
    with connect() as conn:
        conn.execute('INSERT INTO lab_members (username, lab_id, role, lab_admin) VALUES (?, ?, ?, ?) '
                     'ON CONFLICT(username, lab_id) DO UPDATE SET role = excluded.role, lab_admin = excluded.lab_admin',
                     (username, lab_id, 'member' if role == 'member' else 'lab_lead', 1 if role == 'lab_admin' else 0))
        _sync(conn, username)


def remove(username: str, lab_id: str) -> None:
    """Take someone out of one of their labs. Their account, and their other labs, stay."""
    with connect() as conn:
        conn.execute('DELETE FROM lab_members WHERE username = ? AND lab_id = ?', (username, lab_id))
        _sync(conn, username)


def set_lab(username: str, lab_id: str) -> None:
    """Someone's only lab: on registering, or an administrator moving them, out of any others."""
    if get(lab_id) is None:
        raise ValueError('Choose one of the labs')
    with connect() as conn:
        conn.execute('DELETE FROM lab_members WHERE username = ? AND lab_id != ?', (username, lab_id))
        conn.execute('INSERT OR IGNORE INTO lab_members (username, lab_id) VALUES (?, ?)', (username, lab_id))
        _sync(conn, username)


def set_role(username: str, role: str, lab_id: Optional[str] = None) -> None:
    """
    Someone's role in one of their labs ('lab_admin', 'lab_lead' or 'member');
    without lab_id, in every lab they are in (as the one-lab Accounts tab did).
    """
    if role not in RANK:
        raise ValueError('Choose lab admin, lab lead or member')
    labs = [m['lab_id'] for m in labs_of(username)]
    if lab_id is not None and lab_id not in labs:
        raise ValueError(f'{username} is not in that lab')
    if role != 'member' and not labs:
        raise ValueError(f'{username} has no lab yet; give them one first')
    with connect() as conn:
        conn.execute('UPDATE lab_members SET role = ?, lab_admin = ? WHERE username = ?'
                     + (' AND lab_id = ?' if lab_id else ''),
                     ('member' if role == 'member' else 'lab_lead', 1 if role == 'lab_admin' else 0, username,
                      *([lab_id] if lab_id else [])))
        _sync(conn, username)


def set_lab_lead(username: str, lead: bool) -> None:
    set_role(username, 'lab_lead' if lead else 'member')


def leave_lab(username: str, lab_id: Optional[str] = None) -> None:
    """Out of one lab (or, without lab_id, all of them). The account stays."""
    with connect() as conn:
        conn.execute('DELETE FROM lab_members WHERE username = ?' + (' AND lab_id = ?' if lab_id else ''),
                     (username, *([lab_id] if lab_id else [])))
        _sync(conn, username)


# ---------------------------------------------------------------------------
# Start-up
# ---------------------------------------------------------------------------

def _setting(conn, key: str) -> Optional[str]:
    try:
        row = conn.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
    except sqlite3.OperationalError:     # before prepare() made the table
        return None
    return row['value'] if row else None


def _import_from_editor(conn: sqlite3.Connection, editor_db: Path) -> int:
    """
    Labs, codes, memberships and lab leads were the Sequence Editor's before
    the suite had a registration of its own. Bring them over, once, so nothing
    has to be set up again. Returns how many labs were imported.
    """
    if not editor_db.exists():
        return 0
    try:
        src = sqlite3.connect(f'file:{editor_db}?mode=ro', uri=True, timeout=5)
        src.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            labs = [dict(r) for r in src.execute('SELECT * FROM labs')] if 'labs' in tables else []
            columns = {r['name'] for r in src.execute('PRAGMA table_info(users)')}
            users = [dict(r) for r in src.execute('SELECT * FROM users')] if 'lab_source' in columns else []
        finally:
            src.close()
    except sqlite3.Error:
        return 0

    for lab in labs:
        conn.execute('INSERT OR IGNORE INTO labs (id, name, registration_code, code_updated_by, '
                     'code_updated_at, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                     (lab['id'], _clean(lab['name']), lab.get('registration_code'),
                      lab.get('code_updated_by'), lab.get('code_updated_at'),
                      lab.get('created_at')))
    ids = {r['name'].casefold(): r['id'] for r in conn.execute('SELECT id, name FROM labs')}
    for user in users:
        lab_id = ids.get(_clean(user.get('lab_source') or '').casefold())
        lead = user.get('role') == 'lab_lead' and lab_id
        if lab_id or lead:
            conn.execute('INSERT OR IGNORE INTO members (username, lab_id, role) VALUES (?, ?, ?)',
                         (user['username'], lab_id, 'lab_lead' if lead else 'member'))
            if lab_id:
                conn.execute('INSERT OR IGNORE INTO lab_members (username, lab_id, role) VALUES (?, ?, ?)',
                             (user['username'], lab_id, 'lab_lead' if lead else 'member'))
    return len(labs)


def prepare(editor_db: Path) -> None:
    """
    At start-up: the schema; and the first time, the editor's labs and a lab
    for DEFAULT_LAB_SOURCE with a generated code, if there is none of that name.
    """
    db_path().parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        columns = {r['name'] for r in conn.execute('PRAGMA table_info(members)')}
        for name, decl in _ADDED:
            if name not in columns:
                conn.execute(f'ALTER TABLE members ADD COLUMN {name} {decl}')
        columns = {r['name'] for r in conn.execute('PRAGMA table_info(labs)')}
        for name, decl in _LAB_ADDED:
            if name not in columns:
                conn.execute(f'ALTER TABLE labs ADD COLUMN {name} {decl}')
        # Once: everyone's one lab, from before people could be in several, becomes their first.
        if _setting(conn, 'lab_members_from_members') is None:
            conn.execute('INSERT OR IGNORE INTO lab_members (username, lab_id, role, lab_admin, joined_at) '
                         'SELECT username, lab_id, role, lab_admin, joined_at FROM members '
                         'WHERE lab_id IS NOT NULL AND lab_id IN (SELECT id FROM labs)')
            conn.execute("INSERT INTO settings (key, value) VALUES ('lab_members_from_members', '1')")
        if _setting(conn, 'imported_from_editor') is None:
            count = _import_from_editor(conn, editor_db)
            conn.execute("INSERT INTO settings (key, value) VALUES ('imported_from_editor', ?)",
                         (str(count),))
        first_start = _setting(conn, 'default_lab') is None
        if first_start:
            conn.execute("INSERT INTO settings (key, value) VALUES ('default_lab', ?)",
                         (default_lab_name(),))
    # Once only, so a lab an administrator removed does not come back.
    if first_start and default_lab_name() and by_name(default_lab_name()) is None:
        create(default_lab_name(), 'installer')


# ---------------------------------------------------------------------------
# People who have left
# ---------------------------------------------------------------------------

def archived() -> Dict[str, dict]:
    """username -> {'archived_at', 'archived_by'}."""
    with connect() as conn:
        return {r['username']: {'archived_at': r['archived_at'], 'archived_by': r['archived_by']}
                for r in conn.execute('SELECT * FROM archived')}


def is_archived(username: str) -> bool:
    with connect() as conn:
        return conn.execute('SELECT 1 FROM archived WHERE username = ?', (username,)).fetchone() is not None


def archive(username: str, by: str) -> None:
    """They have left: kept, with their labs, but no longer signing in."""
    from datetime import datetime, timezone
    with connect() as conn:
        conn.execute('INSERT OR IGNORE INTO archived (username, archived_at, archived_by) VALUES (?, ?, ?)',
                     (username, datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), by))


def restore(username: str) -> None:
    with connect() as conn:
        conn.execute('DELETE FROM archived WHERE username = ?', (username,))


MAX_DISPLAY_NAME = 80


def display_names() -> Dict[str, str]:
    """username -> the name shown for them, for those who have one."""
    with connect() as conn:
        return {r['username']: r['name'] for r in conn.execute('SELECT username, name FROM display_names')}


def display_name(username: str) -> Optional[str]:
    with connect() as conn:
        row = conn.execute('SELECT name FROM display_names WHERE username = ?', (username,)).fetchone()
        return row['name'] if row else None


def set_display_name(username: str, name: Optional[str], by: str) -> Optional[str]:
    """
    The name shown for someone; empty clears it, so their username is shown
    again. Spaces are tidied. Returns the name kept, or None.
    """
    from datetime import datetime, timezone
    name = _clean(name or '')
    if any(ord(c) < 32 or c in '<>' for c in name):
        raise ValueError('A name cannot contain < or > or control characters')
    if len(name) > MAX_DISPLAY_NAME:
        raise ValueError(f'Keep the name to {MAX_DISPLAY_NAME} characters')
    with connect() as conn:
        if not name:
            conn.execute('DELETE FROM display_names WHERE username = ?', (username,))
            return None
        conn.execute('INSERT INTO display_names (username, name, updated_by, updated_at) VALUES (?, ?, ?, ?) '
                     'ON CONFLICT(username) DO UPDATE SET name = excluded.name, updated_by = excluded.updated_by, '
                     'updated_at = excluded.updated_at',
                     (username, name, by, datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')))
    return name


def forget(username: str) -> None:
    """A removed account leaves its labs."""
    with connect() as conn:
        conn.execute('DELETE FROM people WHERE username = ?', (username,))
        conn.execute('DELETE FROM display_names WHERE username = ?', (username,))
        conn.execute('DELETE FROM archived WHERE username = ?', (username,))
        conn.execute('DELETE FROM lab_members WHERE username = ?', (username,))
        conn.execute('DELETE FROM members WHERE username = ?', (username,))


# ---------------------------------------------------------------------------
# ORCID and ROR: who people and their institution are, outside the suite
# ---------------------------------------------------------------------------
#
# Exports, repository deposits and sample identifiers name people by their ORCID
# iD and institutions by their ROR id. Both are typed in and checked for their
# form (identifiers.py); the suite asks nobody outside whether they are right.
#
# A person's ORCID is in the people table. The institution's ROR is one setting
# for the whole installation ('hosting.ror', set on the Hosting tab), and a lab
# of another institution has its own in labs.ror, which counts instead for that
# lab. A tool reading suite.db gets a lab's with:
#
#   SELECT COALESCE(labs.ror, (SELECT value FROM settings WHERE key = 'hosting.ror'))
#   FROM labs WHERE id = ?

ROR_SETTING = 'hosting.ror'


def orcids() -> Dict[str, str]:
    """username -> their ORCID iD, for those who have given one."""
    with connect() as conn:
        return {r['username']: r['orcid'] for r in conn.execute(
            'SELECT username, orcid FROM people WHERE orcid IS NOT NULL')}


def orcid(username: str) -> Optional[str]:
    with connect() as conn:
        row = conn.execute('SELECT orcid FROM people WHERE username = ?', (username,)).fetchone()
    return row['orcid'] if row else None


def set_orcid(username: str, text: Optional[str], by: str) -> Optional[str]:
    """
    Someone's ORCID iD, as they or an administrator typed it; empty clears it.
    Returns the iD kept (0000-0002-1825-0097), or None. ValueError when it is
    not an ORCID iD, or another account has it already.
    """
    cleaned = identifiers.clean_orcid(text or '')
    with connect() as conn:
        if cleaned is None:
            conn.execute('DELETE FROM people WHERE username = ?', (username,))
            return None
        try:
            conn.execute('INSERT INTO people (username, orcid, set_by, set_at) VALUES (?, ?, ?, ?) '
                         'ON CONFLICT(username) DO UPDATE SET orcid = excluded.orcid, set_by = excluded.set_by, '
                         'set_at = excluded.set_at', (username, cleaned, by, _now()))
        except sqlite3.IntegrityError:
            # Not whose: that is for an administrator to look up on the Accounts tab.
            raise ValueError('Another account has that ORCID iD already: an ORCID iD is one person’s. '
                             'Ask an administrator if it is yours') from None
    return cleaned


def institution_ror() -> Optional[str]:
    """The ROR id of the institution this installation belongs to (the Hosting tab), or None."""
    try:
        with connect() as conn:
            return _setting(conn, ROR_SETTING) or None
    except sqlite3.Error:
        return None


def set_institution_ror(text: Optional[str]) -> Optional[str]:
    """Sets it, from what was typed; empty clears it. Returns the address kept, or None."""
    cleaned = identifiers.clean_ror(text or '')
    with connect() as conn:
        if cleaned is None:
            conn.execute('DELETE FROM settings WHERE key = ?', (ROR_SETTING,))
        else:
            conn.execute('INSERT INTO settings (key, value) VALUES (?, ?) '
                         'ON CONFLICT(key) DO UPDATE SET value = excluded.value', (ROR_SETTING, cleaned))
    return cleaned


def set_lab_ror(lab_id: str, text: Optional[str]) -> Optional[str]:
    """A lab's own ROR id, which counts for it instead of the installation's; empty goes back to that."""
    cleaned = identifiers.clean_ror(text or '')
    with connect() as conn:
        if conn.execute('UPDATE labs SET ror = ? WHERE id = ?', (cleaned, lab_id)).rowcount == 0:
            raise LookupError('No such lab')
    return cleaned


def effective_ror(lab: Optional[dict]) -> Optional[str]:
    """The ROR id that counts for this lab (a row of all_labs): its own, else the installation's."""
    return (lab or {}).get('ror') or institution_ror()


# ---------------------------------------------------------------------------
# Passwords chosen by someone else, and the log of who changed whose access
# ---------------------------------------------------------------------------

def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def mark_password_set_by_other(username: str, by: str) -> None:
    """Their password was chosen by `by`: it signs them in once, to choose their own."""
    with connect() as conn:
        conn.execute('INSERT OR REPLACE INTO password_set_by_other (username, set_by, set_at) VALUES (?, ?, ?)',
                     (username, by, _now()))


def password_set_by_other(username: str) -> Optional[dict]:
    """{'set_by', 'set_at'} while their password is one someone else chose, else None."""
    with connect() as conn:
        row = conn.execute('SELECT set_by, set_at FROM password_set_by_other WHERE username = ?',
                           (username,)).fetchone()
    return dict(row) if row else None


def clear_password_set_by_other(username: str) -> None:
    with connect() as conn:
        conn.execute('DELETE FROM password_set_by_other WHERE username = ?', (username,))


def log_access(actor: str, action: str, target: Optional[str] = None, lab_id: Optional[str] = None,
               detail: str = '') -> None:
    """One change to someone's access (see the access_log table)."""
    with connect() as conn:
        conn.execute('INSERT INTO access_log (at, actor, action, target, lab_id, detail) VALUES (?, ?, ?, ?, ?, ?)',
                     (_now(), actor, action, target, lab_id or None, detail or ''))


def access_log(targets: Optional[set] = None, lab_ids: Optional[set] = None, limit: int = 300) -> List[dict]:
    """
    The newest entries first: all of them (targets and lab_ids None), or those about
    one of `targets` or in one of `lab_ids`.
    """
    query, args = 'SELECT a.*, labs.name AS lab FROM access_log a LEFT JOIN labs ON labs.id = a.lab_id', []
    if targets is not None or lab_ids is not None:
        targets, lab_ids = sorted(targets or ()), sorted(lab_ids or ())
        parts = []
        if targets:
            parts.append(f"a.target IN ({','.join('?' * len(targets))})")
            args += targets
        if lab_ids:
            parts.append(f"a.lab_id IN ({','.join('?' * len(lab_ids))})")
            args += lab_ids
        if not parts:
            return []
        query += ' WHERE ' + ' OR '.join(parts)
    query += ' ORDER BY a.id DESC LIMIT ?'
    with connect() as conn:
        return [dict(r) for r in conn.execute(query, args + [limit])]
