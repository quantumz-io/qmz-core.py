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

"""Atomic tests for qmz_core.client.api._auth and the token check of the config."""

import logging
import threading
import typing as t
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from qmz_core import (
    ApiKeyExpiryWarning,
    APIStatusError,
    AuthenticationError,
    Qmz,
)
from qmz_core.client.api._auth import (
    KEY_PREFIX,
    BearerAuth,
    check_api_key,
    use_access_token,
)
from qmz_core.client.api._auth.expiry import (
    API_KEY_EXPIRES_HEADER,
    ApiKeyExpiryWatcher,
)
from qmz_core.client.api._auth.key_format import _compute_checksum
from qmz_core.client.config import QMZConfig, load_config

AUTHORIZATION = 'Authorization'

BODY = KEY_PREFIX + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0U1v'
KEY = BODY + _compute_checksum(BODY)
LEGACY_KEY = '12345678-90ab-cdef-1234-567890abcdef'
TOKEN = 'test-token'
OTHER_TOKEN = 'other-token'
BEARER = f'Bearer {TOKEN}'


def _get_sent_authorization(
    mock_api, path: str, method: str = 'GET',
) -> t.Optional[str]:
    """Return the Authorization header of the first request to ``path``."""
    return mock_api.find_requests(method, path)[0].headers.get(AUTHORIZATION)


def _make_client(mock_api, **options) -> Qmz:
    options.setdefault('token', TOKEN)
    options.setdefault('url', 'https://api.test')
    return Qmz(transport=httpx.MockTransport(mock_api), **options)


class TestCheckApiKey:
    def test_whole_key_is_returned(self):
        assert check_api_key(KEY) == KEY

    def test_key_matches_the_format_of_the_api(self):
        # A key in the format the QMZ API issues.
        issued = 'qmz_sk_A3XrzCDJUDhX55gck72XGVz3GM94pEf96EXuBwYqW2i4Tl9vA'
        assert check_api_key(issued) == issued

    @pytest.mark.parametrize(
        'token', ['', LEGACY_KEY, 'eyJ.header.payload', 'test-token'],
    )
    def test_other_tokens_are_returned_unchanged(self, token):
        assert check_api_key(token) == token

    @pytest.mark.parametrize(
        'damaged',
        [
            KEY[:-1],
            KEY + '0',
            KEY[:-1] + ('0' if KEY[-1] != '0' else '1'),
            KEY[:10] + ('0' if KEY[10] != '0' else '1') + KEY[11:],
            KEY + '\n',
            KEY[:20] + '-' + KEY[21:],
            KEY_PREFIX,
        ],
        ids=[
            'truncated', 'extended', 'checksum', 'body', 'newline',
            'foreign-char', 'prefix-only',
        ],
    )
    def test_damaged_key_is_refused_without_showing_it(self, damaged):
        with pytest.raises(ValueError, match='The API key is damaged') as refused:
            check_api_key(damaged)
        assert damaged.strip() not in str(refused.value)


class TestConfigToken:
    def test_whole_key_is_accepted(self):
        config = QMZConfig()
        config.token = KEY
        assert config.token == KEY

    def test_legacy_key_is_accepted(self):
        config = QMZConfig()
        config.token = LEGACY_KEY
        assert config.token == LEGACY_KEY

    def test_damaged_key_is_refused_on_assignment(self):
        config = QMZConfig()
        config.token = KEY
        with pytest.raises(ValueError, match='The API key is damaged'):
            config.token = KEY[:-1]
        assert config.token == KEY

    def test_damaged_key_in_the_environment_is_refused(self, monkeypatch):
        monkeypatch.setenv('QMZ_TOKEN', KEY[:-1])
        with pytest.raises(ValueError, match='The API key is damaged'):
            _ = QMZConfig().token

    def test_damaged_key_in_a_loaded_config_is_refused(self):
        with pytest.raises(ValueError, match='The API key is damaged'):
            load_config({'QMZConfig': {'token': KEY[:-1]}})

    def test_damaged_key_given_to_a_client_is_refused(self, mock_api):
        with pytest.raises(ValueError, match='The API key is damaged'):
            _make_client(mock_api, token=KEY[:-1])

    def test_environment_values_are_not_logged(self, monkeypatch, caplog):
        monkeypatch.setenv('QMZ_API_SDK__token', KEY)
        config = QMZConfig()
        config.log.setLevel(logging.DEBUG)
        with caplog.at_level(logging.DEBUG):
            config.load_config_environ()
        assert config.token == KEY
        assert KEY not in caplog.text

    def test_insecure_transport_is_off_by_default(self):
        assert QMZConfig().allow_insecure_transport is False


