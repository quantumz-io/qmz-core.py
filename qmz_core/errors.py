"""Exceptions and warnings of the QMZ client."""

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

import typing as t

if t.TYPE_CHECKING:
    import httpx

__all__ = [
    'APIStatusError',
    'ApiKeyExpiryWarning',
    'AuthenticationError',
    'BadRequestError',
    'ConflictError',
    'InternalServerError',
    'JobCanceledWarning',
    'NotFoundError',
    'PermissionDeniedError',
    'QmzError',
    'RateLimitError',
    'UnprocessableEntityError',
]


class QmzError(Exception):
    """Base class of the errors that the client raises."""


class APIStatusError(QmzError):
    """The server answered with a status other than 2xx.

    Attributes:
        message: The ``message`` entry of a JSON object body. Without that
            entry it is the body as text. An empty body gives the reason
            phrase. The `ConflictError` of an upload request carries a
            message that the client writes.
        response: The error response.
        status_code: The HTTP status of the response.

    """

    def __init__(self, message: str, *, response: httpx.Response) -> None:
        """Create the error of ``response`` with the message of the server."""
        request = response.request
        # The query of a signed storage URL is its credential.
        url = request.url.copy_with(query=None)
        status = response.status_code
        super().__init__(f'{status} for {request.method} {url}: {message}')
        self.message = message
        self.response = response
        self.status_code = response.status_code


class BadRequestError(APIStatusError):
    """The server answered 400."""


class AuthenticationError(APIStatusError):
    """The server answered 401. The credential is missing, invalid or expired."""


class PermissionDeniedError(APIStatusError):
    """The server answered 403. The credential lacks the scope of the request."""


class NotFoundError(APIStatusError):
    """The server answered 404."""


class ConflictError(APIStatusError):
    """The server answered 409."""


class UnprocessableEntityError(APIStatusError):
    """The server answered 422."""


class RateLimitError(APIStatusError):
    """The server answered 429."""


class InternalServerError(APIStatusError):
    """The server answered with a 5xx status."""


class ApiKeyExpiryWarning(UserWarning):
    """The API key that the client sends expires soon or has the legacy format."""


class JobCanceledWarning(UserWarning):
    """A job ended canceled while the client waited for it."""
