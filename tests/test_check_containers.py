"""
check.sh looks inside each container, and checks a university certificate by its own name.

A container whose files were removed from under it (Docker's storage moved or
remounted while it ran) still answers its health route from what it had already
loaded, so check.sh passed. It now asks each container of this install to list
its own /usr/bin.

With a university certificate (certs/.provided) https://localhost can never
pass, since the certificate names the server; check.sh now uses that name,
still connecting to this machine.

check.sh is copied into a scratch install with stand-in `docker` and `curl`
commands on PATH, and run.

    python -m pytest tests/
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECK_SH = REPO_ROOT / 'scripts' / 'check.sh'

BASH = shutil.which('bash')
pytestmark = pytest.mark.skipif(BASH is None, reason='needs bash')

# Containers: name, state, files in /usr/bin. Only this project's are listed.
FAKE_DOCKER = r'''#!/usr/bin/env bash
case "$1" in
  ps)
    [[ "$*" == *"label=com.docker.compose.project=gardiner-lab-suite"* ]] || exit 0
    cat "$FAKE_DIR/containers" ;;
  exec)
    [[ "$3 $4 $5" == "ls -A /usr/bin" ]] || exit 2
    n="$(sed -n "s/^$2 [a-z]* //p" "$FAKE_DIR/files")"
    for ((i = 0; i < ${n:-0}; i++)); do echo "bin$i"; done ;;
  inspect)
    echo healthy ;;
esac
'''

# Every request fails; the arguments are kept to see where check.sh went.
FAKE_CURL = r'''#!/usr/bin/env bash
[[ "$1" == --version ]] && { echo "curl 8 OpenSSL"; exit 0; }
printf '%s\n' "$*" >> "$FAKE_DIR/curl.log"
printf '000'
'''


def scratch_install(tmp_path, containers, env='SUITE_PORT=443\n'):
    root = tmp_path / 'suite'
    (root / 'scripts').mkdir(parents=True)
    shutil.copy(CHECK_SH, root / 'scripts' / 'check.sh')
    (root / 'docker-compose.yml').write_text(
        'name: gardiner-lab-suite\nservices: {}\n', encoding='utf-8')
    (root / '.env').write_text(env, encoding='utf-8')
    fake = tmp_path / 'fake'
    (fake / 'bin').mkdir(parents=True)
    for name, body in (('docker', FAKE_DOCKER), ('curl', FAKE_CURL)):
        path = fake / 'bin' / name
        path.write_text(body, encoding='utf-8', newline='\n')
        path.chmod(0o755)
    (fake / 'containers').write_text(
        ''.join(f'{n} {s}\n' for n, s, _ in containers), encoding='utf-8', newline='\n')
    (fake / 'files').write_text(
        ''.join(f'{n} {s} {f}\n' for n, s, f in containers), encoding='utf-8', newline='\n')
    return root, fake


def run_check(root, fake, base=None):
    env = dict(os.environ, FAKE_DIR=str(fake).replace('\\', '/'))
    env['PATH'] = str(fake / 'bin') + os.pathsep + env['PATH']
    env.pop('BASE', None)
    env.pop('SUITE_PORT', None)
    if base:
        env['BASE'] = base
    done = subprocess.run([BASH, str(root / 'scripts' / 'check.sh')], env=env,
                          capture_output=True, text=True, timeout=120)
    return done.returncode, done.stdout + done.stderr


def line(output, name):
    found = [l for l in output.splitlines() if f' {name} ' in l]
    assert found, f'no line for {name} in:\n{output}'
    return found[0]


def test_container_without_its_files_fails(tmp_path):
    root, fake = scratch_install(tmp_path, [
        ('lab-portal', 'running', 52),
        ('lab-genome', 'running', 0),
        ('lab-genome-worker', 'exited', 0),
        ('lab-converter', 'running', 40),
    ])
    code, out = run_check(root, fake)
    assert code != 0
    assert 'ok' in line(out, 'lab-portal')
    assert 'FAIL' in line(out, 'lab-genome') and 'files are gone' in line(out, 'lab-genome')
    assert 'not running (exited)' in line(out, 'lab-genome-worker')
    assert '--force-recreate' in out


def test_healthy_containers_pass_this_section(tmp_path):
    root, fake = scratch_install(tmp_path, [
        ('lab-portal', 'running', 52),
        ('lab-genome', 'running', 300),
    ])
    _, out = run_check(root, fake)
    assert 'ok' in line(out, 'lab-portal') and 'ok' in line(out, 'lab-genome')
    assert 'files are gone' not in out and '--force-recreate' not in out


def test_university_certificate_is_checked_by_its_name(tmp_path):
    if shutil.which('openssl') is None:
        pytest.skip('needs openssl')
    root, fake = scratch_install(tmp_path, [('lab-portal', 'running', 52)])
    certs = root / 'certs'
    certs.mkdir()
    (certs / '.provided').write_text('', encoding='utf-8')
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                    '-subj', '/CN=trellis.example.org',
                    '-addext', 'subjectAltName=DNS:trellis.example.org',
                    '-keyout', str(certs / 'suite.key'), '-out', str(certs / 'suite.crt')],
                   check=True, capture_output=True)
    _, out = run_check(root, fake)
    assert out.splitlines()[0] == 'Checking https://trellis.example.org'
    log = (fake / 'curl.log').read_text(encoding='utf-8')
    assert '--resolve trellis.example.org:443:127.0.0.1' in log
    assert 'localhost' not in log


def test_base_given_is_kept(tmp_path):
    root, fake = scratch_install(tmp_path, [('lab-portal', 'running', 52)])
    (root / 'certs').mkdir()
    (root / 'certs' / '.provided').write_text('', encoding='utf-8')
    _, out = run_check(root, fake, base='https://other.example.org')
    assert out.splitlines()[0] == 'Checking https://other.example.org'
    assert '--resolve' not in (fake / 'curl.log').read_text(encoding='utf-8')
