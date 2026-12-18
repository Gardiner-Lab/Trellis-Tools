"""
Tests for the suite's sign-in, registration and labs service.

    python -m pytest portal/
"""

import importlib
import sqlite3
import sys
from pathlib import Path

import bcrypt
import pytest

sys.path.insert(0, str(Path(__file__).parent))


def make_directory(path: Path, users):
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, '
                 'is_admin INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)')
    for username, password, is_admin in users:
        conn.execute('INSERT INTO users (id, username, password_hash, is_admin) VALUES (?, ?, ?, ?)',
                     (username, username,
                      bcrypt.hashpw(password.encode(), bcrypt.gensalt(4)).decode(), int(is_admin)))
    conn.commit()
    conn.close()


def make_editor_db(path: Path):
    """An editor database from before the suite owned labs: labs, codes, members, a lead."""
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE users (id TEXT, username TEXT, password_hash TEXT, lab_source TEXT,
                            is_admin INTEGER, created_at TEXT, role TEXT);
        CREATE TABLE labs (id TEXT PRIMARY KEY, name TEXT, registration_code TEXT,
                           code_updated_by TEXT, code_updated_at TEXT, created_at TEXT);
        INSERT INTO labs VALUES ('lab-g', 'Gardiner Lab', 'old-code-12', 'boss', '2026-10-01', '2026-09-01');
        INSERT INTO labs VALUES ('lab-s', 'Smith Lab', NULL, NULL, NULL, '2026-09-02');
        INSERT INTO users VALUES ('1', 'alice', 'x', 'Gardiner Lab', 0, NULL, 'lab_lead');
        INSERT INTO users VALUES ('2', 'bob', 'x', 'smith lab', 0, NULL, NULL);
        INSERT INTO users VALUES ('3', 'carol', 'x', NULL, 0, NULL, NULL);
    """)
    conn.commit()
    conn.close()


def load(monkeypatch, moclo, editor, suite, **env):
    monkeypatch.setenv('MOCLO_DB', str(moclo))
    monkeypatch.setenv('EDITOR_DB', str(editor))
    monkeypatch.setenv('SUITE_DB', str(suite))
    monkeypatch.setenv('SECRET_KEY', 'test')
    for key in ('DEFAULT_LAB_SOURCE', 'REQUIRE_REGISTRATION_CODE', 'ALLOW_REGISTRATION', 'SUITE_PUBLIC_URL'):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    module = importlib.reload(importlib.import_module('portal'))
    monkeypatch.setattr(module.time, 'sleep', lambda _: None)
    return module


@pytest.fixture()
def portal(tmp_path, monkeypatch):
    moclo = tmp_path / 'moclo.db'
    make_directory(moclo, [('alice', 'alice-password', False), ('boss', 'boss-password', True),
                           ('admin', 'admin123', True)])
    module = load(monkeypatch, moclo, tmp_path / 'missing.db', tmp_path / 'suite.db',
                  DEFAULT_LAB_SOURCE='Gardiner Lab')
    return module, module.app.test_client(), moclo


def sign_in(client, username, password, **extra):
    return client.post('/api/login', json={'username': username, 'password': password, **extra})


def gardiner(module):
    return module.labs.by_name('Gardiner Lab')


# ---------------------------------------------------------------------------
# Signing in
# ---------------------------------------------------------------------------

def check(client, path='/parts'):
    """The proxy's question about one request."""
    return client.get('/api/check', headers={'X-Original-URI': path})


@pytest.mark.parametrize('path', ['/', '/tools.json', '/parts', '/admin?embed=1', '/editor/',
                                  '/editor/api/sequences', '/backup/', '/api/admin/parts',
                                  '/genome/', '/genome/api/genomes',
                                  '/health/../parts', '/healthy', ''])
def test_nothing_is_visible_before_signing_in(portal, path):
    _, client, _ = portal
    assert check(client, path).status_code == 401


@pytest.mark.parametrize('path', ['/health', '/editor/health', '/genome/health', '/backup/health', '/terminal/health', '/health?x=1'])
def test_health_checks_stay_public(portal, path):
    _, client, _ = portal
    r = check(client, path)
    assert r.status_code == 200
    assert 'X-Suite-User' not in r.headers


def test_a_refused_page_visit_goes_to_sign_in_and_back(portal):
    _, client, _ = portal
    r = client.get('/api/signin', headers={'X-Original-URI': '/admin?embed=1&tab=parts',
                                            'Accept': 'text/html,application/xhtml+xml'})
    assert r.status_code == 302
    assert r.headers['Location'] == '/account/login?next=/admin%3Fembed%3D1%26tab%3Dparts'


def test_a_refused_api_call_gets_a_401(portal):
    _, client, _ = portal
    r = client.get('/api/signin', headers={'X-Original-URI': '/api/parts', 'Accept': '*/*'})
    assert r.status_code == 401
    assert r.get_json()['login_url'].startswith('/account/login?next=')
    r = client.post('/api/signin', headers={'X-Original-URI': '/parts', 'Accept': 'text/html'})
    assert r.status_code == 401


def test_sign_in_never_sends_people_off_the_site(portal):
    _, client, _ = portal
    r = client.get('/api/signin', headers={'X-Original-URI': '//evil.example/', 'Accept': 'text/html'})
    assert r.headers['Location'] == '/account/login?next=/'


def test_signed_in_check_names_the_user(portal):
    _, client, _ = portal
    assert sign_in(client, 'alice', 'alice-password').status_code == 200
    assert check(client).headers['X-Suite-User'] == 'alice'
    assert client.get('/api/session').get_json()['user']['username'] == 'alice'


def test_wrong_password_is_refused(portal):
    _, client, _ = portal
    assert sign_in(client, 'alice', 'nope').status_code == 401
    assert sign_in(client, 'nobody', 'alice-password').status_code == 401
    assert check(client).status_code == 401


def test_the_default_password_signs_in_only_to_change_it(portal):
    module, client, _ = portal
    r = sign_in(client, 'admin', 'admin123', next='/parts')
    assert r.status_code == 200
    assert r.get_json()['must_change'] is True and r.get_json()['next'] == '/account/#account'
    assert client.get('/api/session').get_json()['user']['must_change'] is True
    # Nothing opens yet: no tool, no landing page, no administration.
    assert check(client, '/parts').status_code == 401
    assert check(client, '/').status_code == 401
    assert client.get('/api/admin/overview').status_code == 403
    page = client.get('/api/signin', headers={'X-Original-URI': '/parts', 'Accept': 'text/html'})
    assert page.headers['Location'] == '/account/#account'
    # The default cannot be chosen again; a new password opens everything.
    assert client.post('/api/account/password', json={'current': 'admin123', 'new': 'admin123'}).status_code == 400
    assert client.post('/api/account/password', json={'current': 'admin123', 'new': 'a-real-password'}).status_code == 200
    assert check(client, '/parts').headers['X-Suite-User'] == 'admin'
    assert client.get('/api/session').get_json()['user']['must_change'] is False
    assert client.get('/api/admin/overview').status_code == 200
    # And the default no longer works at all.
    assert sign_in(module.app.test_client(), 'admin', 'admin123').status_code == 401


def test_signing_out_ends_it_everywhere(portal):
    _, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    assert client.post('/api/logout').status_code == 200
    assert check(client).status_code == 401


def test_get_logout_goes_back_to_the_sign_in_page(portal):
    _, client, _ = portal
    r = client.get('/logout')
    assert r.status_code == 302
    assert r.headers['Location'].endswith('/account/login')


def test_a_password_change_ends_old_sessions(portal):
    _, client, moclo = portal
    sign_in(client, 'alice', 'alice-password')
    conn = sqlite3.connect(moclo)
    conn.execute("UPDATE users SET password_hash = ? WHERE username = 'alice'",
                 (bcrypt.hashpw(b'a-new-password', bcrypt.gensalt(4)).decode(),))
    conn.commit()
    conn.close()
    assert check(client).status_code == 401


def test_a_deleted_account_is_signed_out(portal):
    _, client, moclo = portal
    sign_in(client, 'alice', 'alice-password')
    conn = sqlite3.connect(moclo)
    conn.execute("DELETE FROM users WHERE username = 'alice'")
    conn.commit()
    conn.close()
    assert check(client).status_code == 401


def test_a_forged_cookie_is_ignored(portal):
    _, client, _ = portal
    client.set_cookie('lab_suite_session', 'eyJ1c2VybmFtZSI6ImJvc3MifQ.forged.sig')
    assert check(client).status_code == 401


def test_editor_accounts_are_the_fallback(tmp_path, monkeypatch):
    editor = tmp_path / 'editor.db'
    make_directory(editor, [('carol', 'carol-password', False)])
    module = load(monkeypatch, tmp_path / 'missing.db', editor, tmp_path / 'suite.db')
    client = module.app.test_client()
    assert sign_in(client, 'carol', 'carol-password').status_code == 200
    assert check(client).headers['X-Suite-User'] == 'carol'


@pytest.mark.parametrize('target, expected', [
    ('/parts', '/parts'),
    ('/editor/library?x=1', '/editor/library?x=1'),
    ('https://evil.example/', '/'),
    ('//evil.example/', '/'),
    ('/\\evil.example', '/'),
    ('javascript:alert(1)', '/'),
    ('', '/'),
    # Signing in starts at the landing page, not the dashboard.
    ('/account/', '/'),
    ('/account/#users', '/'),
    ('/account', '/'),
    ('/account/login', '/'),
    ('/accounting/report', '/accounting/report'),
])
def test_only_local_pages_are_returned_to(portal, target, expected):
    _, client, _ = portal
    assert sign_in(client, 'alice', 'alice-password', next=target).get_json()['next'] == expected


def test_signed_in_visitors_skip_the_sign_in_page(portal):
    _, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    r = client.get('/login?next=/parts')
    assert r.status_code == 302
    assert r.headers['Location'].endswith('/parts')


def test_login_needs_json(portal):
    _, client, _ = portal
    r = client.post('/api/login', data={'username': 'alice', 'password': 'alice-password'})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Registering
# ---------------------------------------------------------------------------

def register(client, lab, code, username='dave', password='dave-password', **extra):
    return client.post('/api/register', json={'lab': lab, 'code': code, 'username': username,
                                              'password': password, **extra})


def test_the_default_lab_gets_a_generated_code(portal):
    module, _, _ = portal
    lab = gardiner(module)
    assert lab['registration_code']
    assert len(lab['registration_code'].split('-')) == 4


def test_registering_with_the_labs_code(portal):
    module, client, moclo = portal
    lab = gardiner(module)
    r = register(client, lab['id'], lab['registration_code'].upper() + '  ', next='/parts')
    assert r.status_code == 201, r.get_json()
    assert r.get_json()['next'] == '/parts'
    # In the directory, so every tool knows it, and signed in at once.
    row = sqlite3.connect(moclo).execute("SELECT is_admin FROM users WHERE username = 'dave'").fetchone()
    assert row == (0,)
    assert check(client).headers['X-Suite-User'] == 'dave'
    assert module.labs.membership('dave')['lab'] == 'Gardiner Lab'


def test_a_wrong_code_is_refused(portal):
    module, client, moclo = portal
    r = register(client, gardiner(module)['id'], 'not-the-code')
    assert r.status_code == 403
    assert sqlite3.connect(moclo).execute("SELECT 1 FROM users WHERE username = 'dave'").fetchone() is None


