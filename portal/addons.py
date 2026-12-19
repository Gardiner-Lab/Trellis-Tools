"""
Add-ons: programs outside the suite that send work into it.

A tool runs inside the suite; an add-on runs on someone's own computer, inside
another program (the Trellis Cam desktop app, Zotero), and sends what it made
there into their notebook: a graph with the code that drew it, a timelapse
preview, a citation. The add-ons the suite knows are listed in addons.json;
an administrator chooses which of them the lab may use.

An add-on has no browser and no session cookie, so it pairs instead, the way a
television signs in to a streaming service:

1. The program asks for a pairing (POST /api/addons/pair/start) and is given a
   secret of its own and a short code, such as KX4Q-7MZP, which it shows.
2. The person opens /account/addons/connect?code=... in their browser, signed
   in, checks that the code and the computer's name are theirs, and connects.
3. The program, asking every few seconds (POST /api/addons/pair/poll with its
   secret), is given a token once: the only time it is ever shown.

The token is kept here only as its SHA-256, with what it may do (its scopes).
When the proxy asks who is calling (/api/check) and the request carries
"Authorization: Bearer <token>", that token is accepted for the exact paths
its scopes name (SCOPE_ROUTES) and nothing else: a token that only adds to a
notebook cannot read one, nor open any other tool. Each token belongs to one
computer, is listed on the person's dashboard, and can be disconnected there.
It stops working when they disconnect it, when the add-on is turned off, when
their password changes (as sessions do), or when their account is archived or
removed.
"""

import hashlib
import io
import json
import os
import re
import secrets
import time
import zipfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import labs

CATALOGUE_FILE = Path(os.environ.get('ADDONS_FILE', Path(__file__).parent / 'addons.json'))
PLUGINS_DIR = Path(os.environ.get('ADDON_PLUGINS_DIR', Path(__file__).parent / 'plugins'))
NOTEBOOK = '/' + os.environ.get('NOTEBOOK_PREFIX', '/notebook').strip('/')

# What each scope lets a token do: (method, exact path) pairs, matched against
# the request the proxy is asking about. Exact, so no '..', percent-encoding or
# second slash can make one path stand for another.
SCOPE_ROUTES: Dict[str, List[Tuple[str, str]]] = {
    'notebook:append': [
        ('GET', f'{NOTEBOOK}/api/addons/hello'),
        ('GET', f'{NOTEBOOK}/api/addons/targets'),
        ('POST', f'{NOTEBOOK}/api/addons/entries'),
    ],
}

TOKEN_PREFIX = 'trl_'
PAIRING_SECONDS = 10 * 60
POLL_SECONDS = 3
MAX_PENDING = 200
# Codes are read off one screen and checked on another: no 0/O or 1/I.
_CODE_LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
_ID = re.compile(r'^[a-z][a-z0-9-]{1,39}$')

SCHEMA = """
-- The add-ons this suite knows (from addons.json, at start-up), and whether the
-- lab may use each. Tools read the names from here, to say where something came from.
CREATE TABLE IF NOT EXISTS addons (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    glyph TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    changed_by TEXT,
    changed_at TEXT
);
-- Pairings waiting for someone to connect them in their browser. Gone once used or expired.
CREATE TABLE IF NOT EXISTS addon_pairings (
    secret_hash TEXT PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    addon_id TEXT NOT NULL,
    device TEXT NOT NULL,
    address TEXT,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    approved_by TEXT,
    denied INTEGER NOT NULL DEFAULT 0
);
-- One per connected computer. Only the token's hash is kept.
CREATE TABLE IF NOT EXISTS addon_tokens (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    addon_id TEXT NOT NULL,
    device TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    scopes TEXT NOT NULL,
    stamp TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_used_at TEXT,
    last_address TEXT,
    revoked_at TEXT,
    revoked_by TEXT
);
CREATE INDEX IF NOT EXISTS addon_tokens_user ON addon_tokens (username);
"""


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _clean(text, limit: int) -> str:
    return ' '.join(str(text or '').split())[:limit]


# ---------------------------------------------------------------------------
# The list of add-ons
# ---------------------------------------------------------------------------

