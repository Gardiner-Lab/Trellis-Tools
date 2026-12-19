"""
Sign-in, registration and labs for the whole Trellis Tools.

One sign-in page, one session, every tool. The proxy asks this service who is
signed in before every request to a tool (nginx ``auth_request`` on
``/api/check``), and passes the answer on as an ``X-Suite-User`` header. Each
tool, started with ``SUITE_AUTH=proxy``, takes that header as the person's
identity instead of keeping a sign-in of its own, so signing in or out here
signs in or out of all of them at once.

New members register here too: they choose their lab and give that lab's
registration code, which this service generates (``labs.py``). Which lab
someone is in, and who leads each lab, is kept here for every tool to read.

And it serves the suite's one dashboard, at the root of its prefix: your
account, the labs, every account, and a tab for each tool's own controls,
which each tool lists in its suite-manifest.json (see pages/dashboard.html).

Three things shape the design:

* **The account directory stays where it is.** The MoClo tool's ``users``
  table is the suite's directory (``directory.py``). This service adds
  accounts to it and changes who is an administrator, and nothing else.

* **The session is a signed cookie**, so this service keeps no session state
  and a restart signs nobody out. Every check still looks the account up, so a
  deleted account or a changed password ends its sessions at the next request.

* **An administrator manages accounts and access, not data.** They make
  and remove accounts, set passwords, make labs and say who is in them; they
  see no lab's work for being an administrator, in any tool, and the report of
  someone's work is for their labs' leads and lab admins. A password they (or
  anyone else) choose for someone signs that person in once, to choose their
  own, and every such change is kept in an access log that the people
  concerned and their lab admins can read. An administrator does not add
  themselves to a lab that has people in it: its lab admin does.

* **Nothing is visible before signing in.** The check refuses anonymous
  visitors everywhere except this service's own pages (sign in, register) and
  the tools' health checks, so the landing page and every tool, present or
  added later, are behind the one sign-in. A refused page visit is sent to the
  sign-in page and comes back afterwards; a refused API call gets a 401.
"""

import hashlib
import io
import os
import re
import socket
import ssl
import time
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import quote, urlsplit

from flask import Flask, jsonify, make_response, redirect, request, send_file, session

import activity
import addons
import directory
import identifiers
import labs

APP_VERSION = '2.95.0'

# The first administrator's password on a new installation (MoClo creates
# 'admin' with it). It is published, so it may be used once only: whoever
# signs in with it is asked to choose a new password, and until they do the
# only thing open to them is that (see must_change below).
MOCLO_DEFAULT_PASSWORD = 'admin123'

# How roles are named in the access log.
ROLE_LABELS = {'admin': 'administrator', 'lab_admin': 'lab admin', 'lab_lead': 'lab lead', 'member': 'member'}

# Where people land after signing in, when the page they came from is unknown.
HOME = os.environ.get('SUITE_HOME_URL', '/')
# Where the proxy mounts this service. It strips the prefix before passing a
# request on, so redirects have to put it back.
PREFIX = '/' + os.environ.get('URL_PREFIX', '/account').strip('/')
PAGES = Path(__file__).parent / 'pages'

app = Flask(__name__, static_folder=None)
app.config.update(
    SECRET_KEY=os.environ.get('SECRET_KEY') or os.urandom(32).hex(),
    # Path "/" because the proxy's check needs it on every tool's requests. The
    # name is the suite's own, so it never collides with a tool's cookie.
    SESSION_COOKIE_NAME='lab_suite_session',
    SESSION_COOKIE_PATH='/',
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=timedelta(days=int(os.environ.get('SESSION_DAYS', '14'))),
)
if os.environ.get('SESSION_COOKIE_SECURE', '').lower() in ('1', 'true', 'yes'):
    app.config['SESSION_COOKIE_SECURE'] = True

labs.prepare(directory.editor_db())
addons.prepare()


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

def password_stamp(password_hash: str) -> str:
    """
    A short fingerprint of the stored hash, kept in the session. Changing the
    password changes it, which ends every session made with the old one.
    """
    return hashlib.sha256((password_hash or '').encode()).hexdigest()[:16]


def must_change() -> bool:
    """
    Signed in with the published default password, or one someone else chose for
    them (labs.password_set_by_other), and not yet chosen a new one.
    """
    return bool(session.get('must_change'))


def signed_in_account():
    """The account behind the current session, or None (clearing a stale one)."""
    username = session.get('username')
    if not username:
        return None
    account = directory.find(username)
    if (account is None or session.get('stamp') != password_stamp(account['password_hash'])
            or labs.is_archived(account['username'])):
        session.clear()
        return None
    return account


def start_session(account) -> None:
    session.clear()
    session['username'] = account['username']
    session['stamp'] = password_stamp(account['password_hash'])
    # This sign-in's own id, passed to the tools (X-Suite-Session) for what
    # they keep until signing out, such as the editor's open tabs.
    session['sid'] = uuid.uuid4().hex
    session.permanent = True


def safe_next(target: str) -> str:
    """
    Where to go after signing in: back to the page someone was opening, if it
    is a page of one of the tools; otherwise, and never to another host, the
    lab tools' landing page. Not to this service's own pages, the dashboard
    included: signing in starts at the landing page.
    """
    target = (target or '').strip()
    parts = urlsplit(target)
    if (not target.startswith('/') or target.startswith('//') or '\\' in target
            or parts.scheme or parts.netloc):
        return HOME
    if parts.path.startswith(PREFIX + '/addons/') and '..' not in parts.path:
        return target           # confirming a code, or fetching a plugin: what the person came for
    if parts.path == PREFIX or parts.path.startswith(PREFIX + '/'):
        return HOME
    return target


def json_body() -> dict:
    """
    JSON only, for everything that changes something: a cross-site form cannot
    send it without the browser asking first, which is this service's
    protection against requests forged by someone else's page.
    """
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def role_of(account) -> str:
    """
    'admin', or their highest role in any of their labs: 'lab_admin',
    'lab_lead' or 'member'. What the dashboard shows them; in each lab, their
    role there is what counts (labs.role_in).
    """
    if account['is_admin']:
        return 'admin'
    return max((m['role'] for m in labs.labs_of(account['username'])), key=labs.RANK.get, default='member')


def managed_labs(account, role, at_least='lab_lead') -> set:
    """The labs this person runs: every lab for an admin; those they lead (or, with 'lab_admin', admin)."""
    if role == 'admin':
        return {lab['id'] for lab in labs.all_labs()}
    return {m['lab_id'] for m in labs.labs_of(account['username'])
            if labs.RANK[m['role']] >= labs.RANK[at_least]}


# ---------------------------------------------------------------------------
# The proxy's question: who is this?
# ---------------------------------------------------------------------------

# What anyone may reach without signing in, besides this service itself: the
# tools' health checks, for monitoring. They say "healthy" and nothing more.
PUBLIC_PATHS = frozenset({'/health', '/editor/health', '/notebook/health', '/seeds/health', '/stocks/health', '/booking/health', '/map/health', '/genome/health', '/terminal/health', '/backup/health'})


def requested_path() -> str:
    """The path of the request the proxy is asking about, without its query."""
    return urlsplit(request.headers.get('X-Original-URI', '')).path


@app.route('/api/check')
def check():
    """
    Called by nginx before every request it passes on. 200 for someone signed
    in, with their username in a header the proxy copies onto the request; 200
    without one for a public path; 401 otherwise, which the proxy turns into
    the sign-in page (see /api/signin).
    """
    # An add-on on someone's computer (addons.py): its token, for the few paths it may use, and nothing else.
    authorization = request.headers.get('Authorization', '')
    if authorization[:7].lower() == 'bearer ':
        return addon_check(authorization[7:].strip())
    account = signed_in_account()
    # Signed in with the default password: nothing opens until it is changed.
    if account is not None and must_change():
        account = None
    if account is None and requested_path() not in PUBLIC_PATHS:
        response = make_response('', 401)
    else:
        response = make_response('', 200)
        if account is not None:
            response.headers['X-Suite-User'] = account['username']
            # Only a sign-in that has an id (any made since ids were added): this
            # answer goes to the proxy, not the browser, so one made up here
            # would not be kept.
            if session.get('sid'):
                response.headers['X-Suite-Session'] = session['sid']
    response.headers['Cache-Control'] = 'no-store'
    return response


