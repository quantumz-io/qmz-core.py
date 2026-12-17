"""Warning about an API key that expires soon."""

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

import hashlib
import logging
import typing as t
import warnings
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from qmz_core.client.api._auth.bearer import AUTHORIZATION_HEADER
from qmz_core.errors import ApiKeyExpiryWarning

if t.TYPE_CHECKING:
    import httpx

    from qmz_core.client.api._auth.bearer import BearerAuth
    from qmz_core.client.config import QMZConfig

_logger = logging.getLogger(__name__)

API_KEY_EXPIRES_HEADER = 'Qmz-Api-Key-Expires'
"""Response header that states when the API key of the request expires."""

SUNSET_HEADER = 'Sunset'
"""Response header that the API adds for a legacy API key."""


class ApiKeyExpiryWatcher:
    """Response hook that warns when the API key expires soon.

    The API states the expiry of the key in `API_KEY_EXPIRES_HEADER`. The hook
    issues an `ApiKeyExpiryWarning` and logs the same message at WARNING level.
    It warns once per credential. It warns about every legacy key. It warns
    about other keys within `QMZConfig.api_key_expiry_warning_days` of their
    expiry. Responses from origins other than the API are ignored.
    """

    def __init__(self, auth: BearerAuth, config: QMZConfig) -> None:
        """Create the hook for the credentials that ``auth`` sends.

        The warning window is read from ``config`` at each response.
        """
        self._auth = auth
        self._config = config
        self._warned_credentials: set[str] = set()

    def __call__(self, response: httpx.Response) -> None:
        """Warn when ``response`` states that its API key expires soon.

        Raises:
            ValueError: `API_KEY_EXPIRES_HEADER` does not hold an HTTP date.
                Python 3.9 raises TypeError instead. The error propagates out of
                the request that got the response.

        """
        expires = response.headers.get(API_KEY_EXPIRES_HEADER)
        if expires is None or not self._auth.is_api_origin(response.request.url):
            return
        ends_at = parsedate_to_datetime(expires)
        if ends_at.tzinfo is None:
            # The zone -0000 gives a naive datetime. RFC 5322 defines it as UTC.
            ends_at = ends_at.replace(tzinfo=timezone.utc)
        ends_at = ends_at.astimezone(timezone.utc)
        is_legacy = SUNSET_HEADER in response.headers
        remaining = ends_at - datetime.now(timezone.utc)
        window = timedelta(days=self._config.api_key_expiry_warning_days)
        if not is_legacy and remaining > window:
            return
        authorization = response.request.headers.get(AUTHORIZATION_HEADER, '')
        digest = hashlib.sha256(authorization.encode()).hexdigest()
        if digest in self._warned_credentials:
            return
        self._warned_credentials.add(digest)
        if is_legacy:
            msg = (
                'The API key has the legacy format. Keys of this format expire '
                f'on {ends_at:%Y-%m-%d}. Replace it with '
                '`client.api_keys.rotate_current()`.'
            )
        else:
            msg = (
                f'The API key expires on {ends_at:%Y-%m-%d %H:%M} UTC. '
                'Replace it with `client.api_keys.rotate_current()`.'
            )
        _logger.warning(msg)
        warnings.warn(msg, ApiKeyExpiryWarning, stacklevel=2)