def test_a_closed_lab_takes_nobody(portal):
    module, client, _ = portal
    lab = gardiner(module)
    module.labs.close(lab['id'], 'boss')
    assert register(client, lab['id'], lab['registration_code']).status_code == 403


def test_one_labs_code_does_not_open_another(portal):
    module, client, _ = portal
    other = module.labs.create('Smith Lab', 'boss')
    assert register(client, other['id'], gardiner(module)['registration_code']).status_code == 403


def test_taken_usernames_and_weak_passwords_are_refused(portal):
    module, client, _ = portal
    lab = gardiner(module)
    assert register(client, lab['id'], lab['registration_code'], username='alice').status_code == 400
    assert register(client, lab['id'], lab['registration_code'], password='short').status_code == 400
    assert register(client, lab['id'], lab['registration_code'], username='no spaces').status_code == 400


def test_registration_can_be_closed(tmp_path, monkeypatch):
    make_directory(tmp_path / 'moclo.db', [('boss', 'boss-password', True)])
    module = load(monkeypatch, tmp_path / 'moclo.db', tmp_path / 'missing.db', tmp_path / 'suite.db',
                  DEFAULT_LAB_SOURCE='Gardiner Lab', ALLOW_REGISTRATION='false')
    lab = gardiner(module)
    client = module.app.test_client()
    assert register(client, lab['id'], lab['registration_code']).status_code == 403


def test_the_first_account_needs_no_code_and_runs_the_place(tmp_path, monkeypatch):
    make_directory(tmp_path / 'moclo.db', [])
    module = load(monkeypatch, tmp_path / 'moclo.db', tmp_path / 'missing.db', tmp_path / 'suite.db')
    client = module.app.test_client()
    assert client.get('/api/labs').get_json()['code_required'] is False
    r = register(client, 'Brand New Lab', '', username='founder')
    assert r.status_code == 201, r.get_json()
    assert module.directory.find('founder')['is_admin'] is True
    # And from now on, codes are needed.
    assert client.get('/api/labs').get_json()['code_required'] is True


def test_the_registration_form_never_sees_codes(portal):
    _, client, _ = portal
    body = client.get('/api/labs').get_data(as_text=True)
    assert 'Gardiner Lab' in body
    assert 'registration_code' not in body and '"code"' not in body


# ---------------------------------------------------------------------------
# Labs, codes and roles
# ---------------------------------------------------------------------------

def test_only_administrators_and_lab_leads_see_the_labs(portal):
    module, client, _ = portal
    assert client.get('/api/admin/overview').status_code == 401
    sign_in(client, 'alice', 'alice-password')
    assert client.get('/api/admin/overview').status_code == 403


def test_an_administrator_manages_labs_and_codes(portal):
    module, client, _ = portal
    sign_in(client, 'boss', 'boss-password')
    lab = client.post('/api/admin/labs', json={'name': '  Smith   Lab '}).get_json()['lab']
    assert lab['name'] == 'Smith Lab'
    assert lab['code']                                    # generated straight away
    old = lab['code']
    lab = client.post(f'/api/admin/labs/{lab["id"]}/code').get_json()['lab']
    assert lab['code'] and lab['code'] != old and lab['code_updated_by'] == 'boss'
    lab = client.delete(f'/api/admin/labs/{lab["id"]}/code').get_json()['lab']
    assert lab['code'] is None
    assert client.patch(f'/api/admin/labs/{lab["id"]}', json={'name': 'Jones Lab'}).status_code == 200
    assert client.post('/api/admin/labs', json={'name': 'jones lab'}).status_code == 400
    assert client.delete(f'/api/admin/labs/{lab["id"]}').status_code == 200


def test_an_administrator_puts_labs_in_chair_groups(portal):
    module, client, _ = portal
    lab = gardiner(module)
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_role('alice', 'lab_admin', lab['id'])
    # Only an administrator: a lab admin sees their lab's chair group, and changes nothing.
    sign_in(client, 'alice', 'alice-password')
    assert client.post('/api/admin/chair-groups', json={'name': 'Plant Biology'}).status_code == 403
    assert client.put(f'/api/admin/labs/{lab["id"]}/chair-group', json={'chair_group_id': 'x'}).status_code == 403
    client.post('/api/logout')
    sign_in(client, 'boss', 'boss-password')
    assert client.post('/api/admin/chair-groups', json={'name': ' '}).status_code == 400
    group = client.post('/api/admin/chair-groups', json={'name': ' Plant   Biology '}).get_json()['chair_group']
    assert group['name'] == 'Plant Biology' and group['labs'] == []
    assert client.post('/api/admin/chair-groups', json={'name': 'plant biology'}).status_code == 400
    smith = client.post('/api/admin/labs', json={'name': 'Smith Lab'}).get_json()['lab']
    jones = client.post('/api/admin/labs', json={'name': 'Jones Lab'}).get_json()['lab']
    for one in (lab, smith):
        assert client.put(f'/api/admin/labs/{one["id"]}/chair-group',
                          json={'chair_group_id': group['id']}).get_json()['lab']['chair_group'] == 'Plant Biology'
    assert client.put(f'/api/admin/labs/{jones["id"]}/chair-group', json={'chair_group_id': 'nope'}).status_code == 404
    seen = client.get('/api/admin/overview').get_json()
    assert [g['labs'] for g in seen['chair_groups']] == [['Gardiner Lab', 'Smith Lab']]
    assert {x['name']: x['chair_group'] for x in seen['labs']} == {'Gardiner Lab': 'Plant Biology', 'Jones Lab': None,
                                                                    'Smith Lab': 'Plant Biology'}
    assert client.patch(f'/api/admin/chair-groups/{group["id"]}', json={'name': 'Plant Ecophysiology'}).status_code == 200
    # Out of it again: none.
    client.put(f'/api/admin/labs/{smith["id"]}/chair-group', json={'chair_group_id': ''})
    client.post('/api/logout')
    sign_in(client, 'alice', 'alice-password')
    mine = client.get('/api/admin/overview').get_json()
    assert mine['labs'][0]['chair_group'] == 'Plant Ecophysiology'
    assert [g['labs'] for g in mine['chair_groups']] == [['Gardiner Lab']]
    client.post('/api/logout')
    sign_in(client, 'boss', 'boss-password')
    # Removed: its labs stay, in none.
    assert client.delete(f'/api/admin/chair-groups/{group["id"]}').status_code == 200
    assert gardiner(module)['chair_group_id'] is None
    assert client.delete(f'/api/admin/chair-groups/{group["id"]}').status_code == 404


def test_a_suite_database_from_before_gets_chair_groups(tmp_path, monkeypatch):
    make_directory(tmp_path / 'moclo.db', [('boss', 'boss-password', True)])
    conn = sqlite3.connect(tmp_path / 'suite.db')
    conn.executescript("""
        CREATE TABLE labs (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, registration_code TEXT,
                           code_updated_by TEXT, code_updated_at TIMESTAMP, created_at TIMESTAMP);
        INSERT INTO labs (id, name) VALUES ('lab-g', 'Gardiner Lab');
    """)
    conn.commit()
    conn.close()
    module = load(monkeypatch, tmp_path / 'moclo.db', tmp_path / 'missing.db', tmp_path / 'suite.db')
    assert module.labs.get('lab-g')['chair_group_id'] is None and module.labs.chair_groups() == []


def test_a_lab_with_members_cannot_be_removed(portal):
    module, client, _ = portal
    lab = gardiner(module)
    module.labs.set_lab('alice', lab['id'])
    sign_in(client, 'boss', 'boss-password')
    assert client.delete(f'/api/admin/labs/{lab["id"]}').status_code == 400


def test_roles_and_labs_are_set_here(portal):
    module, client, moclo = portal
    lab = gardiner(module)
    sign_in(client, 'boss', 'boss-password')
    # A lab lead needs a lab first.
    assert client.put('/api/admin/users/alice/role', json={'role': 'lab_lead'}).status_code == 400
    assert client.put('/api/admin/users/alice/lab', json={'lab_id': lab['id']}).status_code == 200
    assert client.put('/api/admin/users/alice/role', json={'role': 'lab_lead'}).status_code == 200
    assert module.labs.membership('alice')['role'] == 'lab_lead'
    # Administrator status goes to the directory, where every tool reads it.
    assert client.put('/api/admin/users/alice/role', json={'role': 'admin'}).status_code == 200
    assert module.directory.find('alice')['is_admin'] is True
    assert module.labs.membership('alice')['role'] == 'member'
    assert client.put('/api/admin/users/boss/role', json={'role': 'member'}).status_code == 400


def test_a_lab_lead_sees_their_own_lab_read_only(portal):
    module, client, _ = portal
    lab = gardiner(module)
    other = module.labs.create('Smith Lab', 'boss')
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_lab_lead('alice', True)
    sign_in(client, 'alice', 'alice-password')
    body = client.get('/api/admin/overview').get_json()
    assert body['can_manage'] is False
    assert [l['name'] for l in body['labs']] == ['Gardiner Lab']
    assert body['labs'][0]['code'] == lab['registration_code']
    assert [u['username'] for u in body['users']] == ['alice']
    assert client.post(f'/api/admin/labs/{lab["id"]}/code').status_code == 403
    assert client.post('/api/admin/labs', json={'name': 'Mine'}).status_code == 403
    assert client.put('/api/admin/users/boss/lab', json={'lab_id': other['id']}).status_code == 403


def test_the_editors_labs_are_brought_over_once(tmp_path, monkeypatch):
    make_directory(tmp_path / 'moclo.db', [('boss', 'boss-password', True)])
    make_editor_db(tmp_path / 'editor.db')
    module = load(monkeypatch, tmp_path / 'moclo.db', tmp_path / 'editor.db', tmp_path / 'suite.db',
                  DEFAULT_LAB_SOURCE='Gardiner Lab')
    labs = {lab['name']: lab for lab in module.labs.all_labs()}
    assert set(labs) == {'Gardiner Lab', 'Smith Lab'}
    # The code people were already given keeps working; a closed lab stays closed.
    assert labs['Gardiner Lab']['registration_code'] == 'old-code-12'
    assert labs['Smith Lab']['registration_code'] is None
    assert module.labs.membership('alice') == {'username': 'alice', 'lab_id': 'lab-g',
                                               'role': 'lab_lead', 'lab': 'Gardiner Lab'}
    assert module.labs.membership('bob')['lab'] == 'Smith Lab'
    assert module.labs.membership('carol')['lab'] is None

    # A second start changes nothing, even after an administrator removed a lab.
    module.labs.set_lab('bob', 'lab-g')
    module.labs.delete('lab-s')
    module = load(monkeypatch, tmp_path / 'moclo.db', tmp_path / 'editor.db', tmp_path / 'suite.db',
                  DEFAULT_LAB_SOURCE='Gardiner Lab')
    assert [lab['name'] for lab in module.labs.all_labs()] == ['Gardiner Lab']


# ---------------------------------------------------------------------------
# The dashboard: your account, and every account
# ---------------------------------------------------------------------------

def test_the_dashboard_needs_signing_in(portal):
    _, client, _ = portal
    r = client.get('/')
    assert r.status_code == 302 and '/account/login' in r.headers['Location']
    sign_in(client, 'alice', 'alice-password')
    assert client.get('/').status_code == 200
    assert client.get('/admin').headers['Location'].endswith('/account/#labs')


