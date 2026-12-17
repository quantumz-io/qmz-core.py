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

"""Atomic tests for qmz_core.client._qmz and qmz_core.client.api._http."""

import logging
import ssl
import threading
import typing as t
from contextlib import contextmanager

import certifi
import httpx
import pytest
from websockets.datastructures import Headers
from websockets.exceptions import InvalidStatus
from websockets.http11 import Response
from websockets.sync.server import serve

from qmz_core import (
    APIStatusError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    Qmz,
    QmzError,
    use_access_token,
)
from qmz_core.client.config import QMZConfig

AUTHORIZATION = 'Authorization'
CONNECT = 'qmz_core.client.api._http.transport.websocket.connect'
STATUS_PATH = 'jobs/1/status-updates'
TOKEN = 'test-token'


def _make_client(mock_api=None, **options) -> Qmz:
    options.setdefault('token', TOKEN)
    options.setdefault('url', 'https://api.test')
    if mock_api is not None:
        options['transport'] = httpx.MockTransport(mock_api)
    return Qmz(**options)


class TestConfigHandling:
    def test_options_set_the_config(self, client):
        assert client.config.token == 'test-token'
        assert client.config.url == 'https://api.test'
        assert str(client._http.base_url) == 'https://api.test'

    def test_default_reads_the_environment(self, monkeypatch):
        monkeypatch.setenv('QMZ_API_URL', 'https://env.test')
        monkeypatch.setenv('QMZ_TOKEN', 'env-token')
        with Qmz() as client:
            assert client.config.url == 'https://env.test'
            assert client.config.token == 'env-token'

    def test_options_override_a_source(self):
        source = {'QMZConfig': {'url': 'https://source.test', 'token': 'source-token'}}
        with Qmz(source, url='https://option.test') as client:
            assert client.config.url == 'https://option.test'
            assert client.config.token == 'source-token'

    def test_config_file_is_a_source(self, tmp_path):
        path = tmp_path / 'qmz_config.json'
        path.write_text('{"QMZConfig": {"url": "https://file.test"}}')
        with Qmz(path) as client:
            assert client.config.url == 'https://file.test'

    def test_given_config_is_used_as_is(self):
        config = QMZConfig(url='https://given.test', token=TOKEN)
        with Qmz(config) as client:
            assert client.config is config

    def test_config_and_options_together_are_refused(self):
        with pytest.raises(TypeError, match='not both'):
            Qmz(QMZConfig(), token=TOKEN)

    def test_unknown_option_is_refused(self):
        with pytest.raises(TypeError, match="'tokn' is not an option of QMZConfig"):
            Qmz(tokn='x')

    def test_config_class_is_used(self, monkeypatch):
        class ProductConfig(QMZConfig):
            token_env_vars = ('PRODUCT_TOKEN',)

        class ProductClient(Qmz):
            config_class = ProductConfig

        monkeypatch.setenv('PRODUCT_TOKEN', 'product-token')
        with ProductClient() as client:
            assert type(client.config) is ProductConfig
            assert client.config.token == 'product-token'

    def test_clients_have_separate_configs(self):
        with Qmz(token=TOKEN) as first, Qmz(token=TOKEN) as second:
            assert first.config is not second.config
            first.config.url = 'https://first.test'
            assert second.config.url != 'https://first.test'


