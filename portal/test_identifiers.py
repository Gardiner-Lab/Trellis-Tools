"""
Tests for what the suite accepts as an ORCID iD and a ROR id.

    python -m pytest portal/
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import identifiers  # noqa: E402


@pytest.mark.parametrize('typed, kept', [
    ('0000-0002-1825-0097', '0000-0002-1825-0097'),
    ('https://orcid.org/0000-0002-1825-0097', '0000-0002-1825-0097'),
    ('http://orcid.org/0000-0002-1825-0097/', '0000-0002-1825-0097'),
    ('orcid.org/0000-0002-1825-0097', '0000-0002-1825-0097'),
    ('0000000218250097', '0000-0002-1825-0097'),
    ('  0000 0002 1825 0097 ', '0000-0002-1825-0097'),
    ('0000-0001-5109-3700', '0000-0001-5109-3700'),
    # A check digit of ten is written X, in either case.
    ('0000-0002-1694-233X', '0000-0002-1694-233X'),
    ('https://orcid.org/000000021694233x', '0000-0002-1694-233X'),
])
def test_an_orcid_is_kept_in_one_form(typed, kept):
    assert identifiers.clean_orcid(typed) == kept
    assert identifiers.orcid_url(kept) == f'https://orcid.org/{kept}'


@pytest.mark.parametrize('typed', ['', '   ', None])
def test_no_orcid_is_allowed(typed):
    assert identifiers.clean_orcid(typed) is None and identifiers.orcid_url(None) is None


@pytest.mark.parametrize('typed', [
    '0000-0002-1825-0098',          # a wrong check digit
    '0000-0002-1825-009X',          # X where a 7 belongs
    '0000-0002-1694-2330',          # a digit where the X belongs
    '0000-0002-1852-0097',          # two digits swapped
    '0000-0002-1825-009',           # too short
    '0000-0002-1825-00977',         # too long
    '0000-0002-1825-00X7',          # X anywhere but last
    'X000-0002-1825-0097',
    'alice',
    'https://ror.org/04pp8hn57',    # the other identifier
    'https://example.org/0000-0002-1825-0097',
])
def test_what_is_not_an_orcid_is_refused(typed):
    with pytest.raises(ValueError):
        identifiers.clean_orcid(typed)


@pytest.mark.parametrize('typed, kept', [
    ('https://ror.org/04pp8hn57', 'https://ror.org/04pp8hn57'),
    ('04pp8hn57', 'https://ror.org/04pp8hn57'),
    ('ror.org/04pp8hn57', 'https://ror.org/04pp8hn57'),
    ('http://ror.org/04pp8hn57/', 'https://ror.org/04pp8hn57'),
    ('  04PP8HN57 ', 'https://ror.org/04pp8hn57'),
    ('https://ror.org/02mhbdp94', 'https://ror.org/02mhbdp94'),      # the example in ROR's documentation
])
def test_a_ror_id_is_kept_as_its_address(typed, kept):
    assert identifiers.clean_ror(typed) == kept


@pytest.mark.parametrize('typed', ['', '  ', None])
def test_no_ror_id_is_allowed(typed):
    assert identifiers.clean_ror(typed) is None


@pytest.mark.parametrize('typed', [
    '14pp8hn57',                    # does not start with 0
    '04pp8hn5',                     # too short
    '04pp8hn577',                   # too long
    '04pp8hn5x',                    # the last two are digits
    '04pl8hn57', '04pi8hn57', '04po8hn57', '04pu8hn57',     # letters ROR leaves out
    '04pp8hn58',                    # a wrong checksum
    '04pp8nh57',                    # two characters swapped
    'https://example.org/04pp8hn57',
    'https://ror.org/04pp8hn57?x=1',
    '0000-0002-1825-0097',          # the other identifier
    'Utrecht University',
])
def test_what_is_not_a_ror_id_is_refused(typed):
    with pytest.raises(ValueError):
        identifiers.clean_ror(typed)


def test_the_ror_checksum_is_two_digits():
    # 98 - (n * 100 mod 97) runs from 2 to 98: a single digit gets a 0 in front.
    assert all(len(identifiers.ror_checksum(six)) == 2 for six in ('000000', '4pp8hn', 'zzzzzz', '00000a'))
    assert identifiers.ror_checksum('2mhbdp') == '94'