def test_changing_your_own_password_keeps_you_signed_in(portal):
    module, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    other = module.app.test_client()
    sign_in(other, 'alice', 'alice-password')
    assert client.post('/api/account/password',
                       json={'current': 'wrong', 'new': 'brand-new-pw'}).status_code == 403
    assert client.post('/api/account/password',
                       json={'current': 'alice-password', 'new': 'short'}).status_code == 400
    assert client.post('/api/account/password',
                       json={'current': 'alice-password', 'new': 'brand-new-pw'}).status_code == 200
    assert check(client).headers['X-Suite-User'] == 'alice'
    assert check(other).status_code == 401      # the other session ended
    assert sign_in(module.app.test_client(), 'alice', 'brand-new-pw').status_code == 200


def test_a_teaching_account_keeps_its_password(portal):
    module, client, _ = portal
    module.labs.set_teaching_accounts(['alice'])
    sign_in(client, 'alice', 'alice-password')
    me = client.get('/api/session').get_json()
    assert me['user']['teaching'] is True and me['demo'] is None          # not offered on the sign-in page
    refused = client.post('/api/account/password', json={'current': 'alice-password', 'new': 'brand-new-pw'})
    assert refused.status_code == 403 and 'shared teaching account' in refused.get_json()['error']
    assert sign_in(module.app.test_client(), 'alice', 'alice-password').status_code == 200
    # Others change theirs as ever.
    boss = module.app.test_client()
    sign_in(boss, 'boss', 'boss-password')
    assert boss.get('/api/session').get_json()['user']['teaching'] is False


def test_the_sign_in_page_offers_the_demo_only_when_asked(portal):
    module, client, _ = portal
    assert client.get('/api/session').get_json()['demo'] is None
    module.labs.set_teaching_accounts(['demo', 'demo-partner'], 'trellis-demo')
    assert client.get('/api/session').get_json()['demo'] == {'username': 'demo', 'password': 'trellis-demo'}
    module.labs.set_teaching_accounts(['demo', 'demo-partner'])          # loaded again without DEMO_SHOW_ON_LOGIN
    assert client.get('/api/session').get_json()['demo'] is None


def test_an_administrator_adds_and_removes_accounts(portal):
    module, client, moclo = portal
    lab = gardiner(module)
    sign_in(client, 'boss', 'boss-password')
    r = client.post('/api/admin/users', json={'username': 'erin', 'password': 'erin-password',
                                              'lab_id': lab['id'], 'role': 'lab_lead'})
    assert r.status_code == 201, r.get_json()
    assert module.labs.membership('erin')['role'] == 'lab_lead'
    assert module.directory.find('erin')['is_admin'] is False
    assert sign_in(module.app.test_client(), 'erin', 'erin-password').status_code == 200

    r = client.post('/api/admin/users', json={'username': 'frank', 'password': 'frank-password',
                                              'role': 'admin'})
    assert r.status_code == 201
    assert module.directory.find('frank')['is_admin'] is True
    assert client.post('/api/admin/users', json={'username': 'erin', 'password': 'x' * 8}).status_code == 400
    assert client.post('/api/admin/users', json={'username': 'gina', 'password': 'gina-password',
                                                 'role': 'lab_lead'}).status_code == 400

    assert client.delete('/api/admin/users/erin').status_code == 200
    assert module.directory.find('erin') is None
    assert module.labs.memberships().get('erin') is None
    assert client.delete('/api/admin/users/boss').status_code == 400        # yourself
    assert client.delete('/api/admin/users/nobody').status_code == 404


def test_an_account_that_owns_records_is_kept(portal):
    module, client, moclo = portal
    conn = sqlite3.connect(moclo)
    conn.execute('CREATE TABLE cassettes (id TEXT, owner_id TEXT REFERENCES users(id))')
    conn.execute("INSERT INTO cassettes VALUES ('c1', 'alice')")
    conn.commit()
    conn.close()
    sign_in(client, 'boss', 'boss-password')
    r = client.delete('/api/admin/users/alice')
    assert r.status_code == 400
    assert 'owns' in r.get_json()['error']
    assert module.directory.find('alice') is not None


def test_an_administrator_sets_a_forgotten_password(portal):
    module, client, _ = portal
    alice = module.app.test_client()
    sign_in(alice, 'alice', 'alice-password')
    sign_in(client, 'boss', 'boss-password')
    assert client.put('/api/admin/users/alice/password', json={'password': 'short'}).status_code == 400
    assert client.put('/api/admin/users/alice/password', json={'password': 'reset-pw-123'}).status_code == 200
    assert check(alice).status_code == 401
    assert sign_in(module.app.test_client(), 'alice', 'reset-pw-123').status_code == 200
    assert client.put('/api/admin/users/boss/password', json={'password': 'whatever-1'}).status_code == 400


def test_only_administrators_manage_accounts(portal):
    module, client, _ = portal
    lab = gardiner(module)
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_lab_lead('alice', True)
    sign_in(client, 'alice', 'alice-password')
    assert client.post('/api/admin/users', json={'username': 'x1x', 'password': 'x' * 8}).status_code == 403
    assert client.delete('/api/admin/users/boss').status_code == 403
    assert client.put('/api/admin/users/boss/password', json={'password': 'x' * 8}).status_code == 403


def test_each_sign_in_has_its_own_id_for_the_tools(portal):
    """What a tool keeps until signing out (the editor's tabs) is keyed by this."""
    _, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    first = check(client).headers['X-Suite-Session']
    assert first and check(client).headers['X-Suite-Session'] == first      # the same while signed in
    client.post('/api/logout')
    assert 'X-Suite-Session' not in check(client, '/health').headers
    sign_in(client, 'alice', 'alice-password')
    assert check(client).headers['X-Suite-Session'] != first               # a new one after signing in again


def test_a_lab_admin_adds_people_to_their_lab_and_takes_them_out(portal):
    module, client, moclo = portal
    lab = gardiner(module)
    other = module.labs.create('Smith Lab', 'boss')
    for name in ('dave', 'erin', 'fred', 'gina', 'hana'):
        module.directory.create(name, f'{name}-password-1', is_admin=False)
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_role('alice', 'lab_admin', lab['id'])
    module.labs.set_lab('dave', lab['id'])
    module.labs.set_lab('erin', lab['id'])
    module.labs.set_role('erin', 'lab_lead', lab['id'])
    module.labs.set_lab('fred', other['id'])
    module.labs.set_lab('hana', lab['id'])
    module.labs.set_role('hana', 'lab_admin', lab['id'])
    # Every other tool reads only whether someone leads a lab: a lab admin does.
    conn = sqlite3.connect(module.labs.db_path())
    assert conn.execute("SELECT role FROM members WHERE username = 'alice'").fetchone()[0] == 'lab_lead'

    sign_in(client, 'alice', 'alice-password')
    assert client.get('/api/session').get_json()['user']['role'] == 'lab_admin'
    body = client.get('/api/admin/overview').get_json()
    assert body['can_manage'] is False and body['can_manage_members'] is True and body['manages'] == [lab['id']]
    assert [l['name'] for l in body['labs']] == ['Gardiner Lab']
    assert {u['username']: u['labs'][0]['role'] for u in body['users']} == \
        {'alice': 'lab_admin', 'dave': 'member', 'erin': 'lab_lead', 'hana': 'lab_admin'}
    assert 'fred' in body['addable'] and 'boss' not in body['addable']

    members = f"/api/lab/{lab['id']}/members"
    # A new account, straight into the lab.
    made = client.post(members, json={'username': 'ivan', 'password': 'ivan-password-1'})
    assert made.status_code == 201 and made.get_json()['created'] is True
    assert module.labs.labs_of('ivan') == [{'lab_id': lab['id'], 'lab': 'Gardiner Lab', 'role': 'member'}]
    assert not module.directory.find('ivan')['is_admin']
    # Someone with no lab, and someone from another lab, who stays in it too; always as a member.
    assert client.post(members, json={'username': 'gina', 'role': 'lab_admin'}).status_code == 201
    assert module.labs.labs_of('gina')[0]['role'] == 'member'
    assert client.post(members, json={'username': 'fred'}).status_code == 201
    assert [m['lab'] for m in module.labs.labs_of('fred')] == ['Smith Lab', 'Gardiner Lab']
    assert client.post(members, json={'username': 'fred'}).status_code == 400          # in it already
    assert client.post(members, json={'username': 'boss'}).status_code == 400
    assert client.post(members, json={'username': 'nobody'}).status_code == 404
    assert client.post(members, json={'username': 'jo', 'password': 'admin123'}).status_code == 400
    # Taking out: of this lab only; members and lab leads, not lab admins, administrators, or oneself.
    assert client.delete(f'{members}/fred').status_code == 200
    assert [m['lab'] for m in module.labs.labs_of('fred')] == ['Smith Lab']
    assert client.delete(f'{members}/dave').status_code == 200
    assert module.labs.labs_of('dave') == [] and module.directory.find('dave') is not None
    assert client.delete(f'{members}/erin').status_code == 200
    assert client.delete(f'{members}/hana').status_code == 403
    assert client.delete(f'{members}/alice').status_code == 400
    assert client.delete(f'{members}/dave').status_code == 400       # not in this lab
    # Only labs they are lab admin of; nothing an administrator alone does.
    assert client.post(f"/api/lab/{other['id']}/members", json={'username': 'gina'}).status_code == 403
    assert client.delete(f"/api/lab/{other['id']}/members/fred").status_code == 403
    # Roles in their own lab are theirs to set now (test_a_lab_admin_runs_their_own_lab).
    assert client.put(f"{members}/gina", json={'role': 'lab_lead'}).status_code == 200
    assert client.put('/api/admin/users/gina/role', json={'role': 'lab_lead'}).status_code == 403
    assert client.delete('/api/admin/users/gina').status_code == 403
    # Their own lab's code is theirs too; another lab's is not.
    assert client.post(f"/api/admin/labs/{lab['id']}/code").status_code == 200
    assert client.post(f"/api/admin/labs/{other['id']}/code").status_code == 403


def test_a_lab_lead_does_not_add_or_remove_people(portal):
    module, client, _ = portal
    lab = gardiner(module)
    module.directory.create('dave', 'dave-password-1', is_admin=False)
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_role('alice', 'lab_lead', lab['id'])
    module.labs.set_lab('dave', lab['id'])
    sign_in(client, 'alice', 'alice-password')
    body = client.get('/api/admin/overview').get_json()
    assert body['can_manage_members'] is False and body['addable'] == []
    assert client.post(f"/api/lab/{lab['id']}/members", json={'username': 'x1', 'password': 'pass-word-1'}).status_code == 403
    assert client.delete(f"/api/lab/{lab['id']}/members/dave").status_code == 403


