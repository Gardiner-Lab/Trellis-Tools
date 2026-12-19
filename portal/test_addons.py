"""
Tests for add-ons: pairing a program on someone's computer, and what its token may do.

    python -m pytest portal/
"""

import io
import json
import zipfile

import pytest

from test_portal import load, make_directory, sign_in

APPEND = '/notebook/api/addons/entries'


@pytest.fixture()
def portal(tmp_path, monkeypatch):
    moclo = tmp_path / 'moclo.db'
    make_directory(moclo, [('alice', 'alice-password', False), ('bob', 'bob-password', False),
                           ('boss', 'boss-password', True)])
    module = load(monkeypatch, moclo, tmp_path / 'missing.db', tmp_path / 'suite.db',
                  DEFAULT_LAB_SOURCE='Gardiner Lab')
    return module, module.app.test_client, moclo


def start(client, addon='trellis-cam', device='Lab Mac'):
    return client.post('/api/addons/pair/start', json={'addon': addon, 'device': device})


def poll(client, secret):
    return client.post('/api/addons/pair/poll', json={'pairing': secret})


def connected(portal, username='alice', password='alice-password'):
    """A token for trellis-cam on alice's computer, paired the way the program and the person do it."""
    module, client_for, _ = portal
    program, person = client_for(), client_for()
    started = start(program).get_json()
    sign_in(person, username, password)
    assert person.post(f"/api/addons/pairings/{started['code']}", json={'connect': True}).status_code == 200
    got = poll(program, started['pairing'])
    assert got.status_code == 200
    return got.get_json(), person


def check(client, token, path=APPEND, method='POST', **headers):
    return client.get('/api/check', headers={'X-Original-URI': path, 'X-Original-Method': method,
                                              'Authorization': f'Bearer {token}', **headers})


# ---------------------------------------------------------------------------
# Pairing
# ---------------------------------------------------------------------------

def test_a_program_pairs_and_gets_its_token_once(portal):
    module, client_for, _ = portal
    program, person = client_for(), client_for()
    r = start(program)
    assert r.status_code == 201
    started = r.get_json()
    assert len(started['code']) == 9 and started['code'][4] == '-'
    assert started['connect_url'] == f"/account/addons/connect?code={started['code']}"
    assert poll(program, started['pairing']).status_code == 202          # nobody has connected it yet

    sign_in(person, 'alice', 'alice-password')
    shown = person.get(f"/api/addons/pairings/{started['code'].lower().replace('-', ' ')}").get_json()['pairing']
    assert shown['device'] == 'Lab Mac' and shown['addon']['name'] == 'Trellis Cam'
    assert person.post(f"/api/addons/pairings/{started['code']}", json={'connect': True}).status_code == 200

    got = poll(program, started['pairing'])
    assert got.status_code == 200
    body = got.get_json()
    assert body['status'] == 'connected' and body['username'] == 'alice' and body['token'].startswith('trl_')
    assert body['scopes'] == ['notebook:append']
    # Once only: the pairing is gone, and only the token's hash is kept.
    assert poll(program, started['pairing']).status_code == 404
    with module.labs.connect() as conn:
        stored = conn.execute('SELECT token_hash FROM addon_tokens').fetchone()['token_hash']
    assert body['token'] not in stored
    # It is in the access log, for the person and their lab admins.
    actions = [e['action'] for e in module.labs.access_log()]
    assert 'connected Trellis Cam' in actions


def test_refusing_a_pairing(portal):
    _, client_for, _ = portal
    program, person = client_for(), client_for()
    started = start(program).get_json()
    sign_in(person, 'alice', 'alice-password')
    assert person.post(f"/api/addons/pairings/{started['code']}", json={'connect': False}).status_code == 200
    r = poll(program, started['pairing'])
    assert r.status_code == 403 and 'token' not in r.get_json()


def test_a_pairing_expires(portal, monkeypatch):
    module, client_for, _ = portal
    program = client_for()
    started = start(program).get_json()
    later = module.addons.time.time() + module.addons.PAIRING_SECONDS + 1
    monkeypatch.setattr(module.addons.time, 'time', lambda: later)
    assert poll(program, started['pairing']).status_code in (404, 410)


