"""
An update keeps the port the suite is already served on.

install.sh learns the port from --port, then from an old standalone MoClo's
published port, then falls back. The fallback used to be a bare 8080, and
`force_env SUITE_PORT` writes whatever it settled on into .env — so updating a
suite served on 443 moved it to 8080 and the site stopped answering. An
existing .env is now read first.

The real lines are lifted out of install.sh and run, rather than matched as
text, so this fails if the resolution changes rather than if it is reworded.

    python -m pytest tests/
"""

import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALL_SH = REPO_ROOT / 'install.sh'

START = '# --- settings ---'
END = 'case "$PORT" in'


def port_resolution() -> str:
    """The lines of install.sh that decide the port, up to the validation."""
    text = INSTALL_SH.read_text(encoding='utf-8')
    start = text.index(START)
    end = text.index(END, start)
    body = text[start:end]
    assert 'SUITE_PORT' in body, 'the port resolution no longer looks at SUITE_PORT'
    return body


def resolve(tmp_path, env_contents=None, port='', old_port=''):
    """Run that snippet with a given .env and inputs; return the port it picks."""
    if env_contents is not None:
        (tmp_path / '.env').write_text(env_contents, encoding='utf-8')
    script = (
        f'PORT="{port}"\nOLD_PORT="{old_port}"\n'
        + port_resolution()
        + '\nprintf "%s" "$PORT"\n'
    )
    done = subprocess.run(['sh', '-c', script], cwd=tmp_path,
                          capture_output=True, text=True, check=True)
    return done.stdout.strip()


def test_an_existing_port_is_kept(tmp_path):
    """The VM is served on 443; an update must not move it."""
    assert resolve(tmp_path, 'SECRET_KEY=x\nSUITE_PORT=443\nBACKUP_DEST=./backups\n') == '443'


def test_an_explicit_port_wins(tmp_path):
    assert resolve(tmp_path, 'SUITE_PORT=443\n', port='8443') == '8443'


def test_a_fresh_install_uses_8080(tmp_path):
    assert resolve(tmp_path, None) == '8080'


def test_an_env_without_a_port_falls_back(tmp_path):
    assert resolve(tmp_path, 'SECRET_KEY=x\n') == '8080'


def test_an_old_moclos_port_is_taken_over(tmp_path):
    """Taking over a standalone MoClo on 5000 keeps people's bookmarks working."""
    assert resolve(tmp_path, None, old_port='5000') == '5000'


def test_a_port_with_stray_whitespace_is_read(tmp_path):
    assert resolve(tmp_path, 'SUITE_PORT=443 \n') == '443'
