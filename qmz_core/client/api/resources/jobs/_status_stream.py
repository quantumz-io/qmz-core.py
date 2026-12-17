"""WebSocket stream of the status messages of a job."""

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

import logging
import ssl
import time
import typing as t
from http import HTTPStatus

from websockets.exceptions import ConnectionClosed, InvalidMessage

from qmz_core.errors import APIStatusError

if t.TYPE_CHECKING:
    from websockets.sync.client import ClientConnection

    from qmz_core.client.api._http import APIClient

_logger = logging.getLogger(__name__)

_RECONNECT_INITIAL_DELAY = 1.0
_RECONNECT_MAX_DELAY = 30.0


def _is_transient(err: Exception) -> bool:
    """Whether reopening the status socket may succeed after ``err``.

    A handshake rejected with a 5xx or 429 status is retried. A handshake
    rejected with any other status is final. A TLS error is final unless the
    connection closed during the TLS exchange. A certificate or protocol
    mismatch fails again on every attempt. Every other error is retried.
    """
    if isinstance(err, APIStatusError):
        status = err.status_code
        return (
            status >= HTTPStatus.INTERNAL_SERVER_ERROR
            or status == HTTPStatus.TOO_MANY_REQUESTS
        )
    if isinstance(err, ssl.SSLError):
        return isinstance(err, (ssl.SSLEOFError, ssl.SSLZeroReturnError))
    return True


def _receive_messages(
    ws: ClientConnection, deadline: float | None,
) -> t.Generator[bytes, None, None]:
    """Yield the raw messages of ``ws`` until ``deadline`` passes.

    ``deadline`` is a `time.monotonic` value. None waits without limit. Errors
    of the connection propagate.
    """
    while True:
        remaining = None if deadline is None else deadline - time.monotonic()
        if remaining is not None and remaining <= 0:
            return
        try:
            message = ws.recv(remaining, decode=False)
        except TimeoutError:
            return
        yield message


def stream_status_messages(
    http: APIClient,
    job_id: str,
    timeout: float | None,
    reconnect_timeout: float | None,
) -> t.Generator[bytes, None, None]:
    """Yield the raw status messages of a job and reopen the socket when it drops.

    The connection counts as down from the last received message. An API that
    accepts the socket and closes it without sending anything therefore still
    exhausts ``reconnect_timeout``. An error that `_is_transient` calls final is
    raised as it is.

    Raises:
        TimeoutError: The deadline set by ``timeout`` passed.
        ConnectionError: The connection stayed down for
            ``reconnect_timeout`` seconds.
        APIStatusError: The API rejected the handshake with a status other
            than 5xx or 429.
        ssl.SSLError: The TLS exchange failed for a reason other than a
            closed connection.

    """
    start = time.monotonic()
    deadline = None if timeout is None else start + timeout
    last_message = start
    delay = _RECONNECT_INITIAL_DELAY
    while True:
        try:
            with http.open_websocket(f'jobs/{job_id}/status-updates') as ws:
                for message in _receive_messages(ws, deadline):
                    last_message = time.monotonic()
                    delay = _RECONNECT_INITIAL_DELAY
                    yield message
        except (ConnectionClosed, InvalidMessage, APIStatusError, OSError) as err:
            if not _is_transient(err):
                raise
            down_for = time.monotonic() - last_message
            if reconnect_timeout is not None and down_for >= reconnect_timeout:
                msg = (
                    f'Lost the status connection for Job {job_id} and could not '
                    f'reconnect within {reconnect_timeout} seconds. The job may '
                    f'still be running. Resume with '
                    f'client.jobs.retrieve({job_id!r}).wait().'
                )
                raise ConnectionError(msg) from err
            sleep_seconds = delay
            if deadline is not None:
                sleep_seconds = min(
                    sleep_seconds, max(deadline - time.monotonic(), 0),
                )
            _logger.warning(
                'Status connection for Job %s failed with %s. '
                'Reconnecting in %.1f s.',
                job_id, err, sleep_seconds,
            )
            time.sleep(sleep_seconds)
            delay = min(delay * 2, _RECONNECT_MAX_DELAY)
            if deadline is None or time.monotonic() < deadline:
                continue
        msg = f'Job {job_id} did not end within {timeout} seconds.'
        raise TimeoutError(msg)