def test_connecting_needs_a_sign_in_and_json(portal):
    _, client_for, _ = portal
    program, stranger = client_for(), client_for()
    started = start(program).get_json()
    assert stranger.get(f"/api/addons/pairings/{started['code']}").status_code == 401
    assert stranger.post(f"/api/addons/pairings/{started['code']}", json={'connect': True}).status_code == 401
    sign_in(stranger, 'alice', 'alice-password')
    # A form post (what another site could forge) is not JSON, and is refused.
    assert stranger.post(f"/api/addons/pairings/{started['code']}", data={'connect': 'true'}).status_code == 400
    assert stranger.get('/api/addons/pairings/AAAA-AAAA').status_code == 404


def test_only_listed_addons_that_are_on_can_pair(portal, tmp_path, monkeypatch):
    _, client_for, _ = portal
    import addons
    catalogue = tmp_path / 'addons.json'
    catalogue.write_text(json.dumps({'addons': [{'id': 'later', 'name': 'Later', 'scopes': ['notebook:append'],
                                                 'status': 'coming'}]}))
    real = addons.CATALOGUE_FILE
    monkeypatch.setattr(addons, 'CATALOGUE_FILE', catalogue)
    assert start(client_for(), addon='nonsense').status_code == 404
    assert start(client_for(), addon='later').status_code == 404           # listed, but coming
    monkeypatch.setattr(addons, 'CATALOGUE_FILE', real)
    assert start(client_for(), addon='zotero').status_code == 201
    assert start(client_for(), device='  ').status_code == 400
    assert client_for().post('/api/addons/pair/start', data={'addon': 'trellis-cam'}).status_code == 400


def test_the_connect_page_asks_to_sign_in_first(portal):
    _, client_for, _ = portal
    r = client_for().get('/addons/connect?code=ABCD-EFGH')
    assert r.status_code == 302 and r.headers['Location'].startswith('/account/login?next=/account/addons/connect')


# ---------------------------------------------------------------------------
# What a token may do
# ---------------------------------------------------------------------------

def test_a_token_names_its_person_and_addon_for_its_own_paths(portal):
    module, client_for, _ = portal
    body, _ = connected(portal)
    client = client_for()
    r = check(client, body['token'])
    assert r.status_code == 200
    assert r.headers['X-Suite-User'] == 'alice' and r.headers['X-Suite-Addon'] == 'trellis-cam'
    assert check(client, body['token'], '/notebook/api/addons/targets', 'GET').status_code == 200
    assert check(client, body['token'], '/notebook/api/addons/targets?q=x', 'GET').status_code == 200


@pytest.mark.parametrize('path,method', [
    ('/notebook/api/addons/entries', 'GET'),          # right path, wrong method
    ('/notebook/api/addons/targets', 'POST'),
    ('/notebook/api/notes', 'POST'),                  # the rest of the notebook
    ('/notebook/api/me', 'GET'),
    ('/notebook/api/addons/../notes', 'POST'),        # tricks with the path
    ('/notebook/api/addons/%2e%2e/notes', 'POST'),
    ('/notebook//api/addons/entries', 'POST'),
    ('/notebook/api/addons/entries/', 'POST'),
    ('/parts', 'GET'),                                # another tool
    ('/health', 'GET'),                               # even a public path: a token is never a sign-in
    ('/account/api/addons', 'GET'),
])
def test_a_token_opens_nothing_else(portal, path, method):
    _, client_for, _ = portal
    body, _ = connected(portal)
    assert check(client_for(), body['token'], path, method).status_code == 401


def test_a_token_needs_the_method_from_the_proxy(portal):
    _, client_for, _ = portal
    body, _ = connected(portal)
    r = client_for().get('/api/check', headers={'X-Original-URI': APPEND, 'Authorization': f"Bearer {body['token']}"})
    assert r.status_code == 401


def test_a_made_up_token_is_refused(portal):
    _, client_for, _ = portal
    connected(portal)
    assert check(client_for(), 'trl_' + 'x' * 43).status_code == 401
    assert check(client_for(), 'nonsense').status_code == 401