def test_people_belong_to_several_labs_with_a_role_in_each(portal):
    module, client, _ = portal
    lab = gardiner(module)
    other = module.labs.create('Smith Lab', 'boss')
    third = module.labs.create('Jones Lab', 'boss')
    module.labs.set_lab('alice', lab['id'])                     # registered here
    sign_in(client, 'boss', 'boss-password')
    # An administrator adds her to two more labs, leading one; and sets her role per lab.
    assert client.post(f"/api/lab/{other['id']}/members", json={'username': 'alice', 'role': 'lab_lead'}).status_code == 201
    assert client.post(f"/api/lab/{third['id']}/members", json={'username': 'alice'}).status_code == 201
    assert client.put(f"/api/lab/{third['id']}/members/alice", json={'role': 'lab_admin'}).status_code == 200
    assert {m['lab']: m['role'] for m in module.labs.labs_of('alice')} == \
        {'Gardiner Lab': 'member', 'Smith Lab': 'lab_lead', 'Jones Lab': 'lab_admin'}
    users = {u['username']: u for u in client.get('/api/admin/overview').get_json()['users']}
    assert [m['lab'] for m in users['alice']['labs']] == ['Gardiner Lab', 'Smith Lab', 'Jones Lab']
    assert users['alice']['role'] == 'lab_admin' and users['alice']['lab'] == 'Gardiner Lab'
    assert {lab_['name']: lab_['members'] for lab_ in client.get('/api/admin/overview').get_json()['labs']} == \
        {'Gardiner Lab': 1, 'Jones Lab': 1, 'Smith Lab': 1}
    # Tools that read one lab see her first, with her role there.
    conn = sqlite3.connect(module.labs.db_path())
    assert conn.execute("SELECT lab_id, role FROM members WHERE username = 'alice'").fetchone() == (lab['id'], 'member')
    # As lab admin of Jones Lab only, she manages that lab and no other; she sees the labs she leads.
    client.post('/api/logout')
    sign_in(client, 'alice', 'alice-password')
    body = client.get('/api/admin/overview').get_json()
    assert body['manages'] == [third['id']] and {l['name'] for l in body['labs']} == {'Smith Lab', 'Jones Lab'}
    assert client.post(f"/api/lab/{other['id']}/members", json={'username': 'boss'}).status_code == 403
    assert [m['lab'] for m in client.get('/api/session').get_json()['user']['labs']] == \
        ['Gardiner Lab', 'Smith Lab', 'Jones Lab']
    # Out of her first lab, the next one is her first; a lab with members cannot be deleted.
    client.post('/api/logout')
    sign_in(client, 'boss', 'boss-password')
    assert client.delete(f"/api/admin/labs/{other['id']}").status_code == 400
    assert client.delete(f"/api/lab/{lab['id']}/members/alice").status_code == 200
    assert conn.execute("SELECT lab_id, role FROM members WHERE username = 'alice'").fetchone() == (other['id'], 'lab_lead')


def test_one_lab_each_from_before_becomes_their_first(tmp_path, monkeypatch):
    """A suite database from before several labs: its members table is carried over, once."""
    moclo = tmp_path / 'moclo.db'
    make_directory(moclo, [('alice', 'alice-password', False), ('boss', 'boss-password', True)])
    suite = tmp_path / 'suite.db'
    conn = sqlite3.connect(suite)
    conn.executescript("""
        CREATE TABLE labs (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, registration_code TEXT,
                           code_updated_by TEXT, code_updated_at TIMESTAMP, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE members (username TEXT PRIMARY KEY, lab_id TEXT REFERENCES labs(id),
                              role TEXT NOT NULL DEFAULT 'member', joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO settings VALUES ('imported_from_editor', '0'), ('default_lab', 'Gardiner Lab');
        INSERT INTO labs (id, name) VALUES ('lab-g', 'Gardiner Lab');
        INSERT INTO members (username, lab_id, role) VALUES ('alice', 'lab-g', 'lab_lead');
    """)
    conn.commit()
    conn.close()
    module = load(monkeypatch, moclo, tmp_path / 'missing.db', suite)
    assert module.labs.labs_of('alice') == [{'lab_id': 'lab-g', 'lab': 'Gardiner Lab', 'role': 'lab_lead'}]
    # Taken out of it later, she stays out: the carrying over happens once.
    module.labs.remove('alice', 'lab-g')
    module = load(monkeypatch, moclo, tmp_path / 'missing.db', suite)
    assert module.labs.labs_of('alice') == []


def test_an_administrator_makes_someone_lab_admin(portal):
    module, client, _ = portal
    lab = gardiner(module)
    sign_in(client, 'boss', 'boss-password')
    assert 'lab_admin' in client.get('/api/admin/overview').get_json()['roles']
    assert client.put('/api/admin/users/alice/role', json={'role': 'lab_admin'}).status_code == 400   # no lab yet
    client.put('/api/admin/users/alice/lab', json={'lab_id': lab['id']})
    assert client.put('/api/admin/users/alice/role', json={'role': 'lab_admin'}).status_code == 200
    assert module.labs.membership('alice')['role'] == 'lab_admin'
    assert client.put('/api/admin/users/alice/role', json={'role': 'lab_lead'}).status_code == 200
    assert module.labs.membership('alice')['role'] == 'lab_lead'
    made = client.post('/api/admin/users', json={'username': 'kim', 'password': 'kim-password-1',
                                                 'lab_id': lab['id'], 'role': 'lab_admin'})
    assert made.status_code == 201 and module.labs.membership('kim')['role'] == 'lab_admin'
    # An administrator manages any lab's members too.
    assert client.delete(f"/api/lab/{lab['id']}/members/kim").status_code == 200


# ---------------------------------------------------------------------------
# The name shown for someone
# ---------------------------------------------------------------------------

def test_people_set_their_own_name_and_keep_their_username(portal):
    module, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    assert client.get('/api/session').get_json()['user']['display_name'] is None
    r = client.put('/api/account/name', json={'name': '  Alice   van  Dijk '})
    assert r.status_code == 200 and r.get_json()['display_name'] == 'Alice van Dijk'
    user = client.get('/api/session').get_json()['user']
    assert (user['username'], user['display_name']) == ('alice', 'Alice van Dijk')
    # Still signs in with the username.
    client.post('/api/logout')
    assert sign_in(client, 'alice', 'alice-password').status_code == 200
    assert client.put('/api/account/name', json={'name': 'x' * 81}).status_code == 400
    assert client.put('/api/account/name', json={'name': '<b>Alice</b>'}).status_code == 400
    # Empty shows the username alone again.
    assert client.put('/api/account/name', json={'name': ''}).get_json()['display_name'] is None
    assert client.get('/api/session').get_json()['user']['display_name'] is None
    assert client.put('/api/account/name', json={}).status_code == 200


def test_administrators_and_lab_admins_rename_people(portal):
    module, client, _ = portal
    lab = gardiner(module)
    other = module.labs.create('Smith Lab', 'boss')
    for name in ('dave', 'fred'):
        module.directory.create(name, f'{name}-password-1', is_admin=False)
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_role('alice', 'lab_admin', lab['id'])
    module.labs.set_lab('dave', lab['id'])
    module.labs.set_lab('fred', other['id'])

    # A member renames only themselves.
    sign_in(client, 'dave', 'dave-password-1')
    assert client.put('/api/people/fred/name', json={'name': 'Fred'}).status_code == 403
    client.post('/api/logout')

    # A lab admin: their lab's people, not another lab's, nor an administrator.
    sign_in(client, 'alice', 'alice-password')
    assert client.put('/api/people/dave/name', json={'name': 'Dave Jansen'}).status_code == 200
    assert client.put('/api/people/fred/name', json={'name': 'Fred'}).status_code == 403
    assert client.put('/api/people/boss/name', json={'name': 'Boss'}).status_code == 403
    rows = {u['username']: u for u in client.get('/api/admin/overview').get_json()['users']}
    assert rows['dave']['display_name'] == 'Dave Jansen' and rows['dave']['can_rename'] is True
    assert rows['alice']['can_rename'] is True
    client.post('/api/logout')

    # An administrator: anyone.
    sign_in(client, 'boss', 'boss-password')
    assert client.put('/api/people/fred/name', json={'name': 'Fred Smit'}).status_code == 200
    assert client.put('/api/people/nobody/name', json={'name': 'X'}).status_code == 404
    rows = {u['username']: u for u in client.get('/api/admin/overview').get_json()['users']}
    assert rows['fred']['display_name'] == 'Fred Smit' and all(u['can_rename'] for u in rows.values())
    # A removed account takes its name with it.
    assert client.delete('/api/admin/users/fred').status_code == 200
    assert 'fred' not in module.labs.display_names()


# ---------------------------------------------------------------------------
# Hosting: guesses, HSTS and the Hosting tab
# ---------------------------------------------------------------------------

def try_password(client, username, password, address):
    return client.post('/api/login', json={'username': username, 'password': password}, headers={'X-Real-IP': address})


def test_too_many_wrong_passwords_stop_that_address_only(portal):
    module, client, _ = portal
    for _ in range(module.GUESSES):
        assert try_password(client, 'Alice', 'nope', '203.0.113.9').status_code == 401
    # Even the right password, from there, waits.
    res = try_password(client, 'alice', 'alice-password', '203.0.113.9')
    assert res.status_code == 429 and int(res.headers['Retry-After']) > 0
    assert 'Try again in 15 minutes' in res.get_json()['error']
    # Alice herself, elsewhere, signs in; and so does anyone else from there.
    assert try_password(client, 'alice', 'alice-password', '198.51.100.1').status_code == 200
    assert try_password(client, 'boss', 'boss-password', '203.0.113.9').status_code == 200


def test_wrong_passwords_are_forgotten_on_success_and_after_the_window(portal, monkeypatch):
    module, client, _ = portal
    for _ in range(module.GUESSES - 1):
        try_password(client, 'alice', 'nope', '203.0.113.9')
    assert try_password(client, 'alice', 'alice-password', '203.0.113.9').status_code == 200
    for _ in range(module.GUESSES - 1):     # counted from nothing again
        assert try_password(client, 'alice', 'nope', '203.0.113.9').status_code == 401
    try_password(client, 'alice', 'nope', '203.0.113.9')
    assert try_password(client, 'alice', 'alice-password', '203.0.113.9').status_code == 429
    later = module.time.time() + module.GUESS_WINDOW + 1
    monkeypatch.setattr(module.time, 'time', lambda: later)
    assert try_password(client, 'alice', 'alice-password', '203.0.113.9').status_code == 200


@pytest.fixture()
def no_proxy(portal, monkeypatch):
    """The certificate check reaches no proxy in tests."""
    monkeypatch.setattr(portal[0], 'served_certificate', lambda host: {'checked_for': host})
    return portal


def test_only_administrators_see_and_change_hosting(no_proxy):
    module, client, _ = no_proxy
    sign_in(client, 'alice', 'alice-password')
    assert client.get('/api/admin/hosting').status_code == 403
    assert client.put('/api/admin/hosting', json={'allow_registration': False}).status_code == 403