def account_stamp(username: str):
    """The password stamp a token was made with, or None for an account that is gone or archived."""
    account = directory.find(username)
    if account is None or labs.is_archived(account['username']):
        return None
    return password_stamp(account['password_hash'])


def addon_check(token: str):
    """
    The proxy's question, for a request carrying an add-on's token: 200 with whose it
    is (X-Suite-User) and which add-on (X-Suite-Addon) if the token may make exactly
    this request (the method and path the proxy passes on); 401 otherwise. A token
    never stands in for a sign-in anywhere else, even on a public path.
    """
    found = addons.identify(token, request.headers.get('X-Original-Method', ''), requested_path(),
                            client_address(), account_stamp)
    response = make_response('', 200 if found else 401)
    if found:
        response.headers['X-Suite-User'] = found['username']
        response.headers['X-Suite-Addon'] = found['addon']
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.after_request
def strict_transport(response):
    """
    On the suite's public address over https (the Hosting tab), browsers are told
    to use https there from now on (HSTS), so nobody is caught on a plain-http
    copy of the sign-in page. Only there: on localhost or the machine's own name
    it would hold every other site on that host to https for a year. Not on the
    proxy's checks, which no browser sees.
    """
    if request.path in ('/api/check', '/health'):
        return response
    public = urlsplit(labs.public_url())
    if public.scheme == 'https' and (request.host or '').split(':')[0].lower() == public.hostname:
        response.headers.setdefault('Strict-Transport-Security', f'max-age={HSTS_SECONDS}')
    return response


# A year: what browsers expect. Leaving the public address unset (or http) stops
# it being sent, and browsers forget it when it runs out.
HSTS_SECONDS = 365 * 24 * 3600


@app.route('/api/signin', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'])
def signin_first():
    """
    What the proxy answers instead, when the check refused: a page visit goes to
    the sign-in page and comes back to that page afterwards; anything else (a
    script's API call) gets a 401 it can act on.
    """
    if request.headers.get('Authorization', '')[:7].lower() == 'bearer ':
        off = addons.turned_off(request.headers['Authorization'][7:].strip())
        if off:
            # The token is still good: connecting again would not help, and is not needed.
            response = make_response(jsonify({
                'error': f'{off} is turned off for this lab by an administrator. It works again, without '
                         'connecting again, once they turn it back on.', 'reconnect': False, 'turned_off': True}), 401)
            response.headers['Cache-Control'] = 'no-store'
            return response
        response = make_response(jsonify({
            'error': 'This add-on is not connected to your account any more, or may not do this. '
                     'Connect it again from the program.', 'reconnect': True}), 401)
        response.headers['Cache-Control'] = 'no-store'
        return response
    target = request.headers.get('X-Original-URI', '') or '/'
    login = f'{PREFIX}/login?next={quote(safe_next(target), safe="/")}'
    if signed_in_account() is not None and must_change():
        login = f'{PREFIX}/#account'          # choose a new password first
    if request.method == 'GET' and 'text/html' in request.headers.get('Accept', ''):
        response = redirect(login)
    else:
        response = make_response(jsonify({'error': 'Sign in first', 'login_url': login}), 401)
    response.headers['Cache-Control'] = 'no-store'
    return response


# ---------------------------------------------------------------------------
# Signing in and out
# ---------------------------------------------------------------------------

# Guessing passwords: after GUESSES wrong ones for an account from one address
# within GUESS_WINDOW seconds, that address may not try that account again until
# the oldest of them is older than that. Only that address: someone else's
# guesses never lock the person out. The proxy also limits how often any one
# address may try at all (nginx/default.conf, suite_signin).
GUESSES = int(os.environ.get('SIGNIN_GUESSES', '10'))
GUESS_WINDOW = int(os.environ.get('SIGNIN_GUESS_MINUTES', '15')) * 60


def client_address() -> str:
    """The visitor's address, as the proxy saw it (X-Real-IP, which it always sets)."""
    return request.headers.get('X-Real-IP') or request.remote_addr or ''


def guess_wait(username: str, address: str) -> int:
    """Seconds before this address may try this account again; 0 when it may now."""
    since = time.time() - GUESS_WINDOW
    with labs.connect() as conn:
        conn.execute('DELETE FROM signin_failures WHERE at < ?', (since,))
        rows = conn.execute('SELECT at FROM signin_failures WHERE username = ? AND address = ? ORDER BY at DESC',
                            (username, address)).fetchall()
    if len(rows) < GUESSES:
        return 0
    return max(1, int(rows[GUESSES - 1]['at'] - since))


def note_guess(username: str, address: str) -> None:
    with labs.connect() as conn:
        conn.execute('INSERT INTO signin_failures (username, address, at) VALUES (?, ?, ?)',
                     (username, address, time.time()))


def forget_guesses(username: str, address: str) -> None:
    with labs.connect() as conn:
        conn.execute('DELETE FROM signin_failures WHERE username = ? AND address = ?', (username, address))


@app.route('/api/session')
def session_status():
    account = signed_in_account()
    user = None
    if account is not None:
        mine = labs.labs_of(account['username'])
        user = {'username': account['username'], 'display_name': labs.display_name(account['username']),
                # Their ORCID iD, as 0000-0002-1825-0097, or None.
                'orcid': labs.orcid(account['username']),
                'is_admin': account['is_admin'],
                'role': role_of(account), 'lab': mine[0]['lab'] if mine else None,
                # Their role in their labs alone: what counts inside the tools.
                'lab_role': lab_role_of(account),
                'labs': [{'lab': m['lab'], 'role': m['role']} for m in mine], 'must_change': must_change(),
                # Why they must: a password someone else chose ({'set_by', 'set_at'}), else the default.
                'password_set_by': labs.password_set_by_other(account['username']) if must_change() else None,
                'teaching': account['username'] in labs.teaching_accounts()}
    return jsonify({'authenticated': account is not None, 'user': user,
                    'registration_open': labs.registration_open(), 'version': APP_VERSION,
                    # The demo login, for the sign-in page, when the operator offers it (demo/README.md).
                    'demo': labs.demo_login()})


@app.route('/login', methods=['GET'])
def login_page():
    if signed_in_account() is not None:
        return redirect(safe_next(request.args.get('next', '')))
    return send_file(PAGES / 'login.html', max_age=0)


@app.route('/login', methods=['POST'])
@app.route('/api/login', methods=['POST'])
def login():
    data = json_body()
    if data is None:
        return jsonify({'error': 'Send the username and password as JSON'}), 400
    password = str(data.get('password') or '')
    name = str(data.get('username') or '')
    who, address = name.strip().lower(), client_address()
    wait = guess_wait(who, address)
    if wait:
        minutes = -(-wait // 60)
        response = jsonify({'error': f'Too many wrong passwords. Try again in {minutes} minute{"s" if minutes > 1 else ""}, '
                                     'or ask an administrator to set a new password.'})
        response.headers['Retry-After'] = str(wait)
        return response, 429
    account = directory.find(name)
    if account is None or not directory.check_password(account, password):
        note_guess(who, address)
        time.sleep(1)       # blunt the obvious guessing attack
        return jsonify({'error': 'Wrong username or password'}), 401
    forget_guesses(who, address)
    if labs.is_archived(account['username']):
        return jsonify({'error': 'This account is archived: its work is kept for the lab, but it no longer signs in. '
                                 'Ask your lab admin or an administrator if you need it back.'}), 403
    start_session(account)
    if password == MOCLO_DEFAULT_PASSWORD or (labs.password_set_by_other(account['username'])
                                              and account['username'] not in labs.teaching_accounts()):
        # The published default, or a password someone else chose (and so knows):
        # let them in only to choose their own.
        session['must_change'] = True
        return jsonify({'authenticated': True, 'username': account['username'], 'must_change': True,
                        'next': f'{PREFIX}/#account'})
    return jsonify({'authenticated': True, 'username': account['username'],
                    'next': safe_next(str(data.get('next') or ''))})


@app.route('/logout', methods=['GET', 'POST'])
@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    if request.method == 'GET':
        return redirect(f'{PREFIX}/login')
    return jsonify({'ok': True})


# ---------------------------------------------------------------------------
# Registering
# ---------------------------------------------------------------------------

@app.route('/register', methods=['GET'])
def register_page():
    if signed_in_account() is not None:
        return redirect(safe_next(request.args.get('next', '')))
    return send_file(PAGES / 'register.html', max_age=0)


@app.route('/api/labs')
def lab_choices():
    """The labs someone can join, for the registration form; never their codes."""
    first = not directory.anyone()
    return jsonify({
        'labs': [{'id': lab['id'], 'name': lab['name'], 'open': bool(lab['registration_code'])}
                 for lab in labs.all_labs()],
        'registration_open': labs.registration_open(),
        # The first account of an empty installation names its own lab.
        'code_required': labs.code_required() and not first,
        'default_lab': labs.default_lab_name(),
    })


@app.route('/api/register', methods=['POST'])
def register():
    if not labs.registration_open():
        return jsonify({'error': 'Registration is closed on this server'}), 403
    data = json_body()
    if data is None:
        return jsonify({'error': 'Send the form as JSON'}), 400
    username = str(data.get('username') or '').strip()
    try:
        lab = labs.check(str(data.get('lab') or ''), str(data.get('code') or ''),
                         directory.anyone())
        account = directory.create(username, str(data.get('password') or ''))
    except PermissionError as exc:
        time.sleep(1)       # blunt guessing of codes
        return jsonify({'error': str(exc)}), 403
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    labs.set_lab(account['username'], lab['id'])
    start_session(account)
    return jsonify({'authenticated': True, 'username': account['username'], 'lab': lab['name'],
                    'next': safe_next(str(data.get('next') or ''))}), 201


# ---------------------------------------------------------------------------
# Labs, codes and roles
# ---------------------------------------------------------------------------
#
# Administrators manage everything. Lab leads see their own lab, its members
# and its code (to hand out). Lab admins can also add people to their own lab
# (a new account, or one in no lab yet) and take people out of it. Only an
# administrator can create labs, generate or close codes, delete accounts, or
# change anyone's role.

def require_lab_admin(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        account = signed_in_account()
        if account is None:
            return jsonify({'error': 'Sign in first'}), 401
        if must_change():
            return jsonify({'error': 'Choose a new password first, under My account'}), 403
        role = role_of(account)
        if role not in ('admin', 'lab_admin', 'lab_lead'):
            return jsonify({'error': 'Only administrators and lab leads can manage labs'}), 403
        return fn(account, role, *args, **kwargs)
    return wrapper


def require_admin(fn):
    @wraps(fn)
    @require_lab_admin
    def wrapper(account, role, *args, **kwargs):
        if role != 'admin':
            return jsonify({'error': 'Only an administrator can do that'}), 403
        return fn(account, *args, **kwargs)
    return wrapper


@app.route('/')
def dashboard_page():
    if signed_in_account() is None:
        return redirect(f'{PREFIX}/login?next={PREFIX}/')
    return send_file(PAGES / 'dashboard.html', max_age=0)


@app.route('/admin')
def admin_page():
    """The Labs page that came before the dashboard: now one of its tabs."""
    return redirect(f'{PREFIX}/#labs')


@app.route('/api/account/password', methods=['POST'])
def change_password():
    """Your own password. You stay signed in; every other session ends."""
    account = signed_in_account()
    if account is None:
        return jsonify({'error': 'Sign in first'}), 401
    if account['username'] in labs.teaching_accounts():
        return jsonify({'error': 'This is a shared teaching account: its password stays as it is, '
                                 'so everyone can sign in with it'}), 403
    data = json_body() or {}
    if not directory.check_password(account, str(data.get('current') or '')):
        time.sleep(1)
        return jsonify({'error': 'Your current password is not right'}), 403
    new = str(data.get('new') or '')
    if new == MOCLO_DEFAULT_PASSWORD:
        return jsonify({'error': 'That is the published default password; choose one of your own'}), 400
    chosen_by = labs.password_set_by_other(account['username'])
    if chosen_by and directory.check_password(account, new):
        return jsonify({'error': f"{chosen_by['set_by']} chose that password; choose one of your own"}), 400
    try:
        start_session(directory.set_password(account['username'], new))
    except (ValueError, LookupError) as exc:
        return jsonify({'error': str(exc)}), 400
    if chosen_by:
        labs.clear_password_set_by_other(account['username'])
        labs.log_access(account['username'], 'chose own password', account['username'])
    return jsonify({'ok': True})


# ---------------------------------------------------------------------------
# The name shown for someone. Their username stays as it is: every tool records
# their work under it, and they sign in with it.
# ---------------------------------------------------------------------------

def _save_display_name(username: str, by: str):
    try:
        name = labs.set_display_name(username, str((json_body() or {}).get('name') or ''), by)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'ok': True, 'username': username, 'display_name': name})


@app.route('/api/account/name', methods=['PUT'])
def set_own_name():
    """Your own name, as shown beside your username. Empty shows the username alone again."""
    account = signed_in_account()
    if account is None:
        return jsonify({'error': 'Sign in first'}), 401
    if must_change():
        return jsonify({'error': 'Choose a new password first, under My account'}), 403
    if account['username'] in labs.teaching_accounts():
        return jsonify({'error': 'This is a shared teaching account: its name stays as it is'}), 403
    return _save_display_name(account['username'], account['username'])


def _may_name(account, role, target):
    """
    None if this person may change the target's name, else the reason.
    Administrators, anyone's. A lab admin, the name of someone in a lab they
    run, unless that person is an administrator.
    """
    if role == 'admin' or target['username'] == account['username']:
        return None
    run = managed_labs(account, role, 'lab_admin')
    if run and not target['is_admin'] and any(m['lab_id'] in run for m in labs.labs_of(target['username'])):
        return None
    return "Only an administrator, or a lab admin of their lab, can change someone else's name"


@app.route('/api/people/<username>/name', methods=['PUT'])
@require_lab_admin
def set_person_name(account, role, username):
    target, missing = _target_or_404(username)
    if missing:
        return missing
    refused = _may_name(account, role, target)
    if refused:
        return jsonify({'error': refused}), 403
    return _save_display_name(target['username'], account['username'])


# ---------------------------------------------------------------------------
# ORCID iD: who someone is outside the suite. Typed in, and checked for its form
# only (identifiers.py): nobody signs in at ORCID, and nothing is looked up.
# ---------------------------------------------------------------------------

def _save_orcid(username: str, by: str):
    if username in labs.teaching_accounts():
        return jsonify({'error': 'This is a shared teaching account, not one person: it has no ORCID iD'}), 403
    try:
        orcid = labs.set_orcid(username, str((json_body() or {}).get('orcid') or ''), by)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'ok': True, 'username': username, 'orcid': orcid})