def test_a_token_wins_over_a_session_cookie(portal):
    """A request with a token is the add-on's, even from a browser that is signed in."""
    _, client_for, _ = portal
    _, person = connected(portal)
    assert check(person, 'trl_bad', '/parts', 'GET').status_code == 401


def test_a_refused_token_is_told_to_reconnect(portal):
    _, client_for, _ = portal
    r = client_for().post('/api/signin', headers={'X-Original-URI': APPEND, 'Authorization': 'Bearer trl_x'})
    assert r.status_code == 401 and r.get_json()['reconnect'] is True


def test_disconnecting_stops_the_token(portal):
    module, client_for, _ = portal
    body, person = connected(portal)
    listed = person.get('/api/addons').get_json()
    assert [d['device'] for d in listed['devices']] == ['Lab Mac']
    assert check(client_for(), body['token']).status_code == 200
    # Someone else cannot disconnect it.
    other = client_for()
    sign_in(other, 'bob', 'bob-password')
    assert other.delete(f"/api/addons/devices/{body['device_id']}").status_code == 404
    assert person.delete(f"/api/addons/devices/{body['device_id']}").status_code == 200
    assert check(client_for(), body['token']).status_code == 401
    assert person.get('/api/addons').get_json()['devices'] == []


def test_a_new_password_stops_the_token(portal):
    _, client_for, _ = portal
    body, person = connected(portal)
    assert person.post('/api/account/password', json={'current': 'alice-password', 'new': 'a-new-password'}).status_code == 200
    assert check(client_for(), body['token']).status_code == 401


def test_archiving_or_removing_the_account_stops_the_token(portal):
    module, client_for, _ = portal
    body, _ = connected(portal)
    module.labs.archive('alice', 'boss')
    assert check(client_for(), body['token']).status_code == 401
    module.labs.restore('alice')
    assert check(client_for(), body['token']).status_code == 200

    body, _ = connected(portal, 'bob', 'bob-password')
    admin = client_for()
    sign_in(admin, 'boss', 'boss-password')
    assert admin.delete('/api/admin/users/bob').status_code == 200
    assert check(client_for(), body['token']).status_code == 401
    with module.labs.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM addon_tokens WHERE username = 'bob'").fetchone()[0] == 0


def test_an_administrator_turns_an_addon_off_and_on(portal):
    module, client_for, _ = portal
    body, person = connected(portal)
    admin = client_for()
    sign_in(admin, 'boss', 'boss-password')
    assert person.put('/api/admin/addons/trellis-cam', json={'enabled': False}).status_code == 403
    assert admin.put('/api/admin/addons/trellis-cam', json={'enabled': False}).status_code == 200
    # Off: its tokens stop, it cannot pair, and only administrators see it listed.
    assert check(client_for(), body['token']).status_code == 401
    assert start(client_for()).status_code == 404
    # Its card stays for alice, whose computer uses it, marked off; someone else no longer sees it.
    assert [a['enabled'] for a in person.get('/api/addons').get_json()['addons'] if a['id'] == 'trellis-cam'] == [False]
    bob = client_for()
    sign_in(bob, 'bob', 'bob-password')
    assert 'trellis-cam' not in [a['id'] for a in bob.get('/api/addons').get_json()['addons']]
    # The program is told why, and that connecting again is not needed.
    said = client_for().get('/api/signin', headers={'Authorization': f"Bearer {body['token']}"})
    assert said.status_code == 401 and said.get_json()['reconnect'] is False
    assert 'turned off for this lab' in said.get_json()['error']
    assert [a['enabled'] for a in admin.get('/api/addons').get_json()['addons'] if a['id'] == 'trellis-cam'] == [False]
    assert admin.put('/api/admin/addons/trellis-cam', json={'enabled': True}).status_code == 200
    assert check(client_for(), body['token']).status_code == 200
    assert admin.put('/api/admin/addons/nonsense', json={'enabled': True}).status_code == 404


def test_tools_can_read_the_addons_names(portal):
    module, _, _ = portal
    with module.labs.connect() as conn:
        rows = {r['id']: r['name'] for r in conn.execute('SELECT id, name FROM addons')}
    assert rows['trellis-cam'] == 'Trellis Cam'


