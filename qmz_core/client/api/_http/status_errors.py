"""Errors of the responses with a status other than 2xx."""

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
from http import HTTPStatus

from qmz_core.errors import (
    APIStatusError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)

if t.TYPE_CHECKING:
    import httpx


_STATUS_ERRORS: dict[int, type[APIStatusError]] = {
    HTTPStatus.BAD_REQUEST: BadRequestError,
    HTTPStatus.UNAUTHORIZED: AuthenticationError,
    HTTPStatus.FORBIDDEN: PermissionDeniedError,
    HTTPStatus.NOT_FOUND: NotFoundError,
    HTTPStatus.CONFLICT: ConflictError,
    HTTPStatus.UNPROCESSABLE_ENTITY: UnprocessableEntityError,
    HTTPStatus.TOO_MANY_REQUESTS: RateLimitError,
}


def _read_error_message(response: httpx.Response) -> str:
    """Read the body of ``response`` and return the message it carries.

    The message is the ``message`` entry of a JSON object body, or else the
    body as text, or else the reason phrase when the body is empty.
    """
    response.read()
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and isinstance(body.get('message'), str):
        return body['message']
    return response.text or response.reason_phrase


def build_status_error(
    response: httpx.Response, message: str | None = None,
) -> APIStatusError:
    """Return the error that matches the status of ``response``.

    Args:
        response: A response with an error status. A streamed body is read.
        message: Text that replaces the message of the body.

    """
    if message is None:
        message = _read_error_message(response)
    status = response.status_code
    if status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        error_class = InternalServerError
    else:
        error_class = _STATUS_ERRORS.get(status, APIStatusError)
    return error_class(message, response=response)


def raise_for_status(response: httpx.Response) -> httpx.Response:
    """Return ``response`` when it has a 2xx status.

    Raises:
        APIStatusError: The response has another status. An unfollowed
            redirect counts. The subclass matches the status.

    """
    if not response.is_success:
        raise build_status_error(response)
    return response