class TestUseAccessToken:
    def test_context_sets_and_resets_the_token(self):
        auth = BearerAuth(QMZConfig(token=''))
        assert auth.get_credential() == ''
        with use_access_token('eyJ.user'):
            assert auth.get_credential() == 'eyJ.user'
        assert auth.get_credential() == ''

    def test_token_is_reset_after_an_error(self):
        auth = BearerAuth(QMZConfig(token=''))
        with pytest.raises(RuntimeError), use_access_token('eyJ.user'):
            raise RuntimeError
        assert auth.get_credential() == ''

    @pytest.mark.parametrize('token', ['', None, 42])
    def test_invalid_token_is_refused(self, token):
        with pytest.raises(ValueError, match='access token must be a non-empty string'):
            with use_access_token(token):
                pass

    def test_requests_in_the_context_carry_its_bearer_only(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        with use_access_token('eyJ.user'):
            client._http.get('jobs')
        sent = mock_api.find_requests('GET', '/jobs')[0].headers
        assert sent[AUTHORIZATION] == 'Bearer eyJ.user'
        assert 'test-token' not in repr(list(sent.raw))

    def test_requests_after_the_context_use_the_configuration(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        with use_access_token('eyJ.user'):
            pass
        client._http.get('jobs')
        assert _get_sent_authorization(mock_api, '/jobs') == BEARER

    def test_other_hosts_never_receive_the_bearer(self, client, mock_api):
        mock_api.add('GET', '/blob', content=b'x')
        with use_access_token('eyJ.user'):
            client._http.get('https://blob.test/blob')
        assert AUTHORIZATION not in mock_api.find_requests('GET', '/blob')[0].headers

    def test_token_applies_to_every_client(self, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        with _make_client(mock_api) as first, \
                _make_client(mock_api, token=OTHER_TOKEN) as second:
            with use_access_token('eyJ.user'):
                first._http.get('jobs')
                second._http.get('jobs')
        sent = mock_api.find_requests('GET', '/jobs')
        assert [r.headers[AUTHORIZATION] for r in sent] == [
            'Bearer eyJ.user', 'Bearer eyJ.user',
        ]

    def test_threads_keep_their_own_token(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        barrier = threading.Barrier(2)

        def call(token):
            with use_access_token(token):
                barrier.wait()
                client._http.get('jobs', params={'who': token})

        threads = [threading.Thread(target=call, args=(f'eyJ.{k}',)) for k in 'ab']
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        calls = mock_api.find_requests('GET', '/jobs')
        assert len(calls) == 2
        for request in calls:
            who = request.url.params['who']
            assert request.headers[AUTHORIZATION] == f'Bearer {who}'


class TestBearerAuthCredential:
    def test_api_key_is_sent_as_bearer(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        client._http.get('jobs')
        sent = mock_api.find_requests('GET', '/jobs')[0].headers
        assert sent[AUTHORIZATION] == 'Bearer test-token'
        assert 'x-qmz-auth-key' not in sent

    def test_client_headers_hold_no_credential(self, client):
        assert AUTHORIZATION not in client._http._http.headers
        assert 'test-token' not in repr(client._http._http.headers)

    def test_token_change_reaches_the_next_request(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        client._http.get('jobs')
        client.config.token = 'rotated'
        client._http.get('jobs')
        first, second = mock_api.find_requests('GET', '/jobs')
        assert first.headers[AUTHORIZATION] == 'Bearer test-token'
        assert second.headers[AUTHORIZATION] == 'Bearer rotated'

    def test_no_credential_refuses_the_request(self, client, mock_api):
        client.config.token = ''
        mock_api.add('GET', '/jobs', json={'data': []})
        with pytest.raises(ValueError, match='No credentials configured'):
            client._http.get('jobs')
        assert mock_api.find_requests('GET', '/jobs') == []

    def test_get_credential_prefers_the_context_token(self):
        auth = BearerAuth(QMZConfig(token=TOKEN))
        assert auth.get_credential() == 'test-token'
        with use_access_token('eyJ.user'):
            assert auth.get_credential() == 'eyJ.user'

    def test_get_credential_is_empty_without_key_or_token(self):
        assert BearerAuth(QMZConfig(token='')).get_credential() == ''

    def test_clients_do_not_share_their_api_key(self, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        first_key, second_key = 'first', 'second'
        with _make_client(mock_api, token=first_key) as first, \
                _make_client(mock_api, token=second_key) as second:
            first._http.get('jobs')
            second._http.get('jobs')
        sent = mock_api.find_requests('GET', '/jobs')
        assert [r.headers[AUTHORIZATION] for r in sent] == [
            'Bearer first', 'Bearer second',
        ]


class TestBearerAuthOrigin:
    @pytest.mark.parametrize(
        'url',
        [
            'https://blob.test/jobs',
            'http://api.test/jobs',
            'https://api.test:8443/jobs',
            'https://api.test.evil.example/jobs',
        ],
        ids=['other-host', 'other-scheme', 'other-port', 'lookalike-host'],
    )
    def test_other_origins_never_receive_the_api_key(self, client, mock_api, url):
        mock_api.add('GET', '/jobs', json={'data': []})
        client._http.get(url)
        sent = mock_api.find_requests('GET', '/jobs')[0].headers
        assert AUTHORIZATION not in sent
        assert 'test-token' not in repr(list(sent.raw))

    def test_explicit_default_port_is_the_api_origin(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        client._http.get('https://api.test:443/jobs')
        assert _get_sent_authorization(mock_api, '/jobs') == BEARER

    def test_origin_follows_the_configured_url(self, client, mock_api):
        client.config.url = 'https://other.test'
        mock_api.add('GET', '/jobs', json={'data': []})
        client._http.get('https://api.test/jobs')
        client._http.get('jobs')
        old, new = mock_api.find_requests('GET', '/jobs')
        assert AUTHORIZATION not in old.headers
        assert new.url.host == 'other.test'
        assert new.headers[AUTHORIZATION] == 'Bearer test-token'

    def test_redirect_to_another_host_drops_the_api_key(self, client, mock_api):
        mock_api.add_handler(
            'GET', '/jobs',
            lambda request: httpx.Response(302, headers={'Location': 'https://blob.test/elsewhere'}),
        )
        mock_api.add('GET', '/elsewhere', content=b'x')
        client._http._http.get('jobs', follow_redirects=True)
        assert _get_sent_authorization(mock_api, '/jobs') == BEARER
        redirected = mock_api.find_requests('GET', '/elsewhere')[0]
        assert AUTHORIZATION not in redirected.headers

    def test_redirect_to_another_port_drops_the_api_key(self, client, mock_api):
        mock_api.add_handler(
            'GET', '/jobs',
            lambda request: httpx.Response(302, headers={'Location': 'https://api.test:8443/elsewhere'}),
        )
        mock_api.add('GET', '/elsewhere', content=b'x')
        client._http._http.get('jobs', follow_redirects=True)
        redirected = mock_api.find_requests('GET', '/elsewhere')[0]
        assert AUTHORIZATION not in redirected.headers

    def test_redirect_within_the_api_keeps_the_api_key(self, client, mock_api):
        mock_api.add_handler(
            'GET', '/jobs',
            lambda request: httpx.Response(302, headers={'Location': '/jobs/'}),
        )
        mock_api.add('GET', '/jobs/', json={'data': []})
        client._http._http.get('jobs', follow_redirects=True)
        assert _get_sent_authorization(mock_api, '/jobs/') == BEARER

    def test_unfollowed_redirect_raises(self, client, mock_api):
        mock_api.add_handler(
            'GET', '/jobs',
            lambda request: httpx.Response(302, headers={'Location': 'https://blob.test/elsewhere'}),
        )
        mock_api.add('GET', '/elsewhere', content=b'x')
        with pytest.raises(APIStatusError, match='302'):
            client._http.get('jobs')
        assert mock_api.find_requests('GET', '/elsewhere') == []

    def test_error_of_a_failed_request_does_not_show_the_api_key(
        self, client, mock_api,
    ):
        mock_api.add('GET', '/jobs', json={'message': 'nope'}, status_code=401)
        with pytest.raises(AuthenticationError) as failure:
            client._http.get('jobs')
        shown = [str(failure.value), repr(failure.value),
                 repr(failure.value.response.request),
                 repr(failure.value.response.request.headers),
                 repr(failure.value.response)]
        assert all('test-token' not in text for text in shown)


class TestBearerAuthTransport:
    def test_plain_http_to_another_machine_is_refused(self, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        with _make_client(mock_api, url='http://api.test') as client:
            with pytest.raises(ValueError, match='without TLS') as refused:
                client._http.get('jobs')
        assert 'test-token' not in str(refused.value)
        assert mock_api.requests == []

    @pytest.mark.parametrize('url', ['http://localhost:8000', 'http://127.0.0.1:8000', 'http://[::1]:8000'])
    def test_plain_http_to_this_machine_is_allowed(self, mock_api, url):
        mock_api.add('GET', '/jobs', json={'data': []})
        with _make_client(mock_api, url=url) as client:
            client._http.get('jobs')
        assert _get_sent_authorization(mock_api, '/jobs') == BEARER

    def test_plain_http_is_allowed_when_configured(self, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        with _make_client(
            mock_api, url='http://api.test', allow_insecure_transport=True,
        ) as client:
            client._http.get('jobs')
        assert _get_sent_authorization(mock_api, '/jobs') == BEARER

    def test_plain_http_without_a_credential_reports_the_credential(self, mock_api):
        mock_api.add('GET', '/version', json={})
        with _make_client(mock_api, url='http://api.test', token='') as client:
            with pytest.raises(ValueError, match='No credentials configured'):
                client._http.get('version')

    def test_check_transport_accepts_wss(self):
        auth = BearerAuth(QMZConfig(url='http://api.test'))
        auth.check_transport(httpx.URL('wss://api.test/x'))

    def test_check_transport_refuses_plain_ws(self):
        auth = BearerAuth(QMZConfig(url='http://api.test'))
        with pytest.raises(ValueError, match='without TLS'):
            auth.check_transport(httpx.URL('ws://api.test/x'))


class TestHeadersFor:
    def test_returns_the_bearer_header(self):
        auth = BearerAuth(QMZConfig(token=TOKEN))
        headers = auth.build_auth_headers(httpx.URL('wss://api.qmz.ai/x'))
        assert headers == {AUTHORIZATION: BEARER}

    def test_uses_the_context_token(self):
        auth = BearerAuth(QMZConfig(token=''))
        with use_access_token('eyJ.user'):
            headers = auth.build_auth_headers(httpx.URL('wss://api.qmz.ai/x'))
        assert headers == {AUTHORIZATION: 'Bearer eyJ.user'}

    def test_missing_credentials_raise(self):
        auth = BearerAuth(QMZConfig(token=''))
        with pytest.raises(ValueError, match='No credentials configured'):
            auth.build_auth_headers(httpx.URL('wss://api.qmz.ai/x'))

    def test_plain_connection_to_another_machine_is_refused(self):
        auth = BearerAuth(QMZConfig(token=TOKEN, url='http://api.test'))
        with pytest.raises(ValueError, match='without TLS') as refused:
            auth.build_auth_headers(httpx.URL('ws://api.test/x'))
        assert 'test-token' not in str(refused.value)


def _format_expiry(delta: timedelta) -> str:
    return format_datetime(datetime.now(timezone.utc) + delta, usegmt=True)


class TestApiKeyExpiryWatcher:
    def _get_with_headers(self, client, mock_api, headers):
        mock_api.add_handler(
            'GET', '/jobs',
            lambda request: httpx.Response(200, json={}, headers=headers),
        )
        return client._http.get('jobs')

    def test_key_that_expires_soon_warns_once(self, client, mock_api):
        headers = {API_KEY_EXPIRES_HEADER: _format_expiry(timedelta(days=3))}

        def get_twice():
            self._get_with_headers(client, mock_api, headers)
            self._get_with_headers(client, mock_api, headers)

        expected = 'The API key expires on'
        with pytest.warns(ApiKeyExpiryWarning, match=expected) as caught:
            get_twice()
        assert len(caught) == 1
        assert 'client.api_keys.rotate_current()' in str(caught[0].message)
        assert 'test-token' not in str(caught[0].message)

    def test_expiry_with_unknown_zone_is_read_as_utc(self, client, mock_api):
        expires_at = datetime.now(timezone.utc) + timedelta(days=3)
        # A naive datetime is formatted with the zone -0000.
        expiry = format_datetime(expires_at.replace(tzinfo=None))
        assert expiry.endswith('-0000')
        expected = f'expires on {expires_at:%Y-%m-%d %H:%M} UTC'
        with pytest.warns(ApiKeyExpiryWarning, match=expected):
            self._get_with_headers(client, mock_api, {API_KEY_EXPIRES_HEADER: expiry})

    def test_expiry_with_another_offset_is_shown_in_utc(self, client, mock_api):
        expires_at = datetime.now(timezone.utc) + timedelta(days=3)
        plus_two_hours = timezone(timedelta(hours=2))
        expiry = format_datetime(expires_at.astimezone(plus_two_hours))
        assert expiry.endswith('+0200')
        expected = f'expires on {expires_at:%Y-%m-%d %H:%M} UTC'
        with pytest.warns(ApiKeyExpiryWarning, match=expected):
            self._get_with_headers(client, mock_api, {API_KEY_EXPIRES_HEADER: expiry})

    def test_key_that_expires_later_does_not_warn(self, client, mock_api, recwarn):
        expiry = _format_expiry(timedelta(days=15))
        self._get_with_headers(client, mock_api, {API_KEY_EXPIRES_HEADER: expiry})
        assert not recwarn.list

    def test_configured_window_sets_when_to_warn(self, client, mock_api, recwarn):
        headers = {API_KEY_EXPIRES_HEADER: _format_expiry(timedelta(days=20))}
        self._get_with_headers(client, mock_api, headers)
        assert not recwarn.list
        client.config.api_key_expiry_warning_days = 30
        with pytest.warns(ApiKeyExpiryWarning, match='The API key expires on'):
            self._get_with_headers(client, mock_api, headers)

    def test_warning_is_logged_once(self, client, mock_api, caplog):
        headers = {API_KEY_EXPIRES_HEADER: _format_expiry(timedelta(days=3))}
        caplog.set_level(logging.WARNING, logger='qmz_core.client.api._auth.expiry')

        def get_twice():
            self._get_with_headers(client, mock_api, headers)
            self._get_with_headers(client, mock_api, headers)

        with pytest.warns(ApiKeyExpiryWarning) as caught:
            get_twice()
        (record,) = caplog.records
        assert record.levelno == logging.WARNING
        assert record.getMessage() == str(caught[0].message)

    def test_legacy_key_warning_is_logged(self, client, mock_api, caplog):
        expiry = _format_expiry(timedelta(days=200))
        caplog.set_level(logging.WARNING, logger='qmz_core.client.api._auth.expiry')
        with pytest.warns(ApiKeyExpiryWarning):
            self._get_with_headers(
                client, mock_api, {API_KEY_EXPIRES_HEADER: expiry, 'Sunset': expiry},
            )
        (record,) = caplog.records
        assert 'legacy format' in record.getMessage()

    def test_response_without_the_header_does_not_warn(self, client, mock_api, recwarn):
        self._get_with_headers(client, mock_api, {})
        assert not recwarn.list

    def test_legacy_key_warns_at_any_expiry(self, client, mock_api):
        expiry = _format_expiry(timedelta(days=200))
        with pytest.warns(ApiKeyExpiryWarning, match='legacy format') as caught:
            self._get_with_headers(
                client, mock_api, {API_KEY_EXPIRES_HEADER: expiry, 'Sunset': expiry},
            )
        assert 'client.api_keys.rotate_current()' in str(caught[0].message)

    def test_new_key_warns_again(self, client, mock_api):
        headers = {API_KEY_EXPIRES_HEADER: _format_expiry(timedelta(days=3))}
        def get_with_two_keys():
            self._get_with_headers(client, mock_api, headers)
            client.config.token = 'another-token'
            self._get_with_headers(client, mock_api, headers)

        with pytest.warns(ApiKeyExpiryWarning) as caught:
            get_with_two_keys()
        assert len(caught) == 2

    def test_each_client_warns_for_itself(self, mock_api):
        headers = {API_KEY_EXPIRES_HEADER: _format_expiry(timedelta(days=3))}
        def get_from_two_clients():
            with _make_client(mock_api) as first, _make_client(mock_api) as second:
                self._get_with_headers(first, mock_api, headers)
                self._get_with_headers(second, mock_api, headers)

        with pytest.warns(ApiKeyExpiryWarning) as caught:
            get_from_two_clients()
        assert len(caught) == 2

    def test_header_from_another_origin_is_ignored(self, client, mock_api, recwarn):
        mock_api.add_handler(
            'GET', '/blob',
            lambda request: httpx.Response(
                200,
                headers={API_KEY_EXPIRES_HEADER: _format_expiry(timedelta(days=1))},
            ),
        )
        client._http.get('https://blob.test/blob')
        assert not recwarn.list

    def test_watcher_alone_ignores_other_origins(self, recwarn):
        config = QMZConfig(url='https://api.test')
        watcher = ApiKeyExpiryWatcher(BearerAuth(config), config)
        response = httpx.Response(
            200,
            headers={API_KEY_EXPIRES_HEADER: _format_expiry(timedelta(days=1))},
            request=httpx.Request('GET', 'https://blob.test/x'),
        )
        watcher(response)
        assert not recwarn.list