@app.route('/api/account/orcid', methods=['PUT'])
def set_own_orcid():
    """Your own ORCID iD, typed with or without https://orcid.org/ in front. Empty clears it."""
    account = signed_in_account()
    if account is None:
        return jsonify({'error': 'Sign in first'}), 401
    if must_change():
        return jsonify({'error': 'Choose a new password first, under My account'}), 403
    return _save_orcid(account['username'], account['username'])


@app.route('/api/people/<username>/orcid', methods=['PUT'])
@require_admin
def set_person_orcid(account, username):
    """Someone else's ORCID iD: an administrator sets or clears it. Everyone sets their own."""
    target, missing = _target_or_404(username)
    if missing:
        return missing
    return _save_orcid(target['username'], account['username'])


# ---------------------------------------------------------------------------
# Label stock the lab buys itself
# ---------------------------------------------------------------------------
# The labels pages of Lab Stocks and the Seed Bank offer LabTAG's labels, which are in
# their own code. A lab that buys another roll measures it once here and everyone can
# then print on it. Anyone signed in may add one: whoever has the new roll in hand is
# the one who knows its size, and a wrong entry is corrected rather than dangerous.

def _label_stock_request():
    """The person, or the answer to send back when there is nobody signed in."""
    account = signed_in_account()
    if account is None:
        return None, (jsonify({'error': 'Sign in first'}), 401)
    return account, None


@app.route('/api/label-stocks')
def list_label_stocks():
    """Every label the lab has measured. Read by the labels page of each tool."""
    _, refused = _label_stock_request()
    if refused:
        return refused
    return jsonify({'label_stocks': labs.label_stocks()})


@app.route('/api/label-stocks', methods=['POST'])
def add_label_stock():
    account, refused = _label_stock_request()
    if refused:
        return refused
    try:
        stock = labs.create_label_stock(json_body() or {}, account['username'])
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'label_stock': stock})