def test_hosting_settings_start_from_env_and_are_changed_on_the_dashboard(tmp_path, monkeypatch):
    moclo = tmp_path / 'moclo.db'
    make_directory(moclo, [('boss', 'boss-password', True), ('admin', 'admin123', True)])
    module = load(monkeypatch, moclo, tmp_path / 'missing.db', tmp_path / 'suite.db', DEFAULT_LAB_SOURCE='Gardiner Lab',
                  SUITE_PUBLIC_URL='https://lab.example.org/', ALLOW_REGISTRATION='false')
    monkeypatch.setattr(module, 'served_certificate', lambda host: {'checked_for': host})
    client = module.app.test_client()
    sign_in(client, 'boss', 'boss-password')
    data = client.get('/api/admin/hosting').get_json()
    assert data['settings']['public_url'] == {'value': 'https://lab.example.org', 'from': 'env', 'env': 'SUITE_PUBLIC_URL'}
    assert data['settings']['allow_registration']['value'] is False
    assert data['settings']['require_registration_code'] == {'value': True, 'from': 'default', 'env': 'REQUIRE_REGISTRATION_CODE'}
    assert data['status']['certificate'] == {'checked_for': 'lab.example.org'}
    assert data['status']['admins_on_default_password'] == ['admin']
    assert data['status']['hsts'] is True
    # Changed here, it counts instead of .env's; null goes back to .env's.
    settings = client.put('/api/admin/hosting', json={'public_url': 'Suite.Example.org/lab', 'allow_registration': True,
                                                      'require_registration_code': False}).get_json()['settings']
    assert settings['public_url']['value'] == 'https://suite.example.org/lab' and settings['public_url']['from'] == 'dashboard'
    assert module.labs.registration_open() and not module.labs.code_required()
    client.put('/api/admin/hosting', json={'allow_registration': None, 'public_url': ''})
    assert not module.labs.registration_open() and module.labs.public_url() == ''


def test_hosting_settings_are_checked(no_proxy):
    module, client, _ = no_proxy
    sign_in(client, 'boss', 'boss-password')
    for bad in ({'public_url': 'ftp://x'}, {'public_url': 'https://'}, {'public_url': 'https://a b'},
                {'public_url': 'https://lab.example.org/?x=1'}, {'allow_registration': 'yes'}, {'colour': 'red'}):
        assert client.put('/api/admin/hosting', json=bad).status_code == 400, bad


def test_registration_closed_on_the_dashboard_closes_it(no_proxy):
    module, client, _ = no_proxy
    sign_in(client, 'boss', 'boss-password')
    client.put('/api/admin/hosting', json={'allow_registration': False})
    client.post('/api/logout')
    assert client.get('/api/labs').get_json()['registration_open'] is False
    res = client.post('/api/register', json={'username': 'zed', 'password': 'zed-password-1', 'lab': 'Gardiner Lab',
                                             'code': gardiner(module)['registration_code']})
    assert res.status_code == 403


def test_hsts_only_on_the_public_https_address(no_proxy):
    module, client, _ = no_proxy
    assert 'Strict-Transport-Security' not in client.get('/login').headers
    module.labs.set_hosting('public_url', 'https://lab.example.org')
    assert client.get('/login', headers={'Host': 'lab.example.org'}).headers['Strict-Transport-Security'] == 'max-age=31536000'
    assert 'Strict-Transport-Security' not in client.get('/login', headers={'Host': 'localhost'}).headers
    assert 'Strict-Transport-Security' not in client.get('/api/check', headers={'Host': 'lab.example.org'}).headers
    module.labs.set_hosting('public_url', 'http://lab.example.org')
    assert 'Strict-Transport-Security' not in client.get('/login', headers={'Host': 'lab.example.org'}).headers


def test_a_certificate_is_matched_to_the_host(portal):
    module = portal[0]
    assert module._covers(['lab.example.org'], 'LAB.example.org')
    assert module._covers(['*.example.org'], 'lab.example.org')
    assert not module._covers(['*.example.org'], 'a.lab.example.org')
    assert not module._covers(['localhost'], 'lab.example.org')



# ---------------------------------------------------------------------------
# People who have left
# ---------------------------------------------------------------------------

def leavers(module):
    """alice runs Gardiner Lab (lab admin); dave and erin are in it; fred is in it and Smith Lab too."""
    lab = gardiner(module)
    other = module.labs.create('Smith Lab', 'boss')
    for name in ('dave', 'erin', 'fred'):
        module.directory.create(name, f'{name}-password-1', is_admin=False)
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_role('alice', 'lab_admin', lab['id'])
    for name in ('dave', 'erin', 'fred'):
        module.labs.set_lab(name, lab['id'])
    module.labs.add('fred', other['id'])
    return lab, other


def test_someone_archived_no_longer_signs_in_and_their_labs_keep_them(portal):
    module, client, _ = portal
    lab, _ = leavers(module)
    dave = module.app.test_client()
    sign_in(dave, 'dave', 'dave-password-1')
    assert dave.get('/api/check').status_code == 200
    sign_in(client, 'alice', 'alice-password')
    res = client.post('/api/people/dave/archive')
    assert res.status_code == 200 and res.get_json()['archived']['archived_by'] == 'alice'
    # Their session ends at once, and they cannot sign in again.
    assert dave.get('/api/check').status_code == 401
    res = sign_in(module.app.test_client(), 'dave', 'dave-password-1')
    assert res.status_code == 403 and 'archived' in res.get_json()['error']
    # Still in the lab, for its leads: listed as having left, not counted, not to be added again.
    body = client.get('/api/admin/overview').get_json()
    dave_row = next(u for u in body['users'] if u['username'] == 'dave')
    assert dave_row['archived'] and dave_row['labs'][0]['lab_id'] == lab['id']
    gl = next(l for l in body['labs'] if l['id'] == lab['id'])
    assert gl['members'] == 3 and gl['archived_members'] == 1
    assert module.labs.role_in('dave', lab['id']) == 'member'
    # Brought back: signs in as before.
    assert client.delete('/api/people/dave/archive').status_code == 200
    assert sign_in(module.app.test_client(), 'dave', 'dave-password-1').status_code == 200


def test_who_archives_whom(portal):
    module, client, _ = portal
    leavers(module)
    sign_in(client, 'alice', 'alice-password')
    body = client.get('/api/admin/overview').get_json()
    may = {u['username']: u['can_archive'] for u in body['users']}
    # A lab admin: people only in their labs; not someone also in another lab, nor themselves.
    assert may == {'alice': False, 'dave': True, 'erin': True, 'fred': False}
    assert client.post('/api/people/fred/archive').status_code == 403
    assert client.post('/api/people/alice/archive').status_code == 403
    assert client.post('/api/people/boss/archive').status_code == 403
    # A member: nobody.
    erin = module.app.test_client()
    sign_in(erin, 'erin', 'erin-password-1')
    assert erin.post('/api/people/dave/archive').status_code == 403
    # An administrator: anyone but themselves.
    boss = module.app.test_client()
    sign_in(boss, 'boss', 'boss-password')
    assert boss.post('/api/people/fred/archive').status_code == 200
    assert boss.post('/api/people/alice/archive').status_code == 200
    assert boss.post('/api/people/boss/archive').status_code == 403


def test_a_lab_keeps_the_people_who_left(portal):
    module, client, _ = portal
    lab, other = leavers(module)
    sign_in(client, 'boss', 'boss-password')
    for name in ('alice', 'dave', 'erin', 'fred'):
        client.post(f'/api/people/{name}/archive')
    assert module.labs.get(lab['id'])['members'] == 0
    res = client.delete(f"/api/admin/labs/{lab['id']}")
    assert res.status_code == 400 and 'archived' in res.get_json()['error']
    assert 'dave' not in client.get('/api/admin/overview').get_json()['addable']



def test_the_tool_links_and_their_shortcuts_are_served_to_the_dashboard(portal):
    _, client, _ = portal
    res = client.get('/modules.js')
    assert res.status_code == 200 and res.mimetype == 'text/javascript'
    assert b'Ctrl+Shift+' in res.data
    assert b'src="modules.js"' in (Path(__file__).parent / 'pages' / 'dashboard.html').read_bytes()

def test_a_refused_orcid_or_ror_leaves_what_was_typed_in_its_field():
    """
    A mistyped ROR id or ORCID iD is refused with its reason (400), and the dashboard then keeps the
    field open as typed with the reason beside it: every such field saves through actTyped or says
    so with refused(), never through act(), which redraws the tab and loses what was typed.
    """
    page = (Path(__file__).parent / 'pages' / 'dashboard.html').read_text(encoding='utf-8')
    for call in ("api('PUT', `api/admin/labs/${lab.id}/ror`", "api('PUT', 'api/admin/hosting', { ror: typed }",
                 "api('PUT', `api/people/${name}/orcid`"):
        assert f'actTyped({call}' in page and f'act({call}' not in page
    assert "refused($('ownOrcid'), err.message)" in page
    typed = page[page.index('async function actTyped('):page.index('/* --- tabs')]
    caught = typed[typed.index('catch (err)'):typed.index("if (done)")]
    assert 'refused(input, err.message)' in caught and 'return' in caught and 'tab.show' not in caught
    assert '.sub.refused' in (Path(__file__).parent / 'pages' / 'style.css').read_text(encoding='utf-8')


def test_the_icons_are_served_to_anyone(portal):
    _, client, _ = portal
    res = client.get('/trellis.svg')
    assert res.status_code == 200 and res.mimetype == 'image/svg+xml'
    for name in ('moclo', 'editor', 'notebook', 'seeds', 'stocks', 'booking', 'genome', 'dashboard',
                 'backups'):
        res = client.get(f'/icons/{name}.svg')
        assert res.status_code == 200 and res.mimetype == 'image/svg+xml' and b'<svg' in res.data, name
    for bad in ('nope', '..%2Fportal', 'Moclo', 'a' * 40):
        assert client.get(f'/icons/{bad}.svg').status_code == 404, bad


# ---------------------------------------------------------------------------
# Label stock the lab buys itself
# ---------------------------------------------------------------------------

CRYO_TAG = {'name': 'Cryo-Tag 38 mm', 'tag_w': 38.1, 'tag_h': 12.7, 'spot': 9.5, 'gap': 5}


def test_a_label_the_lab_measured_is_offered_to_everyone(portal):
    """Anyone signed in adds one, and everyone's labels page then sees it."""
    module, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    assert client.get('/api/label-stocks').get_json()['label_stocks'] == []
    made = client.post('/api/label-stocks', json=CRYO_TAG)
    assert made.status_code == 200
    stock = made.get_json()['label_stock']
    assert stock['name'] == 'Cryo-Tag 38 mm' and stock['tag_w'] == 38.1 and stock['spot'] == 9.5
    assert stock['created_by'] == 'alice'
    assert stock['dymo_label'] == '', 'no DYMO stock named until somebody knows it'
    # Another member, who did not add it, is offered it just the same.
    other = module.app.test_client()
    sign_in(other, 'boss', 'boss-password')
    assert [s['name'] for s in other.get('/api/label-stocks').get_json()['label_stocks']] == ['Cryo-Tag 38 mm']


def test_a_label_is_changed_and_removed(portal):
    _, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    stock = client.post('/api/label-stocks', json=CRYO_TAG).get_json()['label_stock']
    changed = client.patch(f"/api/label-stocks/{stock['id']}", json={**CRYO_TAG, 'dymo_label': 'Small30336'})
    assert changed.status_code == 200 and changed.get_json()['label_stock']['dymo_label'] == 'Small30336'
    assert client.delete(f"/api/label-stocks/{stock['id']}").status_code == 200
    assert client.get('/api/label-stocks').get_json()['label_stocks'] == []
    for gone in (client.patch(f"/api/label-stocks/{stock['id']}", json=CRYO_TAG),
                 client.delete(f"/api/label-stocks/{stock['id']}")):
        assert gone.status_code == 404