class TestFollowsConfig:
    def test_url_change_updates_base_url(self, client, mock_api):
        client.config.url = 'https://other.test'
        assert str(client._http.base_url) == 'https://other.test'
        mock_api.add('GET', '/jobs', json={'data': []})
        client._http.get('jobs')
        assert mock_api.find_requests('GET', '/jobs')[0].url.host == 'other.test'

    def test_ssl_context_change_rebuilds_the_http_clients(self):
        with Qmz(token='test-token', url='https://api.test') as network_client:
            old_http, old_storage = network_client._http, network_client._storage
            network_client.config.ssl_context = False
            assert old_http._http.is_closed
            assert old_storage._http.is_closed
            assert network_client._http is not old_http
            assert network_client._storage is not old_storage
            assert network_client._http.websocket_ssl.verify_mode == ssl.CERT_NONE

    def test_ssl_context_change_keeps_a_given_transport_open(self, mock_api):
        closed = []

        class _Transport(httpx.MockTransport):
            def close(self):
                closed.append(self)

        transport = _Transport(mock_api)
        with Qmz(
            token='test-token', url='https://api.test', transport=transport,
        ) as qmz:
            old_http = qmz._http
            qmz.config.ssl_context = False
            assert not closed
            assert qmz._http is old_http
            assert qmz._http.websocket_ssl.verify_mode == ssl.CERT_NONE

    def test_closed_client_stops_following_its_config(self):
        network_client = Qmz(token='test-token', url='https://api.test')
        network_client.close()
        old_http = network_client._http
        network_client.config.ssl_context = False
        network_client.config.url = 'https://other.test'
        assert network_client._http is old_http
        assert str(network_client._http.base_url) == 'https://api.test'

    def test_rebuilt_clients_keep_transport_auth_and_url(self, client, mock_api):
        client.config.url = 'https://other.test'
        client.config.ssl_context = False
        mock_api.add('GET', '/jobs', json={'data': []})
        client._http.get('jobs')
        sent = mock_api.find_requests('GET', '/jobs')[0]
        assert sent.url.host == 'other.test'
        assert sent.headers[AUTHORIZATION] == 'Bearer test-token'

    def test_ssl_context_change_reaches_httpx(self, monkeypatch):
        seen = []
        init = httpx.Client.__init__

        def spy(http_client, *args, **kwargs):
            seen.append(kwargs.get('verify'))
            init(http_client, *args, **kwargs)

        with _make_client() as client:
            monkeypatch.setattr(httpx.Client, '__init__', spy)
            client.config.ssl_context = False
        assert seen == [False, False]

    def test_ca_path_reaches_httpx_as_ssl_context(self, tmp_path, monkeypatch):
        seen = []
        init = httpx.Client.__init__

        def spy(http_client, *args, **kwargs):
            seen.append(kwargs.get('verify'))
            init(http_client, *args, **kwargs)

        monkeypatch.setattr(httpx.Client, '__init__', spy)
        with _make_client(ssl_context=str(tmp_path)) as client:
            assert len(seen) == 2
            assert all(isinstance(verify, ssl.SSLContext) for verify in seen)
            assert seen[0] is client._http.websocket_ssl
            assert seen[1] is client._http.websocket_ssl

    def test_ca_file_is_loaded_as_cafile(self):
        # A cafile loads its certificates eagerly and a capath on demand.
        with _make_client(ssl_context=certifi.where()) as client:
            assert client._http.websocket_ssl.cert_store_stats()['x509_ca'] > 0