@app.route('/api/label-stocks/<stock_id>', methods=['PATCH'])
def change_label_stock(stock_id):
    _, refused = _label_stock_request()
    if refused:
        return refused
    try:
        stock = labs.update_label_stock(stock_id, json_body() or {})
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    return jsonify({'label_stock': stock})


@app.route('/api/label-stocks/<stock_id>', methods=['DELETE'])
def remove_label_stock(stock_id):
    _, refused = _label_stock_request()
    if refused:
        return refused
    try:
        labs.delete_label_stock(stock_id)
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    return jsonify({'ok': True})


def _lab_row(lab: dict) -> dict:
    return {'id': lab['id'], 'name': lab['name'], 'members': lab['members'], 'archived_members': lab['archived_members'],
            'code': lab['registration_code'], 'code_updated_by': lab['code_updated_by'],
            'code_updated_at': lab['code_updated_at'],
            'chair_group_id': lab.get('chair_group_id'), 'chair_group': lab.get('chair_group'),
            # Its own ROR id, if it has one, and the one that counts for it: its own, else the installation's.
            'ror': lab.get('ror'), 'effective_ror': labs.effective_ror(lab)}


@app.route('/api/admin/overview')
@require_lab_admin
def overview(account, role):
    """
    What this person may see: everything for an admin; for a lab lead or lab
    admin, the labs they lead, their members, and each member's role there.
    """
    led = managed_labs(account, role)
    run = managed_labs(account, role, 'lab_admin')
    everyone = labs.all_lab_members()
    gone = labs.archived()
    names = labs.display_names()
    orcids = labs.orcids()
    people = []
    for person in directory.all_accounts():
        theirs = everyone.get(person['username'], [])
        shown = theirs if role == 'admin' else [m for m in theirs if m['lab_id'] in led]
        if role != 'admin' and not shown:
            continue
        first = theirs[0] if theirs else {}
        people.append({'username': person['username'], 'display_name': names.get(person['username']),
                       'can_rename': _may_name(account, role, person) is None,
                       'orcid': orcids.get(person['username']),
                       'created_at': person.get('created_at'),
                       'is_admin': bool(person['is_admin']),
                       'role': 'admin' if person['is_admin'] else
                       max((m['role'] for m in theirs), key=labs.RANK.get, default='member'),
                       # Their first lab, as one-lab views show it.
                       'lab_id': first.get('lab_id'), 'lab': first.get('lab'),
                       'labs': [{'lab_id': m['lab_id'], 'lab': m['lab'], 'role': m['role']} for m in shown],
                       'archived': gone.get(person['username']),
                       'can_archive': _may_archive(account, role, person) is None,
                       'can_see_work': _may_see_work(account, person) is None})
    return jsonify({
        'me': {'username': account['username'], 'role': role},
        'can_manage': role == 'admin',
        # Adds people to these labs and takes them out (administrators: any lab).
        'can_manage_members': bool(run),
        'manages': sorted(run),
        'codes_required': labs.code_required(),
        # The installation's ROR id (the Hosting tab), which counts for every lab without one of its own.
        'institution_ror': labs.institution_ror(),
        # runs: they are its lab admin (its code, who is in it, their roles there).
        'labs': [dict(_lab_row(lab), runs=lab['id'] in run)
                 for lab in labs.all_labs() if role == 'admin' or lab['id'] in led],
        # Chair groups, chosen by administrators: all of them for an administrator, else those of their labs.
        'chair_groups': [g for g in labs.chair_groups() if role == 'admin' or any(
            lab['chair_group_id'] == g['id'] for lab in labs.all_labs() if lab['id'] in led)],
        'users': people,
        # Accounts a lab admin may add to their labs: anyone but administrators. Not in the
        # demo, which sees none of the real accounts (labs.in_demo).
        'addable': sorted(p['username'] for p in directory.all_accounts()
                          if not p['is_admin'] and p['username'] not in gone)
                   if run and (role == 'admin' or not labs.in_demo(account['username'])) else [],
        'roles': list(labs.ROLES),
        'lab_roles': ['member', 'lab_lead', 'lab_admin'],
    })


@app.route('/api/admin/labs', methods=['POST'])
@require_admin
def create_lab(account):
    data = json_body() or {}
    try:
        lab = labs.create(str(data.get('name') or ''), account['username'])
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'lab': _lab_row(lab)}), 201


def _lab_or_404(lab_id):
    lab = labs.get(lab_id)
    return lab, (None if lab else (jsonify({'error': 'No such lab'}), 404))


@app.route('/api/admin/labs/<lab_id>', methods=['PATCH'])
@require_admin
def rename_lab(account, lab_id):
    lab, missing = _lab_or_404(lab_id)
    if missing:
        return missing
    try:
        labs.rename(lab_id, str((json_body() or {}).get('name') or ''))
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'lab': _lab_row(labs.get(lab_id))})


@app.route('/api/admin/labs/<lab_id>', methods=['DELETE'])
@require_admin
def delete_lab(account, lab_id):
    lab, missing = _lab_or_404(lab_id)
    if missing:
        return missing
    try:
        labs.delete(lab_id)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'ok': True})


@app.route('/api/admin/labs/<lab_id>/chair-group', methods=['PUT'])
@require_admin
def set_lab_chair_group(account, lab_id):
    """Puts a lab in a chair group, or in none (chair_group_id empty)."""
    lab, missing = _lab_or_404(lab_id)
    if missing:
        return missing
    try:
        labs.set_chair_group(lab_id, str((json_body() or {}).get('chair_group_id') or '') or None)
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    return jsonify({'lab': _lab_row(labs.get(lab_id))})


@app.route('/api/admin/labs/<lab_id>/ror', methods=['PUT'])
@require_lab_admin
def set_lab_ror(account, role, lab_id):
    """
    A lab's own ROR id, for a lab of another institution than the installation's
    (the Hosting tab); empty goes back to that one. The lab's own lab admin, or an
    administrator, as for its registration code. Checked for its form only.
    """
    refused = _may_manage_members(account, role, lab_id)
    if refused:
        return refused
    if role != 'admin' and labs.in_demo(account['username']):
        # The demo's labs are for showing: they stand for no institution.
        return jsonify({'error': 'The demo cannot change a lab\'s ROR id'}), 403
    try:
        labs.set_lab_ror(lab_id, str((json_body() or {}).get('ror') or ''))
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'lab': _lab_row(labs.get(lab_id))})


@app.route('/api/admin/chair-groups', methods=['POST'])
@require_admin
def create_chair_group(account):
    try:
        group = labs.create_chair_group(str((json_body() or {}).get('name') or ''), account['username'])
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'chair_group': group}), 201


@app.route('/api/admin/chair-groups/<group_id>', methods=['PATCH'])
@require_admin
def rename_chair_group(account, group_id):
    try:
        labs.rename_chair_group(group_id, str((json_body() or {}).get('name') or ''))
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    return jsonify({'ok': True})


@app.route('/api/admin/chair-groups/<group_id>', methods=['DELETE'])
@require_admin
def delete_chair_group(account, group_id):
    try:
        labs.delete_chair_group(group_id)
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    return jsonify({'ok': True})


@app.route('/api/admin/labs/<lab_id>/code', methods=['POST'])
@require_lab_admin
def new_lab_code(account, role, lab_id):
    """
    A freshly generated code; the old one stops working at once. The lab's own lab
    admin, or an administrator.
    """
    refused = _may_manage_members(account, role, lab_id)
    if refused:
        return refused
    labs.new_code(lab_id, account['username'])
    labs.log_access(account['username'], 'gave the lab a new registration code', lab_id=lab_id)
    return jsonify({'lab': _lab_row(labs.get(lab_id))})


@app.route('/api/admin/labs/<lab_id>/code', methods=['DELETE'])
@require_lab_admin
def close_lab(account, role, lab_id):
    """No code: the lab takes nobody new until it is given one again. Its lab admin, or an administrator."""
    refused = _may_manage_members(account, role, lab_id)
    if refused:
        return refused
    labs.close(lab_id, account['username'])
    labs.log_access(account['username'], 'closed the lab to new members', lab_id=lab_id)
    return jsonify({'lab': _lab_row(labs.get(lab_id))})