def test_a_label_needs_a_name_of_its_own_and_sizes_that_could_be_a_label(portal):
    _, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    client.post('/api/label-stocks', json=CRYO_TAG)
    for bad, says in (
            ({**CRYO_TAG, 'name': ''}, 'name'),
            ({**CRYO_TAG, 'name': 'cryo-tag 38 MM'}, 'already'),          # the same name, cased differently
            ({**CRYO_TAG, 'name': 'Nothing wide', 'tag_w': 0}, 'tag w'),
            ({**CRYO_TAG, 'name': 'Huge', 'tag_w': 5000}, 'tag w'),
            ({**CRYO_TAG, 'name': 'Wordy', 'tag_h': 'wide'}, 'tag h'),
            ({**CRYO_TAG, 'name': 'Sideways', 'orientation': 'Diagonal'}, 'Orientation')):
        res = client.post('/api/label-stocks', json=bad)
        assert res.status_code == 400 and says in res.get_json()['error'], bad
    assert len(client.get('/api/label-stocks').get_json()['label_stocks']) == 1
    # A spot of 0 is a label with none, which is allowed where a tag of 0 is not.
    assert client.post('/api/label-stocks', json={**CRYO_TAG, 'name': 'Plain tag', 'spot': 0}).status_code == 200


def test_labels_are_for_people_who_have_signed_in(portal):
    _, client, _ = portal
    for res in (client.get('/api/label-stocks'), client.post('/api/label-stocks', json=CRYO_TAG),
                client.patch('/api/label-stocks/whatever', json=CRYO_TAG), client.delete('/api/label-stocks/whatever')):
        assert res.status_code == 401


def test_the_demo_is_kept_to_itself(portal):
    """The demo's lab admin sees no real account and brings no one into the demo."""
    module, client, moclo = portal
    lab = gardiner(module)
    group = module.labs.create_chair_group('Demo Chair Group', 'boss')
    module.labs.set_chair_group(lab['id'], group['id'])
    module.directory.create('fred', 'fred-password-1', is_admin=False)
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_role('alice', 'lab_admin', lab['id'])
    assert not module.labs.in_demo('alice')
    module.labs.set_demo_chair_group(group['id'])
    assert module.labs.in_demo('alice') and not module.labs.in_demo('fred')
    sign_in(client, 'alice', 'alice-password')
    assert client.get('/api/admin/overview').get_json()['addable'] == []
    members = f"/api/lab/{lab['id']}/members"
    assert client.post(members, json={'username': 'fred'}).status_code == 403
    assert client.post(members, json={'username': 'newbie', 'password': 'newbie-password-1'}).status_code == 403
    module.labs.set_demo_chair_group(None)
    assert not module.labs.in_demo('alice')


def test_a_lab_lead_archives_the_members_of_their_lab(portal):
    module, client, _ = portal
    lab, _ = leavers(module)
    module.directory.create('gus', 'gus-password-1', is_admin=False)
    module.labs.set_lab('gus', lab['id'])
    module.labs.set_role('gus', 'lab_lead', lab['id'])
    module.labs.set_role('erin', 'lab_lead', lab['id'])
    gus = module.app.test_client()
    sign_in(gus, 'gus', 'gus-password-1')
    may = {u['username']: u['can_archive'] for u in gus.get('/api/admin/overview').get_json()['users']}
    # A member of their lab only: yes. Another lead, the lab admin, someone also in another lab: no.
    assert may['dave'] and not may['erin'] and not may['alice'] and not may['fred']
    assert gus.post('/api/people/erin/archive').status_code == 403
    assert gus.post('/api/people/fred/archive').status_code == 403
    assert gus.post('/api/people/dave/archive').status_code == 200
    assert gus.delete('/api/people/dave/archive').status_code == 200


def _tool_databases(tmp_path, monkeypatch, dave_id):
    """Small copies of each tool's database, with some work of dave's (and of erin's, not to be reported)."""
    def make(name, env, script):
        path = tmp_path / f'{name}.db'
        conn = sqlite3.connect(path)
        conn.executescript(script)
        conn.commit()
        conn.close()
        monkeypatch.setenv(env, str(path))
    make('notebook', 'NOTEBOOK_DATABASE_PATH', """
        CREATE TABLE notes (id TEXT, title TEXT, type TEXT, space TEXT, owner TEXT, created_by TEXT,
                            created_at TEXT, updated_at TEXT, deleted_at TEXT);
        INSERT INTO notes VALUES ('1', '2026-10-01 Cloning day', 'day', 'notebook', 'dave', 'dave', '2026-10-01', '2026-10-02', NULL),
                                 ('2', 'Old page', 'page', 'notebook', 'dave', 'dave', '2026-09-01', NULL, '2026-09-02'),
                                 ('3', 'Miniprep', 'protocol', 'library', NULL, 'dave', '2026-09-05', NULL, NULL),
                                 ('4', 'Erin page', 'page', 'notebook', 'erin', 'erin', '2026-10-01', NULL, NULL),
                                 ('5', 'dave', 'notebook', 'notebook', 'dave', NULL, '2026-01-01', NULL, NULL);
        CREATE TABLE revisions (note_id TEXT, changed_by TEXT);
        INSERT INTO revisions VALUES ('1', 'dave'), ('1', 'dave');""")
    make('seeds', 'SEEDS_DATABASE_PATH', """
        CREATE TABLE lines (code TEXT, name TEXT, lab TEXT, kind TEXT, created_by TEXT, created_at TEXT,
                            updated_at TEXT, deleted_at TEXT);
        INSERT INTO lines VALUES ('GL-0001', '35S:tRFP #3', 'Gardiner Lab', 'transgenic', 'dave', '2026-10-03', NULL, NULL);""")
    make('stocks', 'STOCKS_DATABASE_PATH', """
        CREATE TABLE primers (code TEXT, name TEXT, lab TEXT, status TEXT, created_by TEXT, created_at TEXT,
                              updated_at TEXT, deleted_at TEXT);
        INSERT INTO primers VALUES ('P-0007', 'tRFP fwd', 'Gardiner Lab', 'in stock', 'dave', '2026-09-20', NULL, NULL);""")
    make('booking', 'BOOKING_DATABASE_PATH', """
        CREATE TABLE bookings (title TEXT, starts_at TEXT, ends_at TEXT, status TEXT, booked_by TEXT);
        INSERT INTO bookings VALUES ('Confocal', '2026-10-05T09:00:00Z', '2026-10-05T11:00:00Z', 'booked', 'dave');""")
    make('genome', 'GENOME_DATABASE_PATH', """
        CREATE TABLE tracks (name TEXT, owner_lab TEXT, type TEXT, created_by TEXT, created_at TEXT);
        INSERT INTO tracks VALUES ('RNA-seq rep 1', 'lab-g', 'bigwig', 'dave', '2026-10-06');""")
    make('parts', 'PARTS_DB', f"""
        CREATE TABLE parts (name TEXT, part_type TEXT, lab_source TEXT, contributor TEXT, upload_date TEXT);
        INSERT INTO parts VALUES ('tRFP CDS', 'CDS', 'Gardiner Lab', '{dave_id}', '2026-09-10');""")


def test_the_report_of_someones_work(portal, tmp_path, monkeypatch):
    """Everything dave made, in every tool, for whoever may archive him; a copy kept when he is archived."""
    module, client, _ = portal
    leavers(module)
    _tool_databases(tmp_path, monkeypatch, module.directory.find('dave')['id'])
    sign_in(client, 'alice', 'alice-password')
    page = client.get('/api/people/dave/report')
    assert page.status_code == 200 and page.mimetype == 'text/html'
    text = page.get_data(as_text=True)
    for found in ('2026-10-01 Cloning day', 'Miniprep', '35S:tRFP #3', 'tRFP fwd', 'Confocal', 'RNA-seq rep 1',
                  'tRFP CDS', 'Page revisions saved'):
        assert found in text, found
    # Not deleted work, not someone else's, not the notebook itself.
    assert 'Old page' not in text and 'Erin page' not in text
    assert '2026-10-06' in text            # his last work
    csv_text = client.get('/api/people/dave/report?format=csv').get_data(as_text=True)
    assert csv_text.splitlines()[0] == 'tool,what,code,name,lab,made,changed,status'
    assert 'Seed Bank,Lines,GL-0001,35S:tRFP #3,Gardiner Lab' in csv_text
    # A member does not see it.
    erin = module.app.test_client()
    sign_in(erin, 'erin', 'erin-password-1')
    assert erin.get('/api/people/dave/report').status_code == 403
    # Archiving keeps a copy as it is that day, linked from the report.
    kept = client.post('/api/people/dave/archive').get_json()['report']
    assert kept and client.get('/api/people/dave/report?copies=1').get_json()['copies'] == [kept]
    copy = client.get(f'/api/people/dave/report?copy={kept}')
    assert copy.status_code == 200 and 'Miniprep' in copy.get_data(as_text=True)
    assert 'Archived ' in copy.get_data(as_text=True)
    assert f'?copy={kept}' in client.get('/api/people/dave/report').get_data(as_text=True)
    assert client.get('/api/people/dave/report?copy=../../suite').status_code == 404


def test_a_report_without_the_tools_is_still_made(portal, tmp_path, monkeypatch):
    module, client, _ = portal
    leavers(module)
    for env in ('NOTEBOOK_DATABASE_PATH', 'SEEDS_DATABASE_PATH', 'STOCKS_DATABASE_PATH', 'BOOKING_DATABASE_PATH',
                'GENOME_DATABASE_PATH', 'PARTS_DB'):
        monkeypatch.setenv(env, str(tmp_path / 'none.db'))
    sign_in(client, 'alice', 'alice-password')
    text = client.get('/api/people/dave/report').get_data(as_text=True)
    assert 'No work of theirs was found' in text and 'Not found on this server' in text


# --- the HPC Terminal's networks ------------------------------------------------------------------

def test_the_hpc_terminals_networks_start_from_env_and_are_set_on_the_dashboard(tmp_path, monkeypatch, capsys):
    import json
    import sqlite3
    moclo = tmp_path / 'moclo.db'
    make_directory(moclo, [('boss', 'boss-password', True), ('alice', 'alice-password', False)])
    module = load(monkeypatch, moclo, tmp_path / 'missing.db', tmp_path / 'suite.db',
                  TERMINAL_ALLOWED_NETWORKS='192.168.2.0/24', TERMINAL_NETWORK_LIMIT='')
    client = module.app.test_client()
    sign_in(client, 'alice', 'alice-password')
    assert client.get('/api/admin/terminal').status_code == 403
    assert client.put('/api/admin/terminal', json={'networks': [{'network': '10.0.0.0/8'}]}).status_code == 403
    client.post('/logout')
    sign_in(client, 'boss', 'boss-password')
    data = client.get('/api/admin/terminal').get_json()
    assert data['from'] == 'env' and data['networks'] == [{'network': '192.168.2.0/24', 'note': 'from .env'}]
    saved = client.put('/api/admin/terminal', json={'networks': [
        {'network': '192.168.2.19', 'note': 'Tower'}, {'network': '131.211.32.0/24', 'note': 'UU'},
        {'network': '131.211.32.5/24', 'note': 'the same network again'}]}).get_json()
    assert saved['from'] == 'dashboard' and saved['changed']['by'] == 'boss'
    assert saved['networks'] == [{'network': '192.168.2.19/32', 'note': 'Tower'}, {'network': '131.211.32.0/24', 'note': 'UU'}]
    assert "boss set the HPC Terminal's networks: 192.168.2.19/32, 131.211.32.0/24" in capsys.readouterr().out
    # What the terminal reads (netpolicy.from_dashboard): the same key, a list of {network, note}.
    conn = sqlite3.connect(tmp_path / 'suite.db')
    stored = json.loads(conn.execute("SELECT value FROM settings WHERE key = 'terminal.networks'").fetchone()[0])
    conn.close()
    assert [e['network'] for e in stored] == ['192.168.2.19/32', '131.211.32.0/24']
    for bad, why in (('0.0.0.0/0', 'every address'), ('10.0.0.0/4', 'too wide'), ('127.0.0.1', 'the server itself'),
                     ('169.254.169.254', 'link-local'), ('lab cluster', 'not a network')):
        res = client.put('/api/admin/terminal', json={'networks': [{'network': bad}]})
        assert res.status_code == 400 and why in res.get_json()['error'], bad
    assert client.put('/api/admin/terminal', json={'networks': []}).status_code == 400
    back = client.put('/api/admin/terminal', json={'networks': None}).get_json()
    assert back['from'] == 'env' and back['networks'][0]['network'] == '192.168.2.0/24'