class TestRequest:
    def test_get_sends_params_and_returns_the_response(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        response = client._http.get('jobs', params={'_limit': 5})
        assert response.json() == {'data': []}
        assert mock_api.find_requests('GET', '/jobs')[0].url.params['_limit'] == '5'

    def test_post_sends_json(self, client, mock_api):
        mock_api.add('POST', '/problems', json={'id': 'p'})
        client._http.post('problems', json={'name': 'x'})
        assert mock_api.find_requests('POST', '/problems')[0].read() == b'{"name":"x"}'

    def test_delete_sends_delete(self, client, mock_api):
        mock_api.add('DELETE', '/files/1', status_code=204)
        assert client._http.delete('files/1').status_code == 204

    def test_request_sends_the_method(self, client, mock_api):
        mock_api.add('PUT', '/x', json={})
        client._http.request('PUT', 'x', json={'a': 1})
        assert len(mock_api.find_requests('PUT', '/x')) == 1

    def test_json_message_is_the_error_message(self, client, mock_api):
        mock_api.add(
            'GET', '/jobs', json={'message': 'quota exceeded'}, status_code=403,
        )
        with pytest.raises(PermissionDeniedError, match='quota exceeded') as failure:
            client._http.get('jobs')
        assert failure.value.message == 'quota exceeded'
        assert failure.value.status_code == 403
        assert failure.value.response.status_code == 403

    def test_non_json_body_is_the_error_message(self, client, mock_api):
        mock_api.add('GET', '/jobs', content=b'upstream exploded', status_code=502)
        with pytest.raises(InternalServerError, match='upstream exploded') as failure:
            client._http.get('jobs')
        assert failure.value.message == 'upstream exploded'

    def test_error_names_method_and_url(self, client, mock_api):
        mock_api.add('GET', '/jobs/1', json={'message': 'gone'}, status_code=404)
        with pytest.raises(NotFoundError) as failure:
            client._http.get('jobs/1')
        assert str(failure.value) == '404 for GET https://api.test/jobs/1: gone'

    def test_every_status_error_is_a_qmz_error(self, client, mock_api):
        mock_api.add('GET', '/jobs', status_code=418, text='teapot')
        with pytest.raises(QmzError):
            client._http.get('jobs')

    def test_missing_route_raises_not_found(self, client):
        with pytest.raises(NotFoundError, match='no mock route'):
            client._http.get('nowhere')


class TestStorage:
    def test_stream_carries_no_credential(self, client, mock_api):
        mock_api.add('GET', '/blob', content=b'abc')
        with use_access_token('eyJ.user'), \
                client._storage.stream('https://blob.test/blob') as response:
            assert response.read() == b'abc'
        assert AUTHORIZATION not in mock_api.find_requests('GET', '/blob')[0].headers

    def test_stream_carries_no_api_key(self, client, mock_api):
        mock_api.add('GET', '/blob', content=b'abc')
        with client._storage.stream('https://blob.test/blob') as response:
            response.read()
        assert AUTHORIZATION not in mock_api.find_requests('GET', '/blob')[0].headers

    def test_stream_to_the_api_host_carries_no_credential(self, client, mock_api):
        mock_api.add('GET', '/blob', content=b'abc')
        with client._storage.stream('https://api.test/blob') as response:
            response.read()
        assert AUTHORIZATION not in mock_api.find_requests('GET', '/blob')[0].headers

    def test_stream_error_raises_with_the_body(self, client, mock_api):
        mock_api.add('GET', '/blob', content=b'AuthenticationFailed', status_code=403)
        with pytest.raises(PermissionDeniedError, match='AuthenticationFailed'):
            with client._storage.stream('https://blob.test/blob'):
                pass

    def test_put_carries_headers_and_no_credential(self, client, mock_api):
        mock_api.add('PUT', '/up', status_code=201)
        client._storage.put(
            'https://blob.test/up', b'data', headers={'x-ms-blob-type': 'BlockBlob'},
        )
        sent = mock_api.find_requests('PUT', '/up')[0]
        assert sent.read() == b'data'
        assert sent.headers['x-ms-blob-type'] == 'BlockBlob'
        assert AUTHORIZATION not in sent.headers

    def test_put_forwards_the_timeout(self, client, mock_api):
        mock_api.add('PUT', '/up', status_code=201)
        client._storage.put('https://blob.test/up', b'data', timeout=3600)
        sent = mock_api.find_requests('PUT', '/up')[0]
        assert sent.extensions['timeout']['read'] == 3600

    def test_error_hides_the_signature_of_the_url(self, client, mock_api):
        mock_api.add('PUT', '/up', content=b'denied', status_code=403)
        with pytest.raises(APIStatusError) as failure:
            client._storage.put('https://blob.test/up?sig=secret-signature', b'data')
        assert 'secret-signature' not in str(failure.value)
        assert 'https://blob.test/up' in str(failure.value)


@pytest.fixture
def connect_call(monkeypatch) -> dict[str, t.Any]:
    recorded: dict[str, t.Any] = {}

    @contextmanager
    def fake_connect(url, **kwargs):
        recorded['url'] = url
        recorded['kwargs'] = kwargs
        yield object()

    monkeypatch.setattr(CONNECT, fake_connect)
    return recorded


@pytest.fixture
def proxy_env(monkeypatch) -> t.Callable[[str], None]:
    for var in ('NO_PROXY', 'no_proxy', 'ALL_PROXY', 'all_proxy',
                'WSS_PROXY', 'wss_proxy', 'SOCKS_PROXY', 'socks_proxy',
                'HTTPS_PROXY', 'https_proxy'):
        monkeypatch.delenv(var, raising=False)

    def set_proxy(url):
        monkeypatch.setenv('https_proxy', url)

    return set_proxy


class TestOpenWebsocket:
    def test_missing_credentials_raise(self, connect_call):
        with _make_client(token='') as client:
            with pytest.raises(ValueError, match='No credentials configured'):
                with client._http.open_websocket(STATUS_PATH):
                    pass
        assert connect_call == {}

    def test_wss_connect_sends_token_in_header_without_proxy_ssl(
        self, client, connect_call, proxy_env,
    ):
        with client._http.open_websocket(STATUS_PATH):
            pass
        url = httpx.URL(connect_call['url'])
        assert url.scheme == 'wss'
        assert url.host == 'api.test'
        assert url.path == '/jobs/1/status-updates'
        assert not url.params
        headers = connect_call['kwargs']['additional_headers']
        assert headers == {AUTHORIZATION: 'Bearer test-token'}
        assert 'proxy_ssl' not in connect_call['kwargs']

    def test_plain_http_api_on_this_machine_uses_ws(self, connect_call):
        with _make_client(url='http://localhost:8000') as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert connect_call['url'] == 'ws://localhost:8000/jobs/1/status-updates'

    def test_plain_websocket_to_another_machine_is_refused(self, connect_call):
        with _make_client(url='http://api.test') as client:
            with pytest.raises(ValueError, match='without TLS'):
                with client._http.open_websocket(STATUS_PATH):
                    pass
        assert connect_call == {}

    @pytest.mark.parametrize('ssl_context', [False, ssl.create_default_context()])
    def test_plain_websocket_passes_no_ssl_context(self, connect_call, ssl_context):
        with _make_client(
            url='http://localhost:8000', ssl_context=ssl_context,
        ) as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert connect_call['kwargs']['ssl'] is None

    def test_secure_websocket_passes_the_ssl_context(self, connect_call):
        context = ssl.create_default_context()
        with _make_client(ssl_context=context) as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert connect_call['kwargs']['ssl'] is context

    def test_rejected_handshake_raises_the_status_error(self, client, monkeypatch):
        rejection = InvalidStatus(Response(
            404,
            'Not Found',
            Headers([('Content-Type', 'application/json')]),
            b'{"message": "no such job"}',
        ))

        def reject(url, **kwargs):
            raise rejection

        monkeypatch.setattr(CONNECT, reject)
        with pytest.raises(NotFoundError, match='no such job') as info:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert info.value.status_code == 404
        assert str(info.value.response.request.url).startswith('wss://api.test/')
        assert info.value.__cause__ is rejection

    def test_plain_websocket_is_allowed_when_configured(self, connect_call):
        with _make_client(
            url='http://api.test', allow_insecure_transport=True,
        ) as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert connect_call['url'] == 'ws://api.test/jobs/1/status-updates'

    @pytest.mark.parametrize(
        'path',
        ['wss://blob.test/jobs/1', 'https://blob.test/jobs/1', 'https://api.test:8443/jobs/1'],
    )
    def test_another_origin_is_refused(self, client, connect_call, path):
        with pytest.raises(ValueError, match='Refusing to open a WebSocket') as refused:
            with client._http.open_websocket(path):
                pass
        assert 'test-token' not in str(refused.value)
        assert connect_call == {}

    def test_context_bearer_is_used(self, client, connect_call):
        with use_access_token('eyJ.user'), client._http.open_websocket(STATUS_PATH):
            pass
        headers = connect_call['kwargs']['additional_headers']
        assert headers == {AUTHORIZATION: 'Bearer eyJ.user'}

    def test_context_bearer_is_used_without_any_api_key(self, connect_call):
        with _make_client(token='') as client:
            with use_access_token('eyJ.user'), client._http.open_websocket(STATUS_PATH):
                pass
        assert not httpx.URL(connect_call['url']).params
        headers = connect_call['kwargs']['additional_headers']
        assert headers == {AUTHORIZATION: 'Bearer eyJ.user'}

    def test_handshake_log_hides_the_credential(self, caplog):
        received = []

        def record_authorization(websocket):
            received.append(websocket.request.headers[AUTHORIZATION])

        with serve(record_authorization, '127.0.0.1', 0) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            url = f'http://127.0.0.1:{server.socket.getsockname()[1]}'
            with _make_client(url=url) as client, \
                    caplog.at_level(logging.DEBUG, logger='websockets.client'):
                with client._http.open_websocket(STATUS_PATH):
                    pass
            server.shutdown()

        assert received == ['Bearer test-token']
        logged = [
            record.getMessage() for record in caplog.records
            if record.name == 'websockets.client'
        ]
        assert '> Authorization: [credential]' in logged
        assert all('test-token' not in message for message in logged)

    def test_default_ssl_uses_websockets_default(self, client, connect_call):
        with client._http.open_websocket(STATUS_PATH):
            pass
        assert connect_call['kwargs']['ssl'] is None

    def test_disabled_ssl_skips_verification(self, connect_call):
        with _make_client(ssl_context=False) as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        context = connect_call['kwargs']['ssl']
        assert isinstance(context, ssl.SSLContext)
        assert context.verify_mode == ssl.CERT_NONE
        assert context.check_hostname is False

    def test_ssl_context_is_built_once_per_setting(self, connect_call, monkeypatch):
        built = []
        create = ssl.create_default_context

        def count_and_create(*args, **kwargs):
            built.append(args or kwargs)
            return create(*args, **kwargs)

        monkeypatch.setattr(ssl, 'create_default_context', count_and_create)
        with _make_client(ssl_context=False) as client:
            for _ in range(3):
                with client._http.open_websocket(STATUS_PATH):
                    pass
            assert len(built) == 1
            first = connect_call['kwargs']['ssl']

            client.config.ssl_context = True
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert connect_call['kwargs']['ssl'] is None
        assert first.verify_mode == ssl.CERT_NONE

    def test_ca_directory_is_a_capath(self, connect_call, tmp_path):
        with _make_client(ssl_context=str(tmp_path)) as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert isinstance(connect_call['kwargs']['ssl'], ssl.SSLContext)

    def test_open_timeout_is_forwarded(self, client, connect_call):
        with client._http.open_websocket(STATUS_PATH, open_timeout=3.5):
            pass
        assert connect_call['kwargs']['open_timeout'] == 3.5

    def test_custom_ssl_context_is_used(self, connect_call):
        context = ssl.create_default_context()
        with _make_client(ssl_context=context) as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert connect_call['kwargs']['ssl'] is context

    def test_https_proxy_uses_configured_ssl(self, connect_call, proxy_env):
        proxy_env('https://proxy.corp:443')
        context = ssl.create_default_context()
        with _make_client(ssl_context=context) as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert connect_call['kwargs']['proxy_ssl'] is context

    def test_http_proxy_gets_no_proxy_ssl(self, connect_call, proxy_env):
        # websockets rejects proxy_ssl for an http:// proxy.
        proxy_env('http://proxy.corp:3128')
        with _make_client(ssl_context=ssl.create_default_context()) as client:
            with client._http.open_websocket(STATUS_PATH):
                pass
        assert 'proxy_ssl' not in connect_call['kwargs']


class TestClose:
    def test_context_manager_closes_both_clients(self, mock_api):
        with _make_client(mock_api) as client:
            pass
        assert client._http._http.is_closed
        assert client._storage._http.is_closed

    def test_close_closes_both_clients(self, mock_api):
        client = _make_client(mock_api)
        client.close()
        assert client._http._http.is_closed
        assert client._storage._http.is_closed

    def test_close_twice_is_allowed(self, client):
        client.close()
        client.close()
        assert client._http._http.is_closed

    def test_closed_client_refuses_requests(self, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        client = _make_client(mock_api)
        client.close()
        with pytest.raises(RuntimeError):
            client._http.get('jobs')