def _target_or_404(username):
    target = directory.find(username)
    return target, (None if target else (jsonify({'error': 'No such account'}), 404))


@app.route('/api/admin/users', methods=['POST'])
@require_admin
def create_user(account):
    """An account made by an administrator: no registration code needed."""
    data = json_body() or {}
    role = data.get('role') or 'member'
    if role not in labs.ROLES:
        return jsonify({'error': 'Choose administrator, lab admin, lab lead or member'}), 400
    lab_id = str(data.get('lab_id') or '')
    if lab_id and labs.get(lab_id) is None:
        return jsonify({'error': 'Choose one of the labs'}), 400
    if role in ('lab_admin', 'lab_lead') and not lab_id:
        return jsonify({'error': 'A lab lead or lab admin needs a lab'}), 400
    try:
        created = directory.create(str(data.get('username') or ''), str(data.get('password') or ''),
                                   is_admin=role == 'admin')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    if lab_id:
        labs.set_lab(created['username'], lab_id)
    if role in ('lab_admin', 'lab_lead'):
        labs.set_role(created['username'], role, lab_id)
    _password_chosen_for(created['username'], account['username'])
    labs.log_access(account['username'], 'made the account', created['username'], lab_id or None,
                    ROLE_LABELS.get(role, role))
    return jsonify({'ok': True, 'username': created['username']}), 201


@app.route('/api/admin/users/<username>', methods=['DELETE'])
@require_admin
def delete_user(account, username):
    target, missing = _target_or_404(username)
    if missing:
        return missing
    if target['username'] == account['username']:
        return jsonify({'error': 'You cannot remove your own account'}), 400
    try:
        directory.delete(target['username'])
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    labs.forget(target['username'])
    addons.forget(target['username'])
    labs.log_access(account['username'], 'removed the account', target['username'])
    return jsonify({'ok': True})


@app.route('/api/admin/users/<username>/password', methods=['PUT'])
@require_admin
def set_user_password(account, username):
    """Set someone's password, when they have forgotten theirs. Their sessions end."""
    target, missing = _target_or_404(username)
    if missing:
        return missing
    if target['username'] == account['username']:
        return jsonify({'error': 'Change your own password under My account'}), 400
    password = str((json_body() or {}).get('password') or '')
    if password == MOCLO_DEFAULT_PASSWORD:
        return jsonify({'error': 'Choose another password'}), 400
    try:
        directory.set_password(target['username'], password)
    except (ValueError, LookupError) as exc:
        return jsonify({'error': str(exc)}), 400
    _password_chosen_for(target['username'], account['username'])
    labs.log_access(account['username'], 'set a new password', target['username'])
    return jsonify({'ok': True})


@app.route('/api/admin/users/<username>/lab', methods=['PUT'])
@require_admin
def set_user_lab(account, username):
    target, missing = _target_or_404(username)
    if missing:
        return missing
    lab_id = str((json_body() or {}).get('lab_id') or '')
    refused = _joining_self(account, target, lab_id)
    if refused:
        return refused
    try:
        labs.set_lab(target['username'], lab_id)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    labs.log_access(account['username'], 'set the lab' if lab_id else 'took out of every lab',
                    target['username'], lab_id or None)
    return jsonify({'ok': True})


@app.route('/api/admin/users/<username>/role', methods=['PUT'])
@require_admin
def set_user_role(account, username):
    target, missing = _target_or_404(username)
    if missing:
        return missing
    role = (json_body() or {}).get('role')
    if role not in labs.ROLES:
        return jsonify({'error': 'Choose administrator, lab admin, lab lead or member'}), 400
    if target['username'] == account['username']:
        return jsonify({'error': 'You cannot change your own role'}), 400
    try:
        if role in ('lab_admin', 'lab_lead'):
            labs.set_role(target['username'], role)
        directory.set_admin(target['username'], role == 'admin')
        if role not in ('lab_admin', 'lab_lead') and labs.labs_of(target['username']):
            labs.set_role(target['username'], 'member')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    labs.log_access(account['username'], 'set the role', target['username'], detail=ROLE_LABELS.get(role, role))
    return jsonify({'ok': True})


@app.route('/api/admin/users/<username>/admin', methods=['PUT'])
@require_admin
def set_user_admin(account, username):
    """Make someone an administrator, or not; their labs and roles in them stay."""
    target, missing = _target_or_404(username)
    if missing:
        return missing
    if target['username'] == account['username']:
        return jsonify({'error': 'You cannot change your own role'}), 400
    made = bool((json_body() or {}).get('admin'))
    try:
        directory.set_admin(target['username'], made)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    labs.log_access(account['username'], 'made an administrator' if made else 'no longer an administrator',
                    target['username'])
    return jsonify({'ok': True})


# ---------------------------------------------------------------------------
# A lab's members, for its lab admin (and administrators)
# ---------------------------------------------------------------------------

def _may_manage_members(account, role, lab_id):
    """An administrator, any lab; a lab admin, their own lab only."""
    if labs.get(lab_id) is None:
        return jsonify({'error': 'No such lab'}), 404
    if role == 'admin' or labs.role_in(account['username'], lab_id) == 'lab_admin':
        return None
    return jsonify({'error': 'Only an administrator, or the lab\'s own lab admin, can change who is in it'}), 403


@app.route('/api/lab/<lab_id>/members', methods=['POST'])
@require_lab_admin
def add_member(account, role, lab_id):
    """
    Add someone to a lab: a new account (username and password), or an
    existing one (username alone), which keeps its other labs. With 'role',
    an administrator also says their role there; a lab admin adds members.
    """
    refused = _may_manage_members(account, role, lab_id)
    if refused:
        return refused
    if role != 'admin' and labs.in_demo(account['username']):
        # The demo is for looking around: it makes no accounts on this server and brings no one in.
        return jsonify({'error': 'The demo cannot add people to a lab'}), 403
    data = json_body() or {}
    username = str(data.get('username') or '').strip()
    password = str(data.get('password') or '')
    lab_role = str(data.get('role') or 'member') if role == 'admin' else 'member'
    if lab_role not in labs.RANK:
        return jsonify({'error': 'Choose lab admin, lab lead or member'}), 400
    if password:
        if password == MOCLO_DEFAULT_PASSWORD:
            return jsonify({'error': 'Choose another password'}), 400
        try:
            created = directory.create(username, password, is_admin=False)
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
        labs.add(created['username'], lab_id, lab_role)
        _password_chosen_for(created['username'], account['username'])
        labs.log_access(account['username'], 'made the account', created['username'], lab_id,
                        ROLE_LABELS.get(lab_role, lab_role))
        return jsonify({'ok': True, 'username': created['username'], 'created': True}), 201
    target = directory.find(username)
    if target is None:
        return jsonify({'error': 'No such account: give a password as well to make a new one'}), 404
    if target['is_admin'] and role != 'admin':
        return jsonify({'error': 'Only an administrator adds an administrator to a lab'}), 400
    if labs.role_in(target['username'], lab_id) is not None:
        return jsonify({'error': f"{target['username']} is in this lab already"}), 400
    refused = _joining_self(account, target, lab_id)
    if refused:
        return refused
    labs.add(target['username'], lab_id, lab_role)
    labs.log_access(account['username'], 'added to the lab', target['username'], lab_id,
                    ROLE_LABELS.get(lab_role, lab_role))
    return jsonify({'ok': True, 'username': target['username'], 'created': False}), 201


@app.route('/api/lab/<lab_id>/members/<username>', methods=['PUT'])
@require_lab_admin
def set_member_role(account, role, lab_id, username):
    """
    Someone's role in a lab: member, lab lead or lab admin. The lab's own lab admin
    (for its members and lab leads; another lab admin's role is an administrator's
    to change), or an administrator. Nobody their own, which for an administrator
    would open the lab's work to them.
    """
    refused = _may_manage_members(account, role, lab_id)
    if refused:
        return refused
    target, missing = _target_or_404(username)
    if missing:
        return missing
    if target['username'] == account['username']:
        return jsonify({'error': 'You cannot change your own role in a lab: another lab admin of it can'}), 403
    there = labs.role_in(target['username'], lab_id)
    if there is None:
        return jsonify({'error': f"{target['username']} is not in this lab"}), 400
    if role != 'admin' and there == 'lab_admin':
        return jsonify({'error': "Only an administrator changes another lab admin's role"}), 403
    lab_role = str((json_body() or {}).get('role') or '')
    try:
        labs.set_role(target['username'], lab_role, lab_id)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    labs.log_access(account['username'], 'set the role in the lab', target['username'], lab_id,
                    ROLE_LABELS.get(lab_role, lab_role))
    return jsonify({'ok': True})


