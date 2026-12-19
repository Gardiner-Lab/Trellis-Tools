"""Add-ons through the proxy: what the sign-in check is told about a request with a token (portal/addons.py)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONF = (ROOT / 'nginx' / 'default.conf').read_text(encoding='utf-8')


def _block(start):
    m = re.search(re.escape(start) + r' \{(.*?)\n    \}', CONF, re.S)
    assert m, start
    return m.group(1)


def test_the_check_is_told_the_method_and_the_token():
    block = _block('location = /_suite_auth')
    assert re.search(r'proxy_set_header\s+X-Original-Method\s+\$request_method;', block)
    assert re.search(r'proxy_set_header\s+Authorization\s+\$http_authorization;', block)
    # Never what the browser says about who is calling.
    for header in ('X-Suite-User', 'X-Suite-Session', 'X-Suite-Addon'):
        assert re.search(rf'proxy_set_header\s+{header}\s+"";', block), header


def test_the_tools_are_told_which_addon_sent_a_request():
    assert 'auth_request_set $suite_addon $upstream_http_x_suite_addon;' in CONF
    # Set for every tool (an empty value drops whatever the browser sent), and again where a block sets its own headers.
    assert re.search(r'^proxy_set_header\s+X-Suite-Addon\s+\$suite_addon;', CONF, re.M)
    assert re.search(r'proxy_set_header\s+X-Suite-Addon\s+\$suite_addon;', _block('location /terminal/'))


def test_pairing_is_limited_like_signing_in():
    m = re.search(r'location ~ (\S+) \{\n(.*?)\n    \}', CONF[CONF.index('# And pairing an add-on'):], re.S)
    pattern, block = re.compile(m.group(1)), m.group(2)
    assert 'limit_req zone=suite_signin' in block
    for path in ('/account/login', '/account/api/register', '/account/api/addons/pair/start',
                 '/account/api/addons/pairings/KX4Q-7MZP'):
        assert pattern.match(path), path
    for path in ('/account/api/addons/pair/poll', '/account/api/addons', '/account/api/addons/pairings/a/b'):
        assert not pattern.match(path), path
