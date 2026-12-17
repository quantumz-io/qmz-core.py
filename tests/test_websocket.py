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

"""Atomic tests for qmz_core.client.api._http.transport.websocket."""

import logging

import pytest

from qmz_core.client.api._http.transport import websocket


@pytest.fixture
def connect_calls(monkeypatch):
    calls = []

    def fake_connect(url, **kwargs):
        calls.append(kwargs)
        kwargs['logger'].debug('> %s: %s', 'Authorization', 'Bearer secret')
        kwargs['logger'].debug('> %s: %s', 'X-Trace', 'trace-1')
        return 'connection'

    monkeypatch.setattr(websocket, 'connect', fake_connect)
    return calls


def _connect(**headers):
    return websocket.connect_with_credential(
        'wss://api.test/ws',
        ssl_context=None,
        open_timeout=10,
        **headers,
    )


def test_handshake_carries_credential_and_additional_headers(connect_calls):
    assert _connect(
        credential={'Authorization': 'Bearer secret'},
        additional_headers={'X-Trace': 'trace-1'},
    ) == 'connection'
    (kwargs,) = connect_calls
    assert kwargs['additional_headers'] == {
        'Authorization': 'Bearer secret', 'X-Trace': 'trace-1',
    }


def test_logs_hide_every_credential_value_only(connect_calls, caplog):
    with caplog.at_level(logging.DEBUG, logger='websockets.client'):
        _connect(
            credential={'Authorization': 'Bearer secret'},
            additional_headers={'X-Trace': 'trace-1'},
        )
    text = caplog.text
    assert 'Bearer secret' not in text
    assert '[credential]' in text
    assert 'trace-1' in text


def test_header_in_both_raises(connect_calls):
    with pytest.raises(ValueError, match='authorization'):
        _connect(
            credential={'Authorization': 'Bearer secret'},
            additional_headers={'authorization': 'Bearer other'},
        )
    assert not connect_calls