def lab_role_of(account) -> str:
    """Their highest role in any of their labs, being an administrator left out."""
    return max((m['role'] for m in labs.labs_of(account['username'])), key=labs.RANK.get, default='member')


def _may_see_work(account, target):
    """
    None if this person may read the report of the target's work, else the reason.
    Judged by their roles in their labs alone: being an administrator opens no one's
    work. Themselves; a lab admin, someone (not a lab admin) whose labs are all
    theirs to run; a lab lead, a member of labs that are all ones they lead. And a
    lab admin who has left, to a lab admin of a lab they were lab admin of, so their
    work stays reachable by their own lab.
    """
    if target['username'] == account['username']:
        return None
    theirs = labs.labs_of(target['username'])
    if not theirs:
        return 'Their work is in no lab: only they can see a report of it'
    mine = {m['lab_id']: m['role'] for m in labs.labs_of(account['username'])}
    run = {lab for lab, r in mine.items() if r == 'lab_admin'}
    led = {lab for lab, r in mine.items() if labs.RANK[r] >= labs.RANK['lab_lead']}
    if any(m['role'] == 'lab_admin' for m in theirs):
        if target['username'] in labs.archived() and any(
                m['role'] == 'lab_admin' and m['lab_id'] in run for m in theirs):
            return None
        return "A lab admin's work is theirs: their lab sees it once they have left"
    if all(m['lab_id'] in run for m in theirs):
        return None
    if all(m['lab_id'] in led for m in theirs) and all(m['role'] == 'member' for m in theirs):
        return None
    return 'Only the lab admin or lab lead of every lab they are in sees the work of someone'


def _password_chosen_for(username: str, by: str) -> None:
    """A password `by` chose for them: it signs them in once, to choose their own."""
    if username not in labs.teaching_accounts():
        labs.mark_password_set_by_other(username, by)


def _joining_self(account, target, lab_id):
    """
    An administrator putting themselves in a lab: only one nobody is in yet (a new
    lab, say), since a lab's work opens to its members. Into a lab with people in
    it, its lab admin adds them. None when allowed, else the refusal.
    """
    if target['username'] != account['username'] or not lab_id:
        return None
    if labs.role_in(account['username'], lab_id) == 'lab_admin':
        return None
    if any(lab_id in {m['lab_id'] for m in theirs} for theirs in labs.all_lab_members().values()):
        return jsonify({'error': "You cannot add yourself to a lab that has people in it: its lab admin can"}), 403
    return None


def _may_archive(account, role, target):
    """
    None if this person may archive (or bring back) the target, and see the report
    of their work, else the reason. Administrators, anyone but themselves. A lab
    admin, someone whose labs are all theirs to run (so no lab admin locks out
    another lab's people), who is not an administrator or a lab admin. A lab lead,
    a member (not a lead) of labs that are all ones they lead.
    """
    if target['username'] == account['username']:
        return 'You cannot archive yourself'
    if role == 'admin':
        return None
    theirs = labs.labs_of(target['username'])
    if target['is_admin'] or any(m['role'] == 'lab_admin' for m in theirs):
        return 'Only an administrator archives an administrator or a lab admin'
    if not theirs:
        return 'Only an administrator archives someone in no lab'
    run = managed_labs(account, role, 'lab_admin')
    if all(m['lab_id'] in run for m in theirs):
        return None
    led = managed_labs(account, role, 'lab_lead')
    if all(m['lab_id'] in led for m in theirs):
        if all(m['role'] == 'member' for m in theirs):
            return None
        return 'A lab lead archives the members of their labs; a lab admin or an administrator archives a lab lead'
    return 'Only an administrator, or the lab lead or lab admin of every lab they are in, archives someone'


def _work_report(account, target) -> dict:
    """The report of the target's work in every tool (activity.py), with their labs and whether they left."""
    person = {'labs': labs.labs_of(target['username']), 'archived': labs.archived().get(target['username'])}
    return activity.report(target['username'], person, account['username'])


@app.route('/api/people/<username>/archive', methods=['POST', 'DELETE'])
@require_lab_admin
def archive_person(account, role, username):
    """
    POST: they have left. Their account, their labs and all their work stay -
    their notebook, plasmids, stocks, seeds, parts - for their labs' leads and lab
    admins; they no longer sign in (any session ends), and the tools leave them
    out of their lists of people and free their bookings ahead. DELETE: back.
    """
    target, missing = _target_or_404(username)
    if missing:
        return missing
    refused = _may_archive(account, role, target)
    if refused:
        return jsonify({'error': refused}), 403
    report = None
    labs.log_access(account['username'], 'archived' if request.method == 'POST' else 'brought back',
                    target['username'])
    if request.method == 'POST':
        labs.archive(target['username'], account['username'])
        # A record of their work as it stands the day they leave, kept with the suite's data.
        try:
            report = activity.keep_copy(labs.db_path(), _work_report(account, target))
        except OSError:
            report = None
    else:
        labs.restore(target['username'])
    return jsonify({'ok': True, 'archived': labs.archived().get(target['username']), 'report': report})


@app.route('/api/people/<username>/report')
@require_lab_admin
def work_report(account, role, username):
    """
    Everything they made or own in every tool, as a page to read or print (or, with
    ?format=csv, a spreadsheet), for their labs' lab admins and leads (_may_see_work);
    not for an administrator as such. ?copy= opens the copy
    kept when they were archived instead of the report as it is now; ?copies=1 lists those.
    """
    target, missing = _target_or_404(username)
    if missing:
        return missing
    refused = _may_see_work(account, target)
    if refused:
        return jsonify({'error': refused}), 403
    fmt = 'csv' if request.args.get('format') == 'csv' else 'html'
    if request.args.get('copies'):
        return jsonify({'copies': activity.copies(labs.db_path(), target['username'])})
    stem = f"work-of-{target['username']}"
    if request.args.get('copy'):
        path = activity.copy_file(labs.db_path(), target['username'], request.args['copy'], fmt)
        if path is None:
            return jsonify({'error': 'No such copy'}), 404
        return send_file(path, mimetype='text/csv' if fmt == 'csv' else 'text/html',
                         as_attachment=fmt == 'csv', download_name=f"{stem}-{request.args['copy']}.{fmt}")
    rep = _work_report(account, target)
    rep['copies'] = activity.copies(labs.db_path(), target['username'])
    if fmt == 'csv':
        res = make_response(activity.as_csv(rep))
        res.headers['Content-Type'] = 'text/csv; charset=utf-8'
        res.headers['Content-Disposition'] = f'attachment; filename="{stem}.csv"'
    else:
        res = make_response(activity.as_html(rep))
        res.headers['Content-Type'] = 'text/html; charset=utf-8'
    res.headers['Cache-Control'] = 'no-store'
    return res


@app.route('/api/access-log')
def access_log():
    """
    Who changed whose access: an administrator, all of it (it holds no lab data);
    a lab admin, what concerns their labs and the people in them; anyone else, what
    concerns them.
    """
    account = signed_in_account()
    if account is None:
        return jsonify({'error': 'Sign in first'}), 401
    if must_change():
        return jsonify({'error': 'Choose a new password first, under My account'}), 403
    if account['is_admin']:
        entries = labs.access_log()
    else:
        run = {m['lab_id'] for m in labs.labs_of(account['username']) if m['role'] == 'lab_admin'}
        people = {account['username']} | {u for u, theirs in labs.all_lab_members().items()
                                          if any(m['lab_id'] in run for m in theirs)}
        entries = labs.access_log(targets=people, lab_ids=run)
    names = labs.display_names()
    for e in entries:
        e['actor_name'] = names.get(e['actor'])
        e['target_name'] = names.get(e['target'])
    return jsonify({'entries': entries})