def test_the_servers_limit_bounds_the_dashboards_networks(tmp_path, monkeypatch):
    moclo = tmp_path / 'moclo.db'
    make_directory(moclo, [('boss', 'boss-password', True)])
    module = load(monkeypatch, moclo, tmp_path / 'missing.db', tmp_path / 'suite.db',
                  TERMINAL_NETWORK_LIMIT='192.168.0.0/16')
    client = module.app.test_client()
    sign_in(client, 'boss', 'boss-password')
    data = client.get('/api/admin/terminal').get_json()
    assert data['from'] == 'default' and data['limit'] == ['192.168.0.0/16']
    res = client.put('/api/admin/terminal', json={'networks': [{'network': '131.211.32.0/24'}]})
    assert res.status_code == 400 and 'outside what the server allows' in res.get_json()['error']
    assert client.put('/api/admin/terminal', json={'networks': [{'network': '192.168.2.0/24'}]}).status_code == 200


# ---------------------------------------------------------------------------
# An administrator manages accounts and access, not the labs' work
# ---------------------------------------------------------------------------

def test_a_password_set_by_an_administrator_signs_in_once_to_choose_your_own(portal):
    module, client, _ = portal
    leavers(module)
    sign_in(client, 'boss', 'boss-password')
    assert client.put('/api/admin/users/dave/password', json={'password': 'boss-chose-1'}).status_code == 200
    dave = module.app.test_client()
    res = sign_in(dave, 'dave', 'boss-chose-1').get_json()
    assert res['must_change'] is True
    # Nothing opens with it: not the tools, not the dashboard's other parts.
    assert check(dave).status_code == 401
    assert dave.get('/api/admin/overview').status_code in (401, 403)
    me = dave.get('/api/session').get_json()['user']
    assert me['must_change'] is True and me['password_set_by']['set_by'] == 'boss'
    # Not the password boss chose, again.
    again = dave.post('/api/account/password', json={'current': 'boss-chose-1', 'new': 'boss-chose-1'})
    assert again.status_code == 400 and 'boss' in again.get_json()['error']
    assert dave.post('/api/account/password', json={'current': 'boss-chose-1', 'new': 'daves-own-1'}).status_code == 200
    assert check(dave).status_code == 200
    # And the next sign-in is an ordinary one.
    later = module.app.test_client()
    assert sign_in(later, 'dave', 'daves-own-1').get_json().get('must_change') is None
    assert check(later).status_code == 200


def test_an_account_made_for_someone_signs_in_once_too(portal):
    module, client, _ = portal
    lab, _ = leavers(module)
    alice = module.app.test_client()
    sign_in(alice, 'alice', 'alice-password')
    assert alice.post(f"/api/lab/{lab['id']}/members", json={'username': 'gina', 'password': 'alice-chose-1'}).status_code == 201
    gina = module.app.test_client()
    assert sign_in(gina, 'gina', 'alice-chose-1').get_json()['must_change'] is True
    assert check(gina).status_code == 401


def test_the_access_log_is_for_the_people_concerned_and_their_lab_admins(portal):
    module, client, _ = portal
    lab, other = leavers(module)
    sign_in(client, 'boss', 'boss-password')
    client.put('/api/admin/users/dave/password', json={'password': 'boss-chose-1'})
    client.post(f"/api/lab/{other['id']}/members", json={'username': 'erin'})
    # The administrator sees all of it.
    actions = {(e['action'], e['target']) for e in client.get('/api/access-log').get_json()['entries']}
    assert ('set a new password', 'dave') in actions and ('added to the lab', 'erin') in actions
    # Gardiner Lab's lab admin sees what concerns its people.
    alice = module.app.test_client()
    sign_in(alice, 'alice', 'alice-password')
    seen = alice.get('/api/access-log').get_json()['entries']
    assert {'dave', 'erin'} <= {e['target'] for e in seen}
    assert all(e['actor'] == 'boss' for e in seen)
    # A member sees only their own.
    fred = module.app.test_client()
    sign_in(fred, 'fred', 'fred-password-1')
    assert fred.get('/api/access-log').get_json()['entries'] == []


def test_an_administrator_does_not_see_the_report_of_someones_work(portal, tmp_path, monkeypatch):
    module, client, _ = portal
    leavers(module)
    _tool_databases(tmp_path, monkeypatch, module.directory.find('dave')['id'])
    sign_in(client, 'boss', 'boss-password')
    assert client.get('/api/people/dave/report').status_code == 403
    users = {u['username']: u for u in client.get('/api/admin/overview').get_json()['users']}
    assert users['dave']['can_see_work'] is False
    # Archiving is account management: still theirs, and the copy is kept for the lab.
    assert client.post('/api/people/dave/archive').status_code == 200
    assert client.get('/api/people/dave/report?copies=1').status_code == 403
    alice = module.app.test_client()
    sign_in(alice, 'alice', 'alice-password')
    assert len(alice.get('/api/people/dave/report?copies=1').get_json()['copies']) == 1


def test_an_administrator_does_not_add_themselves_to_a_lab_with_people_in_it(portal):
    module, client, _ = portal
    lab, other = leavers(module)
    sign_in(client, 'boss', 'boss-password')
    r = client.post(f"/api/lab/{lab['id']}/members", json={'username': 'boss'})
    assert r.status_code == 403 and 'lab admin' in r.get_json()['error']
    assert client.put('/api/admin/users/boss/lab', json={'lab_id': lab['id']}).status_code == 403
    assert module.labs.role_in('boss', lab['id']) is None
    # A new lab nobody is in yet is fine.
    empty = module.labs.create('New Lab', 'boss')
    assert client.post(f"/api/lab/{empty['id']}/members", json={'username': 'boss'}).status_code == 201
    # Nor do they raise their own role in it: its lab admin does.
    assert client.put(f"/api/lab/{empty['id']}/members/boss", json={'role': 'lab_admin'}).status_code == 403
    # Once in a lab, their lab role is what the tools go by.
    assert client.get('/api/session').get_json()['user']['lab_role'] == 'member'


def test_a_lab_admin_runs_their_own_lab(portal):
    """Its registration code, and its people's roles there: its lab admin's, not only an administrator's."""
    module, _, _ = portal
    lab, other = leavers(module)
    alice = module.app.test_client()
    sign_in(alice, 'alice', 'alice-password')
    old = gardiner(module)['registration_code']
    assert alice.post(f"/api/admin/labs/{lab['id']}/code").status_code == 200
    assert module.labs.get(lab['id'])['registration_code'] not in (None, old)
    assert alice.delete(f"/api/admin/labs/{lab['id']}/code").status_code == 200
    assert module.labs.get(lab['id'])['registration_code'] is None
    assert alice.post(f"/api/admin/labs/{other['id']}/code").status_code == 403
    # Roles in their lab: members and lab leads, up to lab admin; not their own, not another lab.
    assert alice.put(f"/api/lab/{lab['id']}/members/dave", json={'role': 'lab_lead'}).status_code == 200
    assert module.labs.role_in('dave', lab['id']) == 'lab_lead'
    assert alice.put(f"/api/lab/{lab['id']}/members/erin", json={'role': 'lab_admin'}).status_code == 200
    assert alice.put(f"/api/lab/{lab['id']}/members/erin", json={'role': 'member'}).status_code == 403
    assert alice.put(f"/api/lab/{lab['id']}/members/alice", json={'role': 'member'}).status_code == 403
    assert alice.put(f"/api/lab/{other['id']}/members/fred", json={'role': 'lab_lead'}).status_code == 403
    overview = alice.get('/api/admin/overview').get_json()
    assert [l['runs'] for l in overview['labs'] if l['id'] == lab['id']] == [True]
    # A lab lead does not.
    dave = module.app.test_client()
    sign_in(dave, 'dave', 'dave-password-1')
    assert dave.post(f"/api/admin/labs/{lab['id']}/code").status_code == 403
    assert dave.put(f"/api/lab/{lab['id']}/members/fred", json={'role': 'lab_lead'}).status_code == 403


# ---------------------------------------------------------------------------
# ORCID and ROR
# ---------------------------------------------------------------------------

ORCID, ORCID_X, OTHER_ORCID = '0000-0002-1825-0097', '0000-0002-1694-233X', '0000-0001-5109-3700'
UU, OTHER_ROR = 'https://ror.org/04pp8hn57', 'https://ror.org/02mhbdp94'


def test_people_set_their_own_orcid(portal):
    module, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    assert client.get('/api/session').get_json()['user']['orcid'] is None
    r = client.put('/api/account/orcid', json={'orcid': ' https://orcid.org/0000 0002 1825 0097 '})
    assert r.status_code == 200 and r.get_json()['orcid'] == ORCID
    assert client.get('/api/session').get_json()['user']['orcid'] == ORCID
    # As a tool reads it, from suite.db.
    conn = sqlite3.connect(module.labs.db_path())
    assert conn.execute("SELECT orcid, set_by FROM people WHERE username = 'alice'").fetchone() == (ORCID, 'alice')
    conn.close()
    # One with an X; and what is not one changes nothing.
    assert client.put('/api/account/orcid', json={'orcid': '000000021694233x'}).get_json()['orcid'] == ORCID_X
    for bad in ('0000-0002-1825-0098', '1234', 'alice'):
        assert client.put('/api/account/orcid', json={'orcid': bad}).status_code == 400, bad
    assert module.labs.orcid('alice') == ORCID_X
    # Empty is allowed: none.
    assert client.put('/api/account/orcid', json={'orcid': ''}).get_json()['orcid'] is None
    assert module.labs.orcid('alice') is None and module.labs.orcids() == {}
    assert client.put('/api/account/orcid', json={}).status_code == 200


def test_no_two_accounts_hold_the_same_orcid(portal):
    module, client, _ = portal
    sign_in(client, 'alice', 'alice-password')
    assert client.put('/api/account/orcid', json={'orcid': ORCID}).status_code == 200
    # Saving your own again is no clash.
    assert client.put('/api/account/orcid', json={'orcid': ORCID}).status_code == 200
    client.post('/api/logout')
    sign_in(client, 'boss', 'boss-password')
    r = client.put('/api/account/orcid', json={'orcid': f'https://orcid.org/{ORCID}'})
    assert r.status_code == 400 and 'alice' not in r.get_json()['error']
    assert client.put('/api/people/boss/orcid', json={'orcid': ORCID}).status_code == 400
    assert module.labs.orcids() == {'alice': ORCID}
    # Once alice's is gone it is free again.
    assert client.put('/api/people/alice/orcid', json={'orcid': ''}).status_code == 200
    assert client.put('/api/account/orcid', json={'orcid': ORCID}).status_code == 200
    assert module.labs.orcids() == {'boss': ORCID}


