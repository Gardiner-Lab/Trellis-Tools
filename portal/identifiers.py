"""
The two identifiers the rest of the world knows the lab's people and
institution by: a person's ORCID iD and an organisation's ROR id.

Exports, repository deposits and sample identifiers name people by ORCID and
institutions by ROR, so the suite records both (labs.py keeps them, in
suite.db). This module only checks what someone typed and puts it in the one
form the suite stores. It looks nothing up: an id that passes here is well
formed, not proven to be that person's or that institution's.
"""

import re
from typing import Optional

ORCID_URL = 'https://orcid.org/'
ROR_URL = 'https://ror.org/'

# What people paste in front of either id: the address, with or without https.
_ADDRESS = re.compile(r'^(?:https?://)?(?:www\.)?(orcid\.org|ror\.org)/', re.IGNORECASE)


def _bare(text: str, site: str) -> str:
    """What was typed without spaces, the site's address in front, or a trailing slash."""
    text = ''.join((text or '').split())
    found = _ADDRESS.match(text)
    if found and found.group(1).lower() == site:
        text = text[found.end():]
    return text.rstrip('/')


# ---------------------------------------------------------------------------
# ORCID iD
# ---------------------------------------------------------------------------

def orcid_check_digit(first_fifteen: str) -> str:
    """The sixteenth character of an ORCID iD: ISO 7064 mod 11-2 over the fifteen digits before it."""
    total = 0
    for digit in first_fifteen:
        total = (total + int(digit)) * 2
    result = (12 - total % 11) % 11
    return 'X' if result == 10 else str(result)


def clean_orcid(text: str) -> Optional[str]:
    """
    An ORCID iD as the suite stores it, 0000-0002-1825-0097: sixteen characters
    in four groups, the last a check digit that may be X. Typed with or without
    https://orcid.org/ in front, spaces or hyphens. None for nothing typed;
    ValueError, with the reason, for anything else that is not one.
    """
    bare = _bare(text, 'orcid.org').replace('-', '').replace('\u2010', '').replace('\u2013', '').upper()
    if not bare:
        return None
    if not re.fullmatch(r'\d{15}[\dX]', bare):
        raise ValueError('An ORCID iD is 16 digits in four groups, as 0000-0002-1825-0097 '
                         '(the last may be X)')
    if orcid_check_digit(bare[:15]) != bare[15]:
        raise ValueError('That ORCID iD has a typing mistake in it: its last character does not '
                         'fit the others. Copy it from your ORCID page')
    return '-'.join(bare[i:i + 4] for i in range(0, 16, 4))


def orcid_url(orcid: Optional[str]) -> Optional[str]:
    return f'{ORCID_URL}{orcid}' if orcid else None


# ---------------------------------------------------------------------------
# ROR id
# ---------------------------------------------------------------------------

# ROR's alphabet: Crockford's base 32, which leaves out i, l, o and u.
_ROR_ALPHABET = '0123456789abcdefghjkmnpqrstvwxyz'
_ROR_SHAPE = re.compile(rf'0[{_ROR_ALPHABET}]{{6}}\d\d')


def ror_checksum(six: str) -> str:
    """
    The two digits that end a ROR id, from the six characters after its leading
    0: those read as a base-32 number n, then 98 - (n * 100 mod 97), in two
    digits (ISO 7064 mod 97-10). As in ROR's own generator, which its
    documentation of the identifier links to (ror-community/ror-api,
    rorapi/management/commands/generaterorid.py).
    """
    n = 0
    for char in six:
        n = n * 32 + _ROR_ALPHABET.index(char)
    return str(98 - (n * 100) % 97).zfill(2)


def clean_ror(text: str) -> Optional[str]:
    """
    A ROR id as the suite stores it, the whole address https://ror.org/04pp8hn57.
    Typed as that, as ror.org/04pp8hn57 or as the nine characters alone, in
    either case. None for nothing typed; ValueError, with the reason, for
    anything else that is not one.
    """
    bare = _bare(text, 'ror.org').lower()
    if not bare:
        return None
    if not _ROR_SHAPE.fullmatch(bare):
        raise ValueError('A ROR id is 9 characters starting with 0 and ending in two digits, as '
                         'https://ror.org/04pp8hn57 (it has no i, l, o or u)')
    if ror_checksum(bare[1:7]) != bare[7:]:
        raise ValueError('That ROR id has a typing mistake in it: its last two digits do not fit '
                         'the others. Copy it from the institution\u2019s page at ror.org')
    return f'{ROR_URL}{bare}'