@app.route('/api/lab/<lab_id>/members/<username>', methods=['DELETE'])
@require_lab_admin
def remove_member(account, role, lab_id, username):
    """
    Take someone out of a lab. Their account, their own work and their other
    labs stay; they no longer see this lab's records. A lab admin takes out
    members and lab leads, not administrators, other lab admins, or themselves.
    """
    refused = _may_manage_members(account, role, lab_id)
    if refused:
        return refused
    target, missing = _target_or_404(username)
    if missing:
        return missing
    there = labs.role_in(target['username'], lab_id)
    if there is None:
        return jsonify({'error': f"{target['username']} is not in this lab"}), 400
    if target['username'] == account['username'] and role != 'admin':
        return jsonify({'error': 'You cannot take yourself out of the lab'}), 400
    if role != 'admin' and (target['is_admin'] or there == 'lab_admin'):
        return jsonify({'error': 'Only an administrator can take an administrator or a lab admin out of a lab'}), 403
    labs.remove(target['username'], lab_id)
    labs.log_access(account['username'], 'took out of the lab', target['username'], lab_id)
    return jsonify({'ok': True})


# ---------------------------------------------------------------------------
# Hosting: the suite at an address of its own
# ---------------------------------------------------------------------------
#
# The Hosting tab: the settings an administrator changes for the suite reached
# at a public address (labs.HOSTING), and how it stands - the certificate the
# proxy serves, sign-in cookies, registration, and administrators still on the
# published default password. The last backup the tab asks the backup console.

# The proxy, as this service reaches it on the suite's network, for the
# certificate it serves.
PROXY_HOST = os.environ.get('SUITE_PROXY_HOST', 'proxy')


def _cert_names(cert) -> dict:
    """What the dashboard shows of a certificate (a cryptography x509 object)."""
    from cryptography import x509
    from cryptography.x509.oid import NameOID

    def name(of, oid):
        found = of.get_attributes_for_oid(oid)
        return found[0].value if found else None
    try:
        dns = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        names = dns.get_values_for_type(x509.DNSName) + [str(ip) for ip in dns.get_values_for_type(x509.IPAddress)]
    except x509.ExtensionNotFound:
        names = []
    until = getattr(cert, 'not_valid_after_utc', None) or cert.not_valid_after.replace(tzinfo=timezone.utc)
    return {
        'subject': name(cert.subject, NameOID.COMMON_NAME),
        'issuer': name(cert.issuer, NameOID.ORGANIZATION_NAME) or name(cert.issuer, NameOID.COMMON_NAME),
        'names': names,
        'expires': until.isoformat(),
        'days_left': (until - datetime.now(timezone.utc)).days,
    }


def _covers(names, host: str) -> bool:
    host = host.lower()
    for n in (n.lower() for n in names):
        if n == host or (n.startswith('*.') and host.count('.') == n.count('.') and host.endswith(n[1:])):
            return True
    return False


def served_certificate(host: str) -> dict:
    """
    The certificate the proxy serves for this host name, and whether a computer
    that has never trusted the lab's own authority trusts it (a certificate from
    a public or university authority does; the lab's own does not).
    """
    trusted, problem = True, None
    try:
        with socket.create_connection((PROXY_HOST, 443), timeout=4) as raw:
            with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True)
    except ssl.SSLCertVerificationError as exc:
        trusted, problem = False, exc.verify_message or str(exc)
        der = None
    except OSError as exc:
        return {'error': f'The proxy could not be reached ({exc})'}
    if der is None:
        unchecked = ssl.create_default_context()
        unchecked.check_hostname = False
        unchecked.verify_mode = ssl.CERT_NONE
        try:
            with socket.create_connection((PROXY_HOST, 443), timeout=4) as raw:
                with unchecked.wrap_socket(raw, server_hostname=host) as tls:
                    der = tls.getpeercert(binary_form=True)
        except OSError as exc:
            return {'error': f'The proxy could not be reached ({exc})'}
    info = {'trusted': trusted, 'problem': problem}
    try:
        from cryptography import x509
        info.update(_cert_names(x509.load_der_x509_certificate(der)))
        info['covers_host'] = _covers(info['names'], host)
    except ImportError:
        pass
    return info


def _hosting_settings() -> dict:
    out = {}
    for key, env in labs.HOSTING.items():
        set_here = labs.hosting_set_in_dashboard(key)
        out[key] = {'from': 'dashboard' if set_here else ('env' if os.environ.get(env) else 'default'),
                    'env': env}
    out['public_url']['value'] = labs.public_url()
    out['allow_registration']['value'] = labs.registration_open()
    out['require_registration_code']['value'] = labs.code_required()
    # The institution's ROR id: the dashboard's alone, with no .env value behind it,
    # because the tools read it straight from suite.db.
    out['ror'] = {'value': labs.institution_ror()}
    return out


