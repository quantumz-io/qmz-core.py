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

"""Atomic tests for qmz_core.client.api.resources.api_keys."""

import json

import pytest

import qmz_core
from qmz_core import (
    ApiKey,
    AuthenticationError,
    ConflictError,
    PermissionDeniedError,
    use_access_token,
)

DESCRIPTION = {
    'id': 'key-1',
    'userId': 'user-1',
    'apiKey': 'qmz_sk_********AbCd',
    'name': 'ci',
    'scopes': ['jobs:read'],
    'status': 'active',
    'legacy': False,
    'createdAt': '2026-12-15T10:00:00Z',
    'lastUsed': None,
    'expiresAt': '2027-03-15T10:00:00Z',
    'revokedAt': None,
    'replacedById': None,
}
NEW_KEY = 'qmz_sk_A3XrzCDJUDhX55gck72XGVz3GM94pEf96EXuBwYqW2i4Tl9vA'


def test_package_exports_the_type():
    assert qmz_core.ApiKey is ApiKey


class TestRetrieveCurrent:
    def test_describes_the_key_of_the_client(self, client, mock_api):
        mock_api.add('GET', '/api-keys/current', json=DESCRIPTION)
        key = client.api_keys.retrieve_current()
        assert key.id == 'key-1'
        assert key.name == 'ci'
        assert key.hint == 'qmz_sk_********AbCd'
        assert key.scopes == ['jobs:read']
        assert key.status == 'active'
        assert key.legacy is False
        assert key.expires_at.isoformat() == '2027-03-15T10:00:00+00:00'
        assert key.replaced_by_id is None

    def test_refusal_raises(self, client, mock_api):
        mock_api.add(
            'GET', '/api-keys/current',
            json={'message': 'This action requires an API key'}, status_code=403,
        )
        with use_access_token('eyJ.user'), pytest.raises(
            PermissionDeniedError, match='requires an API key',
        ):
            client.api_keys.retrieve_current()


class TestRotateCurrent:
    @pytest.fixture
    def rotation(self, mock_api):
        mock_api.add(
            'POST', '/api-keys/current/rotate',
            json={**DESCRIPTION, 'id': 'key-2', 'apiKey': NEW_KEY},
        )
        mock_api.add('GET', '/jobs', json={'data': []})
        return mock_api

    def test_returns_the_new_key_and_configures_it(self, client, rotation):
        assert client.api_keys.rotate_current() == NEW_KEY
        assert client.config.token == NEW_KEY

        (request,) = rotation.find_requests('POST', '/api-keys/current/rotate')
        assert request.headers['Authorization'] == 'Bearer test-token'
        assert json.loads(request.content) == {'overlapSeconds': 86400}

        client._http.get('jobs')
        jobs_request = rotation.find_requests('GET', '/jobs')[0]
        assert jobs_request.headers['Authorization'] == f'Bearer {NEW_KEY}'

    def test_overlap_is_sent(self, client, rotation):
        client.api_keys.rotate_current(overlap_seconds=0)
        (request,) = rotation.find_requests('POST', '/api-keys/current/rotate')
        assert json.loads(request.content) == {'overlapSeconds': 0}

    def test_new_key_is_only_returned_without_apply(self, client, rotation):
        assert client.api_keys.rotate_current(apply=False) == NEW_KEY
        assert client.config.token == 'test-token'

    def test_refusal_raises_and_keeps_the_configured_key(self, client, mock_api):
        mock_api.add(
            'POST', '/api-keys/current/rotate',
            json={'message': 'The API key was already rotated'}, status_code=409,
        )
        with pytest.raises(ConflictError, match='already rotated'):
            client.api_keys.rotate_current()
        assert client.config.token == 'test-token'


class TestRevokeCurrent:
    def test_revokes_the_key_of_the_client(self, client, mock_api):
        mock_api.add('DELETE', '/api-keys/current', json=None)
        client.api_keys.revoke_current()
        (request,) = mock_api.find_requests('DELETE', '/api-keys/current')
        assert request.headers['Authorization'] == 'Bearer test-token'

    def test_refusal_raises(self, client, mock_api):
        mock_api.add(
            'DELETE', '/api-keys/current',
            json={'message': 'Not authenticated'}, status_code=401,
        )
        with pytest.raises(AuthenticationError, match='Not authenticated'):
            client.api_keys.revoke_current()