def catalogue() -> List[dict]:
    """addons.json's entries, each checked enough to be shown and paired safely."""
    try:
        entries = json.loads(CATALOGUE_FILE.read_text()).get('addons') or []
    except (OSError, ValueError):
        return []
    out = []
    for entry in entries:
        if not isinstance(entry, dict) or not _ID.match(str(entry.get('id') or '')) or not entry.get('name'):
            continue
        scopes = [s for s in entry.get('scopes') or [] if s in SCOPE_ROUTES]
        out.append({'id': entry['id'], 'name': _clean(entry['name'], 60),
                    'glyph': entry.get('glyph') if re.match(r'^[a-z][a-z0-9-]{0,30}$', str(entry.get('glyph') or '')) else None,
                    'kind': entry.get('kind') or 'desktop', 'summary': _clean(entry.get('summary'), 300),
                    'sends': [_clean(s, 80) for s in entry.get('sends') or []][:10],
                    'requires': [r for r in entry.get('requires') or [] if isinstance(r, dict)][:5],
                    'scopes': scopes, 'homepage': entry.get('homepage') if str(entry.get('homepage') or '').startswith('https://') else None,
                    # 'coming': listed, so people know it is on its way, but it cannot pair yet.
                    'status': 'coming' if entry.get('status') == 'coming' else 'available',
                    # A plugin the suite hands out itself (plugins/<id>/), with how to install it.
                    'download': f"addons/{entry['id']}/download" if entry.get('plugin') and plugin_folder(entry['id']) else None,
                    'install': [_clean(s, 300) for s in entry.get('install') or []][:6]})
    return out


def plugin_folder(addon_id: str) -> Optional[Path]:
    """plugins/<id>/, when the suite carries a plugin for this add-on (one with a manifest.json)."""
    if not _ID.match(str(addon_id or '')):
        return None
    folder = PLUGINS_DIR / addon_id
    return folder if (folder / 'manifest.json').is_file() else None


def plugin_package(addon_id: str) -> Optional[Tuple[bytes, str]]:
    """The plugin for an add-on, packed as the program installs it (an .xpi is a zip), and its file name."""
    folder = plugin_folder(addon_id)
    entry = find(addon_id)
    if folder is None or entry is None or not entry.get('download'):
        return None
    try:
        version = str(json.loads((folder / 'manifest.json').read_text()).get('version') or '0')
    except (OSError, ValueError):
        return None
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(folder.rglob('*')):
            rel = path.relative_to(folder)
            if path.is_file() and not any(part.startswith('.') for part in rel.parts) and rel.name != 'updates.json':
                # A fixed date: the same plugin packs to the same bytes.
                info = zipfile.ZipInfo(rel.as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, path.read_bytes())
    safe_version = re.sub(r'[^0-9A-Za-z.-]', '', version) or '0'
    return out.getvalue(), f'trellis-{addon_id}-{safe_version}.xpi'


def prepare() -> None:
    """At start-up: the tables, and the list from addons.json (whether each is on is kept)."""
    with labs.connect() as conn:
        conn.executescript(SCHEMA)
        for entry in catalogue():
            conn.execute('INSERT INTO addons (id, name, glyph) VALUES (?, ?, ?) '
                         'ON CONFLICT(id) DO UPDATE SET name = excluded.name, glyph = excluded.glyph',
                         (entry['id'], entry['name'], entry['glyph']))


def listed(include_off: bool = False) -> List[dict]:
    """The add-ons, each with whether the lab may use it: only those that are on, unless include_off."""
    with labs.connect() as conn:
        state = {r['id']: r for r in conn.execute('SELECT * FROM addons')}
    out = []
    for entry in catalogue():
        row = state.get(entry['id'])
        enabled = bool(row['enabled']) if row else True
        if enabled or include_off:
            out.append(dict(entry, enabled=enabled,
                            changed_by=row['changed_by'] if row else None, changed_at=row['changed_at'] if row else None))
    return out


def find(addon_id: str, pairable: bool = False) -> Optional[dict]:
    """An add-on that is on; with pairable, only one that can be connected now."""
    entry = next((a for a in listed() if a['id'] == addon_id), None)
    if entry is None or (pairable and (entry['status'] != 'available' or not entry['scopes'])):
        return None
    return entry


def set_enabled(addon_id: str, enabled: bool, by: str) -> dict:
    if not any(a['id'] == addon_id for a in catalogue()):
        raise LookupError('No such add-on')
    with labs.connect() as conn:
        conn.execute('UPDATE addons SET enabled = ?, changed_by = ?, changed_at = ? WHERE id = ?',
                     (1 if enabled else 0, by, labs._now(), addon_id))
    return next(a for a in listed(include_off=True) if a['id'] == addon_id)


# ---------------------------------------------------------------------------
# Pairing a computer
# ---------------------------------------------------------------------------

def normalise_code(code: str) -> str:
    """KX4Q-7MZP, however it was typed: case, spaces and dashes do not count."""
    return re.sub(r'[^A-Z0-9]', '', str(code or '').upper())[:8]