def test_only_an_administrator_sets_someone_elses_orcid(portal):
    module, client, _ = portal
    lab = gardiner(module)
    module.directory.create('dave', 'dave-password-1', is_admin=False)
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_role('alice', 'lab_admin', lab['id'])
    module.labs.set_lab('dave', lab['id'])
    # Not signed in: nobody's.
    assert client.put('/api/account/orcid', json={'orcid': ORCID}).status_code == 401
    assert client.put('/api/people/dave/orcid', json={'orcid': ORCID}).status_code == 401
    # A member: their own only. Their lab admin neither: an ORCID iD is the person's.
    sign_in(client, 'dave', 'dave-password-1')
    assert client.put('/api/people/alice/orcid', json={'orcid': ORCID}).status_code == 403
    assert client.put('/api/account/orcid', json={'orcid': ORCID}).status_code == 200
    client.post('/api/logout')
    sign_in(client, 'alice', 'alice-password')
    assert client.put('/api/people/dave/orcid', json={'orcid': ''}).status_code == 403
    # They do see it, with the lab's people.
    rows = {u['username']: u for u in client.get('/api/admin/overview').get_json()['users']}
    assert rows['dave']['orcid'] == ORCID and rows['alice']['orcid'] is None
    client.post('/api/logout')
    # An administrator: anyone's, set and cleared.
    sign_in(client, 'boss', 'boss-password')
    r = client.put('/api/people/alice/orcid', json={'orcid': OTHER_ORCID})
    assert r.status_code == 200 and r.get_json() == {'ok': True, 'username': 'alice', 'orcid': OTHER_ORCID}
    assert client.put('/api/people/alice/orcid', json={'orcid': 'nonsense'}).status_code == 400
    assert client.put('/api/people/nobody/orcid', json={'orcid': ORCID_X}).status_code == 404
    conn = sqlite3.connect(module.labs.db_path())
    assert conn.execute("SELECT set_by FROM people WHERE username = 'alice'").fetchone() == ('boss',)
    conn.close()
    assert client.put('/api/people/dave/orcid', json={'orcid': ''}).get_json()['orcid'] is None
    assert module.labs.orcids() == {'alice': OTHER_ORCID}
    # A removed account takes its ORCID iD with it.
    assert client.delete('/api/admin/users/alice').status_code == 200
    assert module.labs.orcids() == {}


def test_an_orcid_waits_for_a_password_of_your_own_and_a_teaching_account_has_none(portal):
    module, client, _ = portal
    sign_in(client, 'admin', 'admin123')
    assert client.put('/api/account/orcid', json={'orcid': ORCID}).status_code == 403
    client.post('/api/logout')
    module.labs.set_teaching_accounts(['alice'])
    sign_in(client, 'alice', 'alice-password')
    assert client.put('/api/account/orcid', json={'orcid': ORCID}).status_code == 403
    client.post('/api/logout')
    sign_in(client, 'boss', 'boss-password')
    assert client.put('/api/people/alice/orcid', json={'orcid': ORCID}).status_code == 403
    assert module.labs.orcids() == {}


def effective_ror_as_a_tool_reads_it(module, lab_id):
    """The query the README gives the tools, on suite.db itself."""
    conn = sqlite3.connect(f'file:{module.labs.db_path()}?mode=ro', uri=True)
    try:
        return conn.execute("SELECT COALESCE(labs.ror, (SELECT value FROM settings WHERE key = 'hosting.ror')) "
                            'FROM labs WHERE id = ?', (lab_id,)).fetchone()[0]
    finally:
        conn.close()


def test_the_institutions_ror_is_set_on_the_hosting_tab(no_proxy):
    module, client, _ = no_proxy
    lab = gardiner(module)
    sign_in(client, 'alice', 'alice-password')
    assert client.put('/api/admin/hosting', json={'ror': UU}).status_code == 403
    client.post('/api/logout')
    sign_in(client, 'boss', 'boss-password')
    assert client.get('/api/admin/hosting').get_json()['settings']['ror'] == {'value': None}
    assert effective_ror_as_a_tool_reads_it(module, lab['id']) is None
    # The nine characters alone will do; it is kept as the address.
    settings = client.put('/api/admin/hosting', json={'ror': '04PP8HN57'}).get_json()['settings']
    assert settings['ror'] == {'value': UU} and module.labs.institution_ror() == UU
    # What is not one is refused, and nothing sent with it is saved either.
    for bad in ('04pp8hn58', '14pp8hn57', '04pl8hn57', 'Utrecht University'):
        r = client.put('/api/admin/hosting', json={'ror': bad, 'allow_registration': False})
        assert r.status_code == 400, bad
    assert module.labs.institution_ror() == UU and module.labs.registration_open()
    # The other settings are saved without touching it.
    client.put('/api/admin/hosting', json={'public_url': 'https://lab.example.org'})
    assert module.labs.institution_ror() == UU
    # Every lab goes by it.
    seen = client.get('/api/admin/overview').get_json()
    assert seen['institution_ror'] == UU
    assert [(x['ror'], x['effective_ror']) for x in seen['labs']] == [(None, UU)]
    assert effective_ror_as_a_tool_reads_it(module, lab['id']) == UU
    # Empty, or null: none.
    assert client.put('/api/admin/hosting', json={'ror': ''}).get_json()['settings']['ror'] == {'value': None}
    client.put('/api/admin/hosting', json={'ror': UU})
    assert client.put('/api/admin/hosting', json={'ror': None}).get_json()['settings']['ror'] == {'value': None}
    assert effective_ror_as_a_tool_reads_it(module, lab['id']) is None


def test_a_lab_has_a_ror_of_its_own_or_the_institutions(portal):
    module, _, _ = portal
    lab, other = leavers(module)
    module.labs.set_institution_ror(UU)
    boss, alice, dave = (module.app.test_client() for _ in range(3))
    sign_in(boss, 'boss', 'boss-password')
    sign_in(alice, 'alice', 'alice-password')        # lab admin of the Gardiner Lab
    sign_in(dave, 'dave', 'dave-password-1')
    module.labs.set_role('dave', 'lab_lead', lab['id'])
    url = f"/api/admin/labs/{lab['id']}/ror"
    # Its lab admin, or an administrator; not its lead, and not another lab's.
    assert dave.put(url, json={'ror': OTHER_ROR}).status_code == 403
    assert alice.put(f"/api/admin/labs/{other['id']}/ror", json={'ror': OTHER_ROR}).status_code == 403
    assert boss.put('/api/admin/labs/nope/ror', json={'ror': OTHER_ROR}).status_code == 404
    row = alice.put(url, json={'ror': '02mhbdp94'}).get_json()['lab']
    assert (row['ror'], row['effective_ror']) == (OTHER_ROR, OTHER_ROR)
    # Mistyped: refused with the reason, for the dashboard to show beside the field, and nothing changes.
    res = alice.put(url, json={'ror': '02mhbdp95'})
    assert res.status_code == 400 and res.get_json()['error']
    assert module.labs.get(lab['id'])['ror'] == OTHER_ROR
    # Its own counts for it; the other lab still goes by the institution's.
    assert effective_ror_as_a_tool_reads_it(module, lab['id']) == OTHER_ROR
    assert effective_ror_as_a_tool_reads_it(module, other['id']) == UU
    seen = {x['name']: (x['ror'], x['effective_ror']) for x in boss.get('/api/admin/overview').get_json()['labs']}
    assert seen == {'Gardiner Lab': (OTHER_ROR, OTHER_ROR), 'Smith Lab': (None, UU)}
    # A lab lead sees it, read-only.
    assert dave.get('/api/admin/overview').get_json()['labs'][0]['effective_ror'] == OTHER_ROR
    # Without the institution's, a lab's own still counts, and the others have none.
    module.labs.set_institution_ror('')
    assert effective_ror_as_a_tool_reads_it(module, lab['id']) == OTHER_ROR
    assert effective_ror_as_a_tool_reads_it(module, other['id']) is None
    module.labs.set_institution_ror(UU)
    # Empty: back to the institution's. An administrator may, too.
    row = boss.put(url, json={'ror': ''}).get_json()['lab']
    assert (row['ror'], row['effective_ror']) == (None, UU)
    assert effective_ror_as_a_tool_reads_it(module, lab['id']) == UU


def test_the_demos_lab_admin_does_not_change_its_ror(portal):
    module, client, _ = portal
    lab = gardiner(module)
    group = module.labs.create_chair_group('Demo Chair Group', 'boss')
    module.labs.set_chair_group(lab['id'], group['id'])
    module.labs.set_lab('alice', lab['id'])
    module.labs.set_role('alice', 'lab_admin', lab['id'])
    module.labs.set_demo_chair_group(group['id'])
    sign_in(client, 'alice', 'alice-password')
    assert client.put(f"/api/admin/labs/{lab['id']}/ror", json={'ror': UU}).status_code == 403
    assert module.labs.get(lab['id'])['ror'] is None


def test_a_suite_database_from_before_gets_orcid_and_ror(tmp_path, monkeypatch):
    """Updated in place: the new table and column are added, and what was there stays."""
    make_directory(tmp_path / 'moclo.db', [('boss', 'boss-password', True)])
    conn = sqlite3.connect(tmp_path / 'suite.db')
    conn.executescript("""
        CREATE TABLE chair_groups (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                                   created_by TEXT, created_at TIMESTAMP);
        CREATE TABLE labs (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, registration_code TEXT,
                           code_updated_by TEXT, code_updated_at TIMESTAMP, created_at TIMESTAMP,
                           chair_group_id TEXT REFERENCES chair_groups(id));
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO labs (id, name, registration_code) VALUES ('lab-g', 'Gardiner Lab', 'maple-reed-fern-42');
        INSERT INTO settings VALUES ('hosting.public_url', 'https://lab.example.org');
    """)
    conn.commit()
    conn.close()
    module = load(monkeypatch, tmp_path / 'moclo.db', tmp_path / 'missing.db', tmp_path / 'suite.db')
    lab = module.labs.get('lab-g')
    assert lab['ror'] is None and lab['registration_code'] == 'maple-reed-fern-42'
    assert module.labs.orcids() == {} and module.labs.institution_ror() is None
    assert module.labs.public_url() == 'https://lab.example.org'
    assert module.labs.set_orcid('boss', ORCID, 'boss') == ORCID
    assert module.labs.set_lab_ror('lab-g', UU) == UU
    # Starting again changes nothing.
    module = load(monkeypatch, tmp_path / 'moclo.db', tmp_path / 'missing.db', tmp_path / 'suite.db')
    assert module.labs.orcids() == {'boss': ORCID} and module.labs.get('lab-g')['ror'] == UU
    # What a release from before reads still reads: every column it knew, by name.
    conn = sqlite3.connect(tmp_path / 'suite.db')
    assert conn.execute('SELECT id, name, registration_code, chair_group_id FROM labs').fetchall() == [
        ('lab-g', 'Gardiner Lab', 'maple-reed-fern-42', None)]
    conn.close()