def test_connecting_the_same_computer_again_replaces_it(portal):
    """Reinstalling the program and connecting again lists the computer once, and the old token stops."""
    _, client_for, _ = portal
    first, person = connected(portal)
    second, _ = connected(portal)
    assert [d['device'] for d in person.get('/api/addons').get_json()['devices']] == ['Lab Mac']
    assert check(client_for(), first['token']).status_code == 401
    assert check(client_for(), second['token']).status_code == 200


# ---------------------------------------------------------------------------
# A plugin the suite hands out (Zotero)
# ---------------------------------------------------------------------------

def test_the_zotero_plugin_is_offered_to_signed_in_people_as_an_xpi(portal):
    _, client_for, _ = portal
    anyone = client_for()
    r = anyone.get('/addons/zotero/download')
    assert r.status_code == 302 and '/account/login?next=/account/addons/zotero/download' in r.headers['Location']
    person = client_for()
    sign_in(person, 'alice', 'alice-password')
    listed = {a['id']: a for a in person.get('/api/addons').get_json()['addons']}
    assert listed['zotero']['status'] == 'available' and listed['zotero']['download'] == 'addons/zotero/download'
    assert len(listed['zotero']['install']) == 3
    assert listed['trellis-cam']['download'] is None                     # a program of its own, not a plugin
    r = person.get('/addons/zotero/download')
    assert r.status_code == 200 and r.mimetype == 'application/octet-stream'
    assert 'trellis-zotero-' in r.headers['Content-Disposition'] and '.xpi' in r.headers['Content-Disposition']
    names = zipfile.ZipFile(io.BytesIO(r.data)).namelist()
    assert {'manifest.json', 'bootstrap.js', 'lib.js', 'trellis.js', 'pane.xhtml', 'pane.js', 'icon.svg',
            'locale/en-US/trellis-zotero.ftl'} <= set(names)
    assert 'updates.json' not in names
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(r.data)).read('manifest.json'))
    assert manifest['applications']['zotero']['id'] == 'trellis-zotero@gardiner-lab.github.io'
    assert person.get('/addons/zotero/download').data == r.data          # the same plugin packs the same
    for other in ('trellis-cam', 'nonsense', '..', 'ZOTERO'):
        assert person.get(f'/addons/{other}/download').status_code == 404


def test_signing_in_returns_to_the_plugin_or_the_code_being_confirmed(portal):
    module, client_for, _ = portal
    assert module.safe_next('/account/addons/zotero/download') == '/account/addons/zotero/download'
    assert module.safe_next('/account/addons/connect?code=KX4Q-7MZP') == '/account/addons/connect?code=KX4Q-7MZP'
    assert module.safe_next('/account/addons/../api/users') == module.HOME
    assert module.safe_next('/account/api/addons') == module.HOME
    assert module.safe_next('//evil.example/account/addons/x') == module.HOME


def test_a_mistyped_or_unknown_plugin_download_answers_in_words(portal):
    _, client_for, _ = portal
    person = client_for()
    sign_in(person, 'alice', 'alice-password')
    r = person.get('/addons/nonsense/download')
    assert r.status_code == 404 and r.mimetype == 'text/plain' and 'no plugin' in r.get_data(as_text=True)


def test_a_plugin_is_not_offered_when_the_lab_has_turned_its_addon_off(portal):
    _, client_for, _ = portal
    boss = client_for()
    sign_in(boss, 'boss', 'boss-password')
    assert boss.put('/api/admin/addons/zotero', json={'enabled': False}).status_code == 200
    assert boss.get('/addons/zotero/download').status_code == 404


def test_a_computer_of_an_addon_no_longer_in_the_catalogue_is_shown_by_its_name(portal):
    module, client_for, _ = portal
    body, person = connected(portal)
    with module.labs.connect() as conn:
        conn.execute("INSERT INTO addons (id, name, glyph, enabled) VALUES ('old-scope', 'Old Scope Reader', NULL, 1)")
        conn.execute("UPDATE addon_tokens SET addon_id = 'old-scope'")
    [device] = person.get('/api/addons').get_json()['devices']
    assert device['addon_name'] == 'Old Scope Reader'