def shown_code(code: str) -> str:
    return f'{code[:4]}-{code[4:]}'


def _forget_expired(conn) -> None:
    conn.execute('DELETE FROM addon_pairings WHERE expires_at < ?', (time.time(),))


def start_pairing(addon_id: str, device: str, address: str) -> dict:
    """A new pairing for a program to show: its secret (for the program alone) and the code (for the person)."""
    addon = find(addon_id, pairable=True)
    if addon is None:
        raise LookupError('This suite does not offer that add-on, or it is turned off')
    device = _clean(device, 60)
    if not device:
        raise ValueError("Give this computer's name, so the person connecting it can recognise it")
    secret = secrets.token_urlsafe(32)
    now = time.time()
    with labs.connect() as conn:
        _forget_expired(conn)
        if conn.execute('SELECT COUNT(*) FROM addon_pairings').fetchone()[0] >= MAX_PENDING:
            raise OverflowError('Too many computers are waiting to be connected. Try again in a few minutes.')
        while True:
            code = ''.join(secrets.choice(_CODE_LETTERS) for _ in range(8))
            if conn.execute('SELECT 1 FROM addon_pairings WHERE code = ?', (code,)).fetchone() is None:
                break
        conn.execute('INSERT INTO addon_pairings (secret_hash, code, addon_id, device, address, created_at, expires_at) '
                     'VALUES (?, ?, ?, ?, ?, ?, ?)',
                     (_hash(secret), code, addon['id'], device, address, now, now + PAIRING_SECONDS))
    return {'pairing': secret, 'code': shown_code(code), 'expires_in': PAIRING_SECONDS, 'interval': POLL_SECONDS,
            'addon': {'id': addon['id'], 'name': addon['name']}}


def pairing(code: str) -> Optional[dict]:
    """A pairing still waiting, by its code: what the person is asked to connect."""
    with labs.connect() as conn:
        _forget_expired(conn)
        row = conn.execute('SELECT * FROM addon_pairings WHERE code = ? AND approved_by IS NULL AND denied = 0',
                           (normalise_code(code),)).fetchone()
    if row is None:
        return None
    addon = find(row['addon_id'], pairable=True)
    if addon is None:
        return None
    return {'code': shown_code(row['code']), 'device': row['device'], 'address': row['address'],
            'expires_in': max(0, int(row['expires_at'] - time.time())),
            'addon': {k: addon[k] for k in ('id', 'name', 'glyph', 'summary', 'sends', 'scopes')}}


def decide(code: str, username: str, approve: bool) -> dict:
    """The person connects the computer (approve) or refuses it."""
    found = pairing(code)
    if found is None:
        raise LookupError('There is no such code, or it has expired or was already used. Check it, or start connecting again in the program.')
    with labs.connect() as conn:
        if approve:
            conn.execute('UPDATE addon_pairings SET approved_by = ? WHERE code = ?', (username, normalise_code(code)))
        else:
            conn.execute('UPDATE addon_pairings SET denied = 1 WHERE code = ?', (normalise_code(code),))
    if approve:
        labs.log_access(username, f"connected {found['addon']['name']}", username,
                        detail=f"on {found['device']}")
    return found


def poll(secret: str, stamp_of: Callable[[str], Optional[str]]) -> dict:
    """
    What a program waiting on its pairing hears: pending, denied, expired, or -
    once only - its token. stamp_of(username) is the account's password stamp
    (None if it is gone), which the token keeps, so a new password ends it.
    """
    with labs.connect() as conn:
        row = conn.execute('SELECT * FROM addon_pairings WHERE secret_hash = ?', (_hash(str(secret or '')),)).fetchone()
        if row is None:
            return {'status': 'unknown'}
        if row['expires_at'] < time.time():
            conn.execute('DELETE FROM addon_pairings WHERE secret_hash = ?', (row['secret_hash'],))
            return {'status': 'expired'}
        if row['denied']:
            conn.execute('DELETE FROM addon_pairings WHERE secret_hash = ?', (row['secret_hash'],))
            return {'status': 'denied'}
        if not row['approved_by']:
            return {'status': 'pending'}
        conn.execute('DELETE FROM addon_pairings WHERE secret_hash = ?', (row['secret_hash'],))
    addon = find(row['addon_id'], pairable=True)
    stamp = stamp_of(row['approved_by'])
    if addon is None or stamp is None:
        return {'status': 'denied'}
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    device_id = secrets.token_hex(8)
    with labs.connect() as conn:
        # The same computer connected again (the program reinstalled, say): the new token takes the old one's place,
        # so the dashboard lists each computer once.
        conn.execute('UPDATE addon_tokens SET revoked_at = ?, revoked_by = ? WHERE username = ? AND addon_id = ? '
                     'AND device = ? AND revoked_at IS NULL',
                     (labs._now(), row['approved_by'], row['approved_by'], addon['id'], row['device']))
        conn.execute('INSERT INTO addon_tokens (id, username, addon_id, device, token_hash, scopes, stamp, created_at) '
                     'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                     (device_id, row['approved_by'], addon['id'], row['device'], _hash(token),
                      ' '.join(addon['scopes']), stamp, labs._now()))
    return {'status': 'connected', 'token': token, 'username': row['approved_by'], 'device_id': device_id,
            'addon': {'id': addon['id'], 'name': addon['name']}, 'scopes': addon['scopes']}


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------

