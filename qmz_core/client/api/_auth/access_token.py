"""Access token of the current thread or task."""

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
from contextlib import contextmanager
from contextvars import ContextVar

_context_access_token: ContextVar[t.Optional[str]] = ContextVar(
    'qmz_access_token', default=None,
)


def get_context_access_token() -> t.Optional[str]:
    """Return the access token that `use_access_token` set, or None."""
    return _context_access_token.get()


@contextmanager
def use_access_token(token: str) -> t.Iterator[None]:
    """Authenticate the API calls made in this context with ``token``.

    The token replaces the configured API key of every client in the current
    thread or task. A server that acts for several users can therefore share
    one client. A worker thread sees the token when it is started with the
    context copied. ``asyncio.to_thread`` and ``anyio.to_thread.run_sync`` copy
    the context.

    Args:
        token: Access token of the user.

    Raises:
        ValueError: ``token`` is not a string or is empty.

    Example:
        >>> with use_access_token(access_token):
        ...     job = client.jobs.retrieve(job_id)

    """
    if not isinstance(token, str) or not token:
        msg = 'access token must be a non-empty string'
        raise ValueError(msg)
    reset_token = _context_access_token.set(token)
    try:
        yield
    finally:
        _context_access_token.reset(reset_token)
