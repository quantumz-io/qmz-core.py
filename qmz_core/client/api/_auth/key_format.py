"""Format of the API keys of the QMZ API.

A key is ``qmz_sk_`` followed by 43 base62 characters and a 6 character
checksum. The checksum is the CRC-32 of everything before it. It is written
as 6 base62 digits. A key issued before this format is a UUID and is called a
legacy key.
"""

# Copyright 2025-2026 QUANTUMZ.IO sp. z o.o.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

import re
import zlib

KEY_PREFIX = 'qmz_sk_'
"""Leading characters of every API key of the current format."""

_ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
_CHECKSUM_LENGTH = 6
_KEY_PATTERN = re.compile(rf'{KEY_PREFIX}[0-9A-Za-z]{{49}}')


def _compute_checksum(body: str) -> str:
    number = zlib.crc32(body.encode('ascii'))
    digits = []
    for _ in range(_CHECKSUM_LENGTH):
        number, remainder = divmod(number, 62)
        digits.append(_ALPHABET[remainder])
    return ''.join(reversed(digits))


def has_key_prefix(token: str) -> bool:
    """Whether ``token`` starts with the prefix of the current API key format."""
    return token.startswith(KEY_PREFIX)


def check_api_key(token: str) -> str:
    """Return ``token`` unless it is a damaged API key of the current format.

    A token without the ``qmz_sk_`` prefix is returned unchanged. It is a legacy
    key or another credential, and only the API can judge it.

    Raises:
        ValueError: ``token`` starts with ``qmz_sk_`` and has the wrong length,
            a character outside the base62 alphabet or a checksum that does not
            match. The message never contains the token.

    """
    if not has_key_prefix(token):
        return token
    body, checksum = token[:-_CHECKSUM_LENGTH], token[-_CHECKSUM_LENGTH:]
    if not _KEY_PATTERN.fullmatch(token) or _compute_checksum(body) != checksum:
        msg = (
            'The API key is damaged. Its length, characters or checksum do '
            'not match the key format. Copy the whole key again.'
        )
        raise ValueError(msg)
    return token