@app.route('/api/admin/hosting')
@require_admin
def hosting(account):
    public = urlsplit(labs.public_url())
    viewing = (request.host or '').split(':')[0].lower()
    host = public.hostname or viewing
    admins = [a for a in directory.all_accounts() if a['is_admin']]
    return jsonify({
        'settings': _hosting_settings(),
        'status': {
            'viewing_host': viewing,
            'public_host': public.hostname,
            'certificate': served_certificate(host),
            'cookies_https_only': bool(app.config.get('SESSION_COOKIE_SECURE')),
            'hsts': public.scheme == 'https',
            'guesses': {'allowed': GUESSES, 'minutes': GUESS_WINDOW // 60},
            'admins': [a['username'] for a in admins],
            'admins_on_default_password': [a['username'] for a in admins
                                           if directory.check_password(a, MOCLO_DEFAULT_PASSWORD)],
            'session_days': app.config['PERMANENT_SESSION_LIFETIME'].days,
        },
    })


@app.route('/api/admin/hosting', methods=['PUT'])
@require_admin
def change_hosting(account):
    """
    Any of public_url (a string, '' for none), allow_registration and
    require_registration_code (true or false); a key given as null goes back to
    .env's value. And ror, the institution's ROR id (a string; '' or null for none).
    """
    data = json_body()
    if data is None:
        return jsonify({'error': 'Send the settings as JSON'}), 400
    unknown = set(data) - set(labs.HOSTING) - {'ror'}
    if unknown:
        return jsonify({'error': f'Not a hosting setting: {", ".join(sorted(unknown))}'}), 400
    changes = {}
    if 'ror' in data:
        try:
            identifiers.clean_ror(str(data['ror'] or ''))
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
    for key, value in data.items():
        if key == 'ror':
            continue
        if value is None:
            changes[key] = None
        elif key == 'public_url':
            try:
                changes[key] = labs.clean_public_url(str(value))
            except ValueError as exc:
                return jsonify({'error': str(exc)}), 400
        elif isinstance(value, bool):
            changes[key] = 'true' if value else 'false'
        else:
            return jsonify({'error': f'{key} is true or false'}), 400
    for key, value in changes.items():
        labs.set_hosting(key, value)
    if 'ror' in data:
        labs.set_institution_ror(str(data['ror'] or ''))
    return jsonify({'settings': _hosting_settings()})


# ---------------------------------------------------------------------------
# The HPC Terminal's networks
# ---------------------------------------------------------------------------

def _terminal_networks() -> dict:
    saved = labs.terminal_networks()
    env = os.environ.get('TERMINAL_ALLOWED_NETWORKS', '').strip()
    return {
        'networks': saved['networks'] if saved else
        [{'network': n.strip(), 'note': 'from .env'} for n in env.split(',') if n.strip()],
        'from': 'dashboard' if saved else ('env' if env else 'default'),
        'changed': saved['changed'] if saved else None,
        'limit': [str(n) for n in labs.terminal_network_limit()],
    }


@app.route('/api/admin/terminal')
@require_admin
def terminal_networks(account):
    return jsonify(_terminal_networks())


@app.route('/api/admin/terminal', methods=['PUT'])
@require_admin
def change_terminal_networks(account):
    """
    {"networks": [{"network": "192.168.2.0/24", "note": "lab LAN"}, ...]}: the networks the HPC Terminal may
    connect to, at once. {"networks": null} goes back to .env's (TERMINAL_ALLOWED_NETWORKS).
    """
    data = json_body()
    if data is None or 'networks' not in data:
        return jsonify({'error': 'Send the networks as JSON'}), 400
    if data['networks'] is None:
        labs.set_terminal_networks(None, account['username'])
        print(f"[portal] {account['username']} set the HPC Terminal's networks back to .env's", flush=True)
        return jsonify(_terminal_networks())
    if not isinstance(data['networks'], list) or not data['networks']:
        return jsonify({'error': 'Name at least one network (or go back to .env\u2019s)'}), 400
    cleaned, seen = [], set()
    for entry in data['networks'][:100]:
        if not isinstance(entry, dict):
            return jsonify({'error': 'Each network is {"network": ..., "note": ...}'}), 400
        try:
            net = labs.clean_terminal_network(str(entry.get('network') or ''))
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
        if net not in seen:
            seen.add(net)
            cleaned.append({'network': net, 'note': str(entry.get('note') or '').strip()[:120]})
    labs.set_terminal_networks(cleaned, account['username'])
    print(f"[portal] {account['username']} set the HPC Terminal's networks: "
          f"{', '.join(e['network'] for e in cleaned)}", flush=True)
    return jsonify(_terminal_networks())


# ---------------------------------------------------------------------------
# The rest
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Add-ons: programs on people's own computers that send work into the suite
# (addons.py). Pairing needs no sign-in from the program; the person connects
# it here, signed in.
# ---------------------------------------------------------------------------

def _signed_in_fully():
    """The person, or the answer to send back: nobody signed in, or a password still to choose."""
    account = signed_in_account()
    if account is None:
        return None, (jsonify({'error': 'Sign in first'}), 401)
    if must_change():
        return None, (jsonify({'error': 'Choose a new password first, under My account'}), 403)
    return account, None


@app.route('/api/addons/pair/start', methods=['POST'])
def addon_pair_start():
    """A program asks to be connected: {addon, device}. It shows the code; the person connects it."""
    data = json_body()
    if data is None:
        return jsonify({'error': 'Send {addon, device} as JSON'}), 400
    try:
        started = addons.start_pairing(str(data.get('addon') or ''), str(data.get('device') or ''), client_address())
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except OverflowError as exc:
        return jsonify({'error': str(exc)}), 429
    code = started['code']
    started['connect_url'] = f'{PREFIX}/addons/connect?code={quote(code)}'
    response = jsonify(started)
    response.headers['Cache-Control'] = 'no-store'
    return response, 201


@app.route('/api/addons/pair/poll', methods=['POST'])
def addon_pair_poll():
    """
    The program, waiting: {pairing} (its secret). 202 while waiting; 200 with the
    token once connected (the only time it is given); 403, 410 or 404 otherwise.
    """
    data = json_body()
    if data is None:
        return jsonify({'error': 'Send {pairing} as JSON'}), 400
    result = addons.poll(str(data.get('pairing') or ''), account_stamp)
    status = {'pending': 202, 'connected': 200, 'denied': 403, 'expired': 410}.get(result['status'], 404)
    response = jsonify(result)
    response.headers['Cache-Control'] = 'no-store'
    return response, status


@app.route('/addons/connect')
def addon_connect_page():
    if signed_in_account() is None:
        return redirect(f"{PREFIX}/login?next={quote(PREFIX + '/addons/connect?' + request.query_string.decode(), safe='/')}")
    if must_change():
        return redirect(f'{PREFIX}/#account')
    return send_file(PAGES / 'connect.html', max_age=0)


@app.route('/addons/<addon_id>/download')
def addon_download(addon_id):
    """The plugin for an add-on, for a signed-in person to install in the program (Zotero)."""
    if signed_in_account() is None:
        return redirect(f"{PREFIX}/login?next={quote(PREFIX + '/addons/' + addon_id + '/download', safe='/')}")
    packed = addons.plugin_package(addon_id)
    if packed is None:
        # A person's browser comes here: words, not JSON.
        response = make_response('There is no plugin to download for this add-on: it may be turned off for the lab. '
                                 'See Add-ons on your account page.', 404)
        response.mimetype = 'text/plain'
        return response
    data, name = packed
    # Saved as a file, for Zotero: as application/x-xpinstall, Firefox would try to install it in itself.
    return send_file(io.BytesIO(data), mimetype='application/octet-stream', as_attachment=True, download_name=name,
                     max_age=0)


@app.route('/api/addons/pairings/<code>')
def addon_pairing(code):
    """What the person is asked to connect, by the code the program shows."""
    _, refused = _signed_in_fully()
    if refused:
        return refused
    found = addons.pairing(code)
    if found is None:
        return jsonify({'error': 'There is no such code, or it has expired or was already used. Check it, or start connecting again in the program.'}), 404
    return jsonify({'pairing': found})


@app.route('/api/addons/pairings/<code>', methods=['POST'])
def addon_pairing_decide(code):
    """{connect: true} connects the computer to this person's account; false refuses it."""
    account, refused = _signed_in_fully()
    if refused:
        return refused
    data = json_body()
    if data is None or not isinstance(data.get('connect'), bool):
        return jsonify({'error': 'Send {connect: true or false} as JSON'}), 400
    if account['username'] in labs.teaching_accounts():
        return jsonify({'error': 'A shared teaching account cannot connect add-ons'}), 403
    try:
        found = addons.decide(code, account['username'], data['connect'])
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    return jsonify({'ok': True, 'connected': data['connect'], 'pairing': found})


@app.route('/api/addons')
def addon_list():
    """The add-ons the lab may use, this person's connected computers, and (for an administrator) all of them."""
    account, refused = _signed_in_fully()
    if refused:
        return refused
    is_admin = bool(account['is_admin'])
    devices = addons.devices(account['username'])
    # Someone whose computer uses an add-on the lab has turned off sees it, marked off, rather than losing it.
    theirs = {d['addon'] for d in devices}
    listed = [a for a in addons.listed(include_off=True) if is_admin or a['enabled'] or a['id'] in theirs]
    return jsonify({'addons': listed, 'devices': devices,
                    'can_manage': is_admin,
                    'teaching': account['username'] in labs.teaching_accounts()})


@app.route('/api/addons/devices/<device_id>', methods=['DELETE'])
def addon_disconnect(device_id):
    account, refused = _signed_in_fully()
    if refused:
        return refused
    try:
        return jsonify(addons.disconnect(account['username'], device_id))
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404


@app.route('/api/admin/addons/<addon_id>', methods=['PUT'])
@require_admin
def addon_turn_on_off(account, addon_id):
    """{enabled}: whether the lab may use this add-on. Off stops every connected computer's token at once."""
    data = json_body()
    if data is None or not isinstance(data.get('enabled'), bool):
        return jsonify({'error': 'Send {enabled: true or false} as JSON'}), 400
    try:
        addon = addons.set_enabled(addon_id, data['enabled'], account['username'])
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    labs.log_access(account['username'], f"turned {addon['name']} {'on' if data['enabled'] else 'off'}")
    return jsonify({'addon': addon})


@app.route('/style.css')
def stylesheet():
    return send_file(PAGES / 'style.css', max_age=0)


@app.route('/glyphs/<name>.svg')
def glyph(name):
    """Small icons for inside pages (docs/icon/make_glyphs.py): the dashboard's tabs."""
    path = PAGES / 'glyphs' / f'{name}.svg'
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,30}', name) or not path.is_file():
        return jsonify({'error': 'No such glyph'}), 404
    return send_file(path, mimetype='image/svg+xml', max_age=0)


@app.route('/icons/<name>.svg')
def tool_icon(name):
    """The tools' icons, in Trellis Tools' style (docs/icon/make_tool_icons.py draws them)."""
    path = PAGES / 'icons' / f'{name}.svg'
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,30}', name) or not path.is_file():
        return jsonify({'error': 'No such icon'}), 404
    return send_file(path, mimetype='image/svg+xml', max_age=0)


@app.route('/trellis.css')
def trellis_css():
    """Trellis Tools' look (design/trellis.css), for the suite's own pages."""
    return send_file(PAGES / 'trellis.css', mimetype='text/css', max_age=0)


@app.route('/modules.js')
def modules_js():
    """The row of the suite's tools in the bar, and their keyboard shortcuts (design/modules.js)."""
    return send_file(PAGES / 'modules.js', mimetype='text/javascript', max_age=0)


@app.route('/trellis.svg')
def icon():
    """Trellis Tools' icon (docs/icon/make_icon.py draws it), here so the sign-in page has it too."""
    return send_file(PAGES / 'trellis.svg', mimetype='image/svg+xml', max_age=0)


@app.route('/health')
def health():
    return jsonify({'status': 'healthy', 'version': APP_VERSION,
                    'directory': directory.moclo_db().exists() or directory.editor_db().exists()})


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5003)