def turned_off(token: str) -> Optional[str]:
    """The add-on's name, when this token is still good but the lab has turned its add-on off."""
    if not token.startswith(TOKEN_PREFIX) or len(token) > 200:
        return None
    with labs.connect() as conn:
        row = conn.execute('SELECT t.addon_id, a.name, a.enabled FROM addon_tokens t JOIN addons a ON a.id = t.addon_id '
                           'WHERE t.token_hash = ? AND t.revoked_at IS NULL', (_hash(token),)).fetchone()
    return (row['name'] or row['addon_id']) if row is not None and not row['enabled'] else None


def identify(token: str, method: str, path: str, address: str,
             stamp_of: Callable[[str], Optional[str]]) -> Optional[dict]:
    """
    Who sent this request with this token, if the token is good and may make
    exactly this request: {'username', 'addon'}; else None.
    """
    if not token.startswith(TOKEN_PREFIX) or len(token) > 200:
        return None
    with labs.connect() as conn:
        row = conn.execute('SELECT t.*, a.enabled FROM addon_tokens t LEFT JOIN addons a ON a.id = t.addon_id '
                           'WHERE t.token_hash = ? AND t.revoked_at IS NULL', (_hash(token),)).fetchone()
    if row is None or not row['enabled'] or find(row['addon_id']) is None:
        return None
    if stamp_of(row['username']) != row['stamp']:
        return None             # a new password, or the account is gone or archived
    allowed = {route for scope in row['scopes'].split() for route in SCOPE_ROUTES.get(scope, [])}
    if (method.upper(), path) not in allowed:
        return None
    with labs.connect() as conn:
        # Noted at most once a minute, so a busy program does not write on every request.
        conn.execute("UPDATE addon_tokens SET last_used_at = ?, last_address = ? WHERE id = ? AND "
                     "(last_used_at IS NULL OR last_used_at < ?)",
                     (labs._now(), address, row['id'],
                      time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - 60))))
    return {'username': row['username'], 'addon': row['addon_id']}


def devices(username: str) -> List[dict]:
    """This person's connected computers."""
    with labs.connect() as conn:
        # Named as the suite last knew it, also when it has since left the catalogue.
        names = {r['id']: r['name'] for r in conn.execute('SELECT id, name FROM addons') if r['name']}
        rows = conn.execute('SELECT * FROM addon_tokens WHERE username = ? AND revoked_at IS NULL '
                            'ORDER BY created_at DESC', (username,)).fetchall()
    names.update({a['id']: a['name'] for a in catalogue()})
    return [{'id': r['id'], 'addon': r['addon_id'], 'addon_name': names.get(r['addon_id'], r['addon_id']),
             'device': r['device'], 'scopes': r['scopes'].split(), 'created_at': r['created_at'],
             'last_used_at': r['last_used_at']} for r in rows]


def disconnect(username: str, device_id: str) -> dict:
    """One of this person's computers, disconnected: its token stops working at once."""
    with labs.connect() as conn:
        row = conn.execute('SELECT * FROM addon_tokens WHERE id = ? AND username = ? AND revoked_at IS NULL',
                           (device_id, username)).fetchone()
        if row is None:
            raise LookupError('No such connected computer')
        conn.execute('UPDATE addon_tokens SET revoked_at = ?, revoked_by = ? WHERE id = ?',
                     (labs._now(), username, device_id))
    name = next((a['name'] for a in catalogue() if a['id'] == row['addon_id']), row['addon_id'])
    labs.log_access(username, f'disconnected {name}', username, detail=f"on {row['device']}")
    return {'id': device_id}


def forget(username: str) -> None:
    """An account removed: its computers, with it."""
    with labs.connect() as conn:
        conn.execute('DELETE FROM addon_tokens WHERE username = ?', (username,))
