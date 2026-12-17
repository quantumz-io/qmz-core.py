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

"""Atomic tests for qmz_core.client.api.resources.files.resource."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re

import dimod
import h5py
import httpx
import numpy as np
import pydantic
import pytest
from dimod import BinaryQuadraticModel
from dimod.sampleset import SampleSet

from conftest import FakeWS, make_file_json
from qmz_core import (
    ConflictError,
    File,
    InternalServerError,
    PermissionDeniedError,
)
from qmz_core.client.api.resources import Files
from qmz_core.client.api.resources.files._direct_upload import (
    MultipartUploadPlan,
    SingleUploadPlan,
    is_azure_blob_url,
    make_part_reader,
    send_multipart,
    upload_plan_adapter,
)
from qmz_core.client.api.resources.files._records import get_file_path

FUTURE = '2099-01-01T00:00:00Z'
PAST = '2000-01-01T00:00:00Z'


def accept_puts(mock_api, *paths: str) -> None:
    """Make the storage host accept a PUT to each path with an ETag."""
    for path in paths:
        mock_api.add_handler(
            'PUT',
            path,
            lambda request: httpx.Response(
                200, headers={'ETag': f'etag-{request.url.path.strip("/")}'},
            ),
        )


class ExplodingWS(FakeWS):
    """A WebSocket connection whose ``send`` fails with 'connection lost'."""

    def send(self, data):
        msg = 'connection lost'
        raise RuntimeError(msg)


class TestHelpers:
    @pytest.mark.parametrize(
        ('url', 'expected'),
        [
            ('https://acct.blob.core.windows.net/c/b', True),
            ('https://storage.googleapis.com/b', False),
            ('https://api.test/files', False),
        ],
    )
    def test_is_azure_blob_url(self, url, expected):
        assert is_azure_blob_url(url) is expected

    def test_get_file_path_depends_on_the_problem_of_the_file(self):
        temp_file = File.model_validate(make_file_json())
        assert temp_file.is_temporary
        assert get_file_path(temp_file) == 'files/f1'
        owned = File.model_validate(make_file_json(problem_id='p1'))
        assert not owned.is_temporary
        assert get_file_path(owned) == 'problems/p1/files/f1'


class TestFileEndpoints:
    def test_create_temporary(self, client, mock_api):
        mock_api.add('POST', '/files/upload-request', json=make_file_json())
        file = client.files.create('data.h5', 10)
        assert file.id == 'f1'
        request = mock_api.find_requests('POST', '/files/upload-request')[0]
        assert json.loads(request.content) == {
            'file_name': 'data.h5', 'size': 10, 'force': False,
        }

    def test_create_with_problem(self, client, mock_api):
        mock_api.add(
            'POST',
            '/problems/p1/files/upload-request',
            json=make_file_json(problem_id='p1'),
        )
        file = client.files.create('data.h5', 10, problem_id='p1')
        assert file.problem_id == 'p1'

    def test_request_upload_plan_single(self, client, mock_api):
        mock_api.add(
            'POST',
            '/files/direct',
            json={
                'file': make_file_json(),
                'uploadUrl': 'https://blob.test/u',
                'expiresAt': FUTURE,
            },
        )
        plan = client.files._request_upload_plan(
            'data.h5', 10, problem_id=None, force=False,
        )
        assert isinstance(plan, SingleUploadPlan)
        request = mock_api.find_requests('POST', '/files/direct')[0]
        assert json.loads(request.content)['num_chunks'] == 0

    @pytest.mark.parametrize(
        ('force', 'message'),
        [
            (
                False,
                "File 'data.h5' already exists on the server or is still uploading",
            ),
            (True, "File 'data.h5' is still uploading on the server"),
        ],
    )
    def test_request_upload_plan_conflict_names_the_file(
        self, client, mock_api, force, message,
    ):
        mock_api.add(
            'POST', '/files/direct', status_code=409,
            json={'message': "A file named 'data.h5' is currently being uploaded"},
        )
        with pytest.raises(ConflictError, match=message) as exc_info:
            client.files._request_upload_plan(
                'data.h5', 10, problem_id=None, force=force,
            )
        assert exc_info.value.response.status_code == 409
        assert (
            "client.files.find('data.h5').cancel_upload()"
            in str(exc_info.value)
        )
        assert 'currently being uploaded' in str(exc_info.value.__cause__)

    def test_request_upload_plan_conflict_hint_names_the_problem(
        self, client, mock_api,
    ):
        mock_api.add('POST', '/problems/p1/files/direct', status_code=409, json={})
        with pytest.raises(
            ConflictError,
            match=re.escape(
                "client.files.find('data.h5', problem_id='p1').cancel_upload()",
            ),
        ):
            client.files._request_upload_plan(
                'data.h5', 10, problem_id='p1', force=True,
            )

    def test_request_upload_plan_other_errors_propagate(self, client, mock_api):
        mock_api.add('POST', '/files/direct', status_code=500, json={'message': 'boom'})
        with pytest.raises(InternalServerError, match='boom'):
            client.files._request_upload_plan(
                'data.h5', 10, problem_id=None, force=False,
            )

    def test_request_upload_plan_with_problem_endpoint(self, client, mock_api):
        mock_api.add(
            'POST',
            '/problems/p1/files/direct',
            json={
                'file': make_file_json(problem_id='p1'),
                'uploadUrl': 'https://blob.test/u',
                'expiresAt': FUTURE,
            },
        )
        plan = client.files._request_upload_plan(
            'data.h5', 10, problem_id='p1', force=False,
        )
        assert plan.file.problem_id == 'p1'

    def test_request_upload_plan_multipart_chunk_count(self, client, mock_api):
        client.config.max_single_upload_size = 16 * 1024 * 1024
        client.config.multipart_upload_chunk_size = 32 * 1024 * 1024
        size = 40 * 1024 * 1024  # one full 32 MiB chunk and a remainder
        mock_api.add(
            'POST',
            '/files/direct',
            json={
                'file': make_file_json(size=size),
                'chunks': [
                    {
                        'partNumber': 1,
                        'uploadUrl': 'https://blob.test/c1',
                        'expiresAt': FUTURE,
                    },
                    {
                        'partNumber': 2,
                        'uploadUrl': 'https://blob.test/c2',
                        'expiresAt': FUTURE,
                    },
                ],
            },
        )
        plan = client.files._request_upload_plan(
            'data.h5', size, problem_id=None, force=False,
        )
        assert isinstance(plan, MultipartUploadPlan)
        request = mock_api.find_requests('POST', '/files/direct')[0]
        assert json.loads(request.content)['num_chunks'] == 2

    def test_find_temporary_params_and_miss(self, client, mock_api):
        def check_find_params(request):
            assert request.url.params['name'] == 'data.h5'
            assert request.url.params['no_problem'] == 'true'
            assert request.url.params['_limit'] == '1'
            return httpx.Response(200, json={'data': []})

        mock_api.add_handler('GET', '/files', check_find_params)
        assert client.files.find('data.h5') is None

    def test_find_scoped_to_problem(self, client, mock_api):
        mock_api.add(
            'GET',
            '/problems/p1/files',
            json={'data': [make_file_json(problem_id='p1')]},
        )
        file = client.files.find('data.h5', problem_id='p1')
        assert file is not None
        assert file.problem_id == 'p1'
        request = mock_api.find_requests('GET', '/problems/p1/files')[0]
        assert 'no_problem' not in request.url.params

    def test_list_sends_name_when_exact_and_q_otherwise(self, client, mock_api):
        mock_api.add('GET', '/files', json={'data': []})
        client.files.list('data.h5', exact=True)
        client.files.list('data')
        exact_request, fuzzy_request = mock_api.find_requests('GET', '/files')
        assert exact_request.url.params['name'] == 'data.h5'
        assert 'q' not in exact_request.url.params
        assert fuzzy_request.url.params['q'] == 'data'
        assert 'name' not in fuzzy_request.url.params

    def test_list_of_a_problem(self, client, mock_api):
        mock_api.add(
            'GET',
            '/problems/p1/files',
            json={'data': [make_file_json(problem_id='p1')]},
        )
        files = client.files.list(name='data.h5', exact=True, problem_id='p1')
        assert files[0].problem_id == 'p1'
        request = mock_api.find_requests('GET', '/problems/p1/files')[0]
        assert request.url.params['name'] == 'data.h5'

    def test_list_of_a_problem_fuzzy_query_param(self, client, mock_api):
        mock_api.add('GET', '/problems/p1/files', json={'data': []})
        client.files.list(name='data', problem_id='p1')
        request = mock_api.find_requests('GET', '/problems/p1/files')[0]
        assert request.url.params['q'] == 'data'
        assert 'name' not in request.url.params

    def test_retrieve_returns_the_file(self, client, mock_api):
        mock_api.add('GET', '/files/f1', json=make_file_json())
        assert client.files.retrieve('f1').id == 'f1'

    def test_delete_sends_a_delete_request(self, client, mock_api):
        mock_api.add('DELETE', '/files/f1', json={})
        client.files.delete('f1')
        assert mock_api.find_requests('DELETE', '/files/f1')

    def test_cancel_upload_sends_a_delete_and_returns_none(self, client, mock_api):
        mock_api.add('DELETE', '/files/f1/cancel', json={})
        assert client.files.cancel_upload('f1') is None
        assert mock_api.find_requests('DELETE', '/files/f1/cancel')
        assert not mock_api.find_requests('GET', '/files/f1')

    def test_download_rejects_a_url_that_is_not_a_json_string(
        self, client, mock_api,
    ):
        mock_api.add('GET', '/files/f1/download', text='https://blob.test/payload')
        with pytest.raises(pydantic.ValidationError):
            client.files.download(
                File.model_validate(make_file_json()), io.BytesIO(),
            )
        assert not mock_api.find_requests('GET', '/payload')

    def test_download_reads_the_json_url_and_streams(self, client, mock_api):
        mock_api.add(
            'GET', '/files/f1/download', text='"https://blob.test/payload"',
        )
        mock_api.add('GET', '/payload', content=b'abc123')
        buffer = io.BytesIO()
        client.files.download(File.model_validate(make_file_json()), buffer)
        assert buffer.getvalue() == b'abc123'
        # The signed URL is the only authorization the storage host needs.
        storage_request = mock_api.find_requests('GET', '/payload')[0]
        assert 'Authorization' not in storage_request.headers

    def test_download_problem_file_endpoint(self, client, mock_api):
        mock_api.add('GET', '/problems/p1/files/f1', text='"https://blob.test/p"')
        mock_api.add('GET', '/p', content=b'x')
        buffer = io.BytesIO()
        file = File.model_validate(make_file_json(problem_id='p1'))
        client.files.download(file, buffer)
        assert buffer.getvalue() == b'x'


class TestWebSocketUpload:
    def test_upload_chunks_and_final_empty_frame(
        self, client, mock_api, fake_websockets,
    ):
        ws = FakeWS()
        paths = fake_websockets(ws)
        mock_api.add('GET', '/files/f1', json=make_file_json(uploaded_bytes=2500))

        seen = []
        file = client.files.upload_content(
            File.model_validate(make_file_json(size=2500)),
            io.BytesIO(b'x' * 2500),
            chunk_size=1024,
            upload_callback=seen.append,
        )

        assert paths == ['files/f1/upload/ws']
        assert [len(chunk) for chunk in ws.sent] == [1024, 1024, 452, 0]
        assert ws.recv_calls == 3  # one ack per non-empty chunk
        assert sum(seen) == 2500
        assert file.uploaded_bytes == 2500  # retrieved from the API

    def test_wrong_ack_cancels_and_raises(self, client, mock_api, fake_websockets):
        ws = FakeWS([(3).to_bytes(3, 'little')])
        fake_websockets(ws)
        mock_api.add('DELETE', '/files/f1/cancel', json={})

        with pytest.raises(ConnectionError, match='for a chunk of 4 bytes'):
            client.files.upload_content(
                File.model_validate(make_file_json()), io.BytesIO(b'data'),
            )
        assert mock_api.find_requests('DELETE', '/files/f1/cancel')
        assert ws.sent == [b'data']

    def test_upload_problem_file_endpoint(self, client, mock_api, fake_websockets):
        paths = fake_websockets(FakeWS())
        mock_api.add('GET', '/files/f1', json=make_file_json(problem_id='p1'))
        client.files.upload_content(
            File.model_validate(make_file_json(problem_id='p1')), io.BytesIO(b'x'),
        )
        assert paths == ['problems/p1/files/f1/upload/ws']

    def test_upload_error_cancels_and_reraises(self, client, mock_api, fake_websockets):
        fake_websockets(ExplodingWS())
        mock_api.add('DELETE', '/files/f1/cancel', json={})

        with pytest.raises(RuntimeError, match='connection lost'):
            client.files.upload_content(
                File.model_validate(make_file_json()), io.BytesIO(b'data'),
            )
        assert mock_api.find_requests('DELETE', '/files/f1/cancel')

    def test_upload_error_survives_failed_cancel(
        self, client, mock_api, fake_websockets, caplog,
    ):
        fake_websockets(ExplodingWS())
        mock_api.add(
            'DELETE',
            '/files/f1/cancel',
            json={'message': 'cannot cancel'},
            status_code=500,
        )

        with pytest.raises(RuntimeError, match='connection lost'):
            client.files.upload_content(
                File.model_validate(make_file_json()), io.BytesIO(b'data'),
            )
        (record,) = [
            record for record in caplog.records
            if 'Failed to cancel upload' in record.message
        ]
        assert record.levelname == 'WARNING'
        assert isinstance(record.exc_info[1], InternalServerError)

    def test_upload_error_survives_cancel_transport_error(
        self, client, fake_websockets, monkeypatch, caplog,
    ):
        def fail_to_cancel(self, file_id):
            msg = 'unreachable'
            raise httpx.ConnectError(msg)

        fake_websockets(ExplodingWS())
        monkeypatch.setattr(Files, 'cancel_upload', fail_to_cancel)

        with pytest.raises(RuntimeError, match='connection lost'):
            client.files.upload_content(
                File.model_validate(make_file_json()), io.BytesIO(b'data'),
            )
        (record,) = [
            record for record in caplog.records
            if 'Failed to cancel upload' in record.message
        ]
        assert isinstance(record.exc_info[1], httpx.ConnectError)

    def test_unexpected_cancel_error_propagates_after_upload_error(
        self, client, fake_websockets, monkeypatch,
    ):
        def fail_to_cancel(self, file_id):
            msg = 'cancel bug'
            raise AttributeError(msg)

        fake_websockets(ExplodingWS())
        monkeypatch.setattr(Files, 'cancel_upload', fail_to_cancel)

        with pytest.raises(AttributeError, match='cancel bug') as caught:
            client.files.upload_content(
                File.model_validate(make_file_json()), io.BytesIO(b'data'),
            )
        assert str(caught.value.__context__) == 'connection lost'


class TestPartReaders:
    CONTENT = b'0123456789'

    def test_path_reads_the_part(self, tmp_path):
        path = tmp_path / 'payload.bin'
        path.write_bytes(self.CONTENT)
        assert make_part_reader(path)(3, 4) == b'3456'

    def test_bytesio_reads_the_part_and_keeps_the_position(self):
        data = io.BytesIO(self.CONTENT)
        data.seek(7)
        assert make_part_reader(data)(3, 4) == b'3456'
        assert data.tell() == 7

    def test_file_stream_uses_pread_and_keeps_the_position(self, tmp_path):
        path = tmp_path / 'payload.bin'
        path.write_bytes(self.CONTENT)
        with path.open('rb') as data:
            data.seek(7)
            assert make_part_reader(data)(3, 4) == b'3456'
            assert data.tell() == 7

    def test_file_stream_without_pread_seeks_under_the_lock(
        self, tmp_path, monkeypatch,
    ):
        monkeypatch.delattr(os, 'pread', raising=False)
        path = tmp_path / 'payload.bin'
        path.write_bytes(self.CONTENT)
        with path.open('rb') as data:
            assert make_part_reader(data)(3, 4) == b'3456'
            assert data.tell() == 7

    def test_stream_without_fd_seeks_under_the_lock(self):
        data = io.BufferedReader(io.BytesIO(self.CONTENT))
        assert make_part_reader(data)(3, 4) == b'3456'
        assert data.tell() == 7

    def test_short_content_raises(self):
        with pytest.raises(ValueError, match='ended after 10 bytes, before byte 12'):
            make_part_reader(io.BytesIO(self.CONTENT))(8, 4)


class TestDirectUpload:
    def _make_single_plan(self, upload_url='https://blob.test/u', expires=FUTURE):
        return upload_plan_adapter.validate_python({
            'file': make_file_json(size=4),
            'uploadUrl': upload_url,
            'expiresAt': expires,
        })

    def _make_multipart_plan(self, size, chunks):
        return upload_plan_adapter.validate_python({
            'file': make_file_json(size=size),
            'chunks': chunks,
        })

    def test_single_upload_puts_the_content_and_completes(
        self, client, mock_api, tmp_path,
    ):
        accept_puts(mock_api, '/u')
        mock_api.add('GET', '/files', json={'data': []})
        mock_api.add(
            'POST',
            '/files/direct',
            json={
                'file': make_file_json(size=4),
                'uploadUrl': 'https://blob.test/u',
                'expiresAt': FUTURE,
            },
        )
        mock_api.add(
            'POST',
            '/files/f1/direct/complete',
            json=make_file_json(uploaded_bytes=4, status='completed'),
        )
        path = tmp_path / 'payload.bin'
        path.write_bytes(b'data')

        seen = []
        file = client.files.upload_path(path, upload_callback=seen.append)

        put = mock_api.find_requests('PUT', '/u')[0]
        assert put.content == b'data'
        assert 'x-ms-blob-type' not in put.headers
        assert 'Authorization' not in put.headers
        assert seen == [4]
        assert file.status == 'completed'
        complete = mock_api.find_requests('POST', '/files/f1/direct/complete')[0]
        assert json.loads(complete.content) == {}

    def test_single_upload_completes_under_the_problem(
        self, client, mock_api,
    ):
        accept_puts(mock_api, '/u')
        mock_api.add(
            'POST',
            '/problems/p1/files/f1/direct/complete',
            json=make_file_json(problem_id='p1', status='completed'),
        )
        data = io.BytesIO(b'data')
        plan = upload_plan_adapter.validate_python({
            'file': make_file_json(problem_id='p1', size=4),
            'uploadUrl': 'https://blob.test/u',
            'expiresAt': FUTURE,
        })
        file = client.files._upload_direct(plan, data, lambda _: None)
        assert file.problem_id == 'p1'

    def test_single_upload_azure_header(self, client, mock_api):
        accept_puts(mock_api, '/c/b')
        mock_api.add('POST', '/files/f1/direct/complete', json=make_file_json())
        data = io.BytesIO(b'data')

        plan = self._make_single_plan(upload_url='https://acct.blob.core.windows.net/c/b')
        client.files._upload_direct(plan, data, lambda _: None)
        put = mock_api.find_requests('PUT', '/c/b')[0]
        assert put.headers['x-ms-blob-type'] == 'BlockBlob'

    def test_single_upload_expired_cancels(self, client, mock_api):
        accept_puts(mock_api, '/u')
        mock_api.add('DELETE', '/files/f1/cancel', json={})
        data = io.BytesIO(b'data')

        with pytest.raises(ValueError, match='expired'):
            client.files._upload_direct(
                self._make_single_plan(expires=PAST), data, lambda _: None,
            )
        assert mock_api.find_requests('DELETE', '/files/f1/cancel')
        assert not mock_api.find_requests('PUT', '/u')

    def test_storage_error_hides_the_signature_and_cancels(
        self, client, mock_api,
    ):
        mock_api.add('PUT', '/u', status_code=403, text='AuthenticationFailed')
        mock_api.add('DELETE', '/files/f1/cancel', json={})
        data = io.BytesIO(b'data')

        plan = self._make_single_plan(upload_url='https://blob.test/u?sig=secret-signature')
        with pytest.raises(
            PermissionDeniedError, match='AuthenticationFailed',
        ) as exc_info:
            client.files._upload_direct(plan, data, lambda _: None)
        assert 'secret-signature' not in str(exc_info.value)
        assert mock_api.find_requests('DELETE', '/files/f1/cancel')

    def test_multipart_part_offsets_and_etags(self, client, mock_api):
        chunk_size = 16 * 1024 * 1024
        client.config.multipart_upload_chunk_size = chunk_size
        size = chunk_size + 1024  # two parts of 16 MiB and 1 KiB
        data = io.BytesIO(b'a' * chunk_size + b'b' * 1024)
        accept_puts(mock_api, '/c1', '/c2')

        plan = self._make_multipart_plan(size, [
            {'partNumber': 1, 'uploadUrl': 'https://blob.test/c1', 'expiresAt': FUTURE},
            {'partNumber': 2, 'uploadUrl': 'https://blob.test/c2', 'expiresAt': FUTURE},
        ])
        seen = []
        body = send_multipart(client, plan, data, seen.append)

        assert mock_api.find_requests('PUT', '/c1')[0].content == b'a' * chunk_size
        assert mock_api.find_requests('PUT', '/c2')[0].content == b'b' * 1024
        assert body == {'parts': [
            {'part_number': 1, 'etag': 'etag-c1'},
            {'part_number': 2, 'etag': 'etag-c2'},
        ]}
        # The callback runs in part order and in the calling thread.
        assert seen == [chunk_size, 1024]

    def test_multipart_part_without_etag(self, client, mock_api):
        mock_api.add('PUT', '/c1')
        data = io.BytesIO(b'data')
        plan = self._make_multipart_plan(4, [
            {'partNumber': 1, 'uploadUrl': 'https://blob.test/c1', 'expiresAt': FUTURE},
        ])
        assert send_multipart(client, plan, data, lambda _: None) == {
            'parts': [{'part_number': 1}],
        }

    def test_multipart_part_expired_raises(self, client, mock_api):
        data = io.BytesIO(b'data')
        plan = self._make_multipart_plan(4, [
            {'partNumber': 1, 'uploadUrl': 'https://blob.test/c1', 'expiresAt': PAST},
        ])
        with pytest.raises(ValueError, match='Upload URL for part 1 has expired'):
            send_multipart(client, plan, data, lambda _: None)
        assert not mock_api.find_requests('PUT', '/c1')

    def test_multipart_upload_completes_with_parts(self, client, mock_api, tmp_path):
        chunk_size = 16 * 1024 * 1024
        client.config.multipart_upload_chunk_size = chunk_size
        client.config.max_single_upload_size = chunk_size
        size = chunk_size + 512
        path = tmp_path / 'payload.bin'
        path.write_bytes(b'a' * chunk_size + b'b' * 512)
        accept_puts(mock_api, '/c1', '/c2')
        mock_api.add('GET', '/files', json={'data': []})
        mock_api.add(
            'POST',
            '/files/direct',
            json={
                'file': make_file_json(size=size),
                'chunks': [
                    {
                        'partNumber': 1,
                        'uploadUrl': 'https://blob.test/c1',
                        'expiresAt': FUTURE,
                    },
                    {
                        'partNumber': 2,
                        'uploadUrl': 'https://blob.test/c2',
                        'expiresAt': FUTURE,
                    },
                ],
            },
        )
        mock_api.add(
            'POST',
            '/files/f1/direct/complete',
            json=make_file_json(size=size, uploaded_bytes=size, status='completed'),
        )
        seen = []
        file = client.files.upload_path(path, upload_callback=seen.append)

        assert seen == [chunk_size, 512]
        assert file.status == 'completed'
        complete = mock_api.find_requests('POST', '/files/f1/direct/complete')[0]
        parts = json.loads(complete.content)['parts']
        assert {p['part_number'] for p in parts} == {1, 2}

    def test_multipart_upload_error_cancels(self, client, mock_api):
        def refuse(request):
            msg = 'blob refused'
            raise httpx.ConnectError(msg, request=request)

        mock_api.add_handler('PUT', '/c1', refuse)
        mock_api.add('DELETE', '/files/f1/cancel', json={})
        data = io.BytesIO(b'data')

        plan = self._make_multipart_plan(4, [
            {'partNumber': 1, 'uploadUrl': 'https://blob.test/c1', 'expiresAt': FUTURE},
        ])
        with pytest.raises(httpx.ConnectError, match='blob refused'):
            client.files._upload_direct(plan, data, lambda _: None)
        assert mock_api.find_requests('DELETE', '/files/f1/cancel')
        assert not mock_api.find_requests('POST', '/files/f1/direct/complete')


class TestUploadForms:
    def test_upload_returns_a_given_file_unchanged(self, client):
        file = File.model_validate(make_file_json())
        assert client.files.upload(file) is file

    @pytest.mark.parametrize(
        ('option', 'value'),
        [('name', 'other.h5'), ('problem_id', 'p1'), ('force', True)],
    )
    def test_upload_of_a_file_rejects_upload_options(self, client, option, value):
        file = File.model_validate(make_file_json())
        with pytest.raises(ValueError, match=f'Cannot pass {option} with a File'):
            client.files.upload(file, **{option: value})

    def test_upload_routes_each_type_to_its_method(self, client, monkeypatch):
        calls = {}

        def make_recorder(key):
            def record(self, *args, **kw):
                calls[key] = (args, kw)
            return record

        monkeypatch.setattr(Files, 'upload_path', make_recorder('path'))
        monkeypatch.setattr(Files, '_upload_dict', make_recorder('dict'))
        monkeypatch.setattr(Files, '_upload_tuple', make_recorder('tuple'))
        monkeypatch.setattr(Files, 'upload_bqm', make_recorder('bqm'))

        def progress(_):
            pass

        client.files.upload('some/path.h5', upload_callback=progress)
        client.files.upload(
            {'biases': [0.0], 'couplings': [[0.0]]}, upload_callback=progress,
        )
        client.files.upload(
            ([0.0], [[0.0]]), vartype='BINARY', upload_callback=progress,
        )
        bqm = BinaryQuadraticModel.from_ising({0: 1.0}, {})
        client.files.upload(bqm, problem_id='p1', upload_callback=progress)
        assert set(calls) == {'path', 'dict', 'tuple', 'bqm'}
        assert all(kw['upload_callback'] is progress for _, kw in calls.values())
        assert calls['path'][0] == ('some/path.h5',)
        assert 'vartype' not in calls['path'][1]
        assert calls['dict'][1]['vartype'] is None
        assert calls['tuple'][1]['vartype'] == 'BINARY'
        assert calls['bqm'][1]['vartype'] is None
        assert calls['bqm'][1]['problem_id'] == 'p1'

    def test_upload_unsupported_type_raises(self, client):
        with pytest.raises(TypeError, match='Unsupported instance type'):
            client.files.upload(42)

    @pytest.mark.parametrize(
        ('instance', 'kind'),
        [(File.model_validate(make_file_json()), 'File'), ('inst.h5', 'path')],
    )
    def test_upload_rejects_init_state_with_stored_instance(
        self, client, monkeypatch, instance, kind,
    ):
        monkeypatch.setattr(Files, 'upload_path', lambda self, *a, **kw: 'ignored')
        init_state = SampleSet.from_samples(
            np.array([[1]], dtype=np.int8), energy=[0.0], vartype='SPIN',
        )
        with pytest.raises(ValueError, match=f'init_state.*{kind}'):
            client.files.upload(instance, init_state=init_state)

    @pytest.mark.parametrize(
        ('instance', 'kind'),
        [(File.model_validate(make_file_json()), 'File'), ('inst.h5', 'path')],
    )
    def test_upload_rejects_vartype_with_stored_instance(
        self, client, monkeypatch, instance, kind,
    ):
        monkeypatch.setattr(Files, 'upload_path', lambda self, *a, **kw: 'ignored')
        with pytest.raises(ValueError, match=f'vartype.*{kind}'):
            client.files.upload(instance, vartype='BINARY')

    @pytest.fixture
    def quadratic_probe(self, monkeypatch):
        seen = []

        def record_call(self, *args, **kw):
            seen.append((args, kw))

        monkeypatch.setattr(Files, '_upload_quadratic', record_call)
        return seen

    def test_dict_and_tuple_default_to_spin(self, client, quadratic_probe):
        client.files.upload({'biases': [1.0], 'couplings': [[0.0]]})
        client.files.upload(([2.0], [[0.0]]))
        (dict_args, dict_kw), (tuple_args, tuple_kw) = quadratic_probe
        assert dict_args[0] == [1.0]
        assert dict_kw['vartype'] is dimod.SPIN
        assert tuple_args[0] == [2.0]
        assert tuple_kw['vartype'] is dimod.SPIN

    def test_dict_and_tuple_forward_vartype(self, client, quadratic_probe):
        client.files.upload(
            {'biases': [1.0], 'couplings': [[0.0]], 'vartype': 'BINARY'},
        )
        client.files.upload({'biases': [1.0], 'couplings': [[0.0]]}, vartype='BINARY')
        client.files.upload(([2.0], [[0.0]]), vartype=dimod.BINARY)
        assert [kw['vartype'] for _, kw in quadratic_probe] == [
            dimod.BINARY, 'BINARY', dimod.BINARY,
        ]

    def test_dict_vartype_conflict_raises(self, client, quadratic_probe):
        with pytest.raises(ValueError, match='vartype=SPIN conflicts'):
            client.files.upload(
                {'biases': [1.0], 'couplings': [[0.0]], 'vartype': 'BINARY'},
                vartype='SPIN',
            )
        assert quadratic_probe == []

    def test_upload_ising_and_upload_qubo_fix_the_vartype(
        self, client, quadratic_probe,
    ):
        client.files.upload_ising([1.0], [[0.0]], offset=0.5)
        client.files.upload_qubo([1.0], [[0.0]], offset=0.5)
        (ising_args, ising_kw), (qubo_args, qubo_kw) = quadratic_probe
        assert ising_args == ([1.0], [[0.0]])
        assert qubo_args == ([1.0], [[0.0]])
        assert ising_kw['vartype'] is dimod.SPIN
        assert qubo_kw['vartype'] is dimod.BINARY
        assert ising_kw['offset'] == qubo_kw['offset'] == 0.5

    def test_upload_bqm_keeps_vartype_and_offset(self, client, quadratic_probe):
        bqm = BinaryQuadraticModel.from_qubo({(0, 0): -1.0, (0, 1): 2.0}, offset=0.75)
        client.files.upload_bqm(bqm)
        (args, kw), = quadratic_probe
        assert kw['vartype'] is dimod.BINARY
        assert kw['offset'] == 0.75
        assert dict(args[0]) == dict(bqm.linear)
        assert dict(args[1]) == dict(bqm.quadratic)

    def test_upload_forms_forward_the_callback_to_the_model_upload(
        self, client, quadratic_probe,
    ):
        def progress(_):
            pass

        client.files.upload(
            {'biases': [1.0], 'couplings': [[0.0]]}, upload_callback=progress,
        )
        client.files.upload(([1.0], [[0.0]]), upload_callback=progress)
        client.files.upload_bqm(
            BinaryQuadraticModel.from_ising({0: 1.0}, {}), upload_callback=progress,
        )
        assert [kw['upload_callback'] for _, kw in quadratic_probe] == [
            progress, progress, progress,
        ]

    def test_upload_bqm_converts_to_requested_vartype(self, client, quadratic_probe):
        bqm = BinaryQuadraticModel.from_qubo({(0, 0): -1.0, (0, 1): 2.0})
        client.files.upload_bqm(bqm, vartype='SPIN')
        (args, kw), = quadratic_probe
        spin = bqm.spin
        assert kw['vartype'] is dimod.SPIN
        assert kw['offset'] == spin.offset
        assert dict(args[0]) == dict(spin.linear)
        assert dict(args[1]) == dict(spin.quadratic)

    def test_upload_path_missing_file_raises(self, client):
        with pytest.raises(FileNotFoundError):
            client.files.upload_path('/does/not/exist.h5')

    def test_upload_path_uploads_when_missing(self, client, mock_api, tmp_path):
        accept_puts(mock_api, '/u')
        path = tmp_path / 'data.h5'
        path.write_bytes(b'content')

        mock_api.add('GET', '/files', json={'data': []})
        mock_api.add(
            'POST',
            '/files/direct',
            json={
                'file': make_file_json(name='data.h5', size=7),
                'uploadUrl': 'https://blob.test/u',
                'expiresAt': FUTURE,
            },
        )
        mock_api.add(
            'POST',
            '/files/f1/direct/complete',
            json=make_file_json(name='data.h5', size=7, status='completed'),
        )

        file = client.files.upload_path(path)
        assert file.status == 'completed'
        assert mock_api.find_requests('PUT', '/u')[0].content == b'content'
        direct_request = mock_api.find_requests('POST', '/files/direct')[0]
        direct_body = json.loads(direct_request.content)
        assert (direct_body['file_name'], direct_body['size']) == ('data.h5', 7)

    def test_upload_path_returns_existing_file(self, client, mock_api, tmp_path):
        path = tmp_path / 'data.h5'
        path.write_bytes(b'content')
        mock_api.add(
            'GET', '/files',
            json={'data': [make_file_json(name='data.h5', status='completed')]},
        )
        file = client.files.upload_path(path)
        assert file.id == 'f1'
        # The existence lookup is the only request.
        assert len(mock_api.requests) == 1

    @staticmethod
    def _serve_direct_upload(mock_api):
        """Serve a single-part plan and its completion for any name and size."""
        accept_puts(mock_api, '/u')
        mock_api.add('GET', '/files', json={'data': []})

        def serve_upload_plan(request):
            body = json.loads(request.content)
            return httpx.Response(200, json={
                'file': make_file_json(name=body['file_name'], size=body['size']),
                'uploadUrl': 'https://blob.test/u',
                'expiresAt': FUTURE,
            })

        mock_api.add_handler('POST', '/files/direct', serve_upload_plan)

        def serve_completion(request):
            plan_request = mock_api.find_requests('POST', '/files/direct')[0]
            name = json.loads(plan_request.content)['file_name']
            return httpx.Response(
                200, json=make_file_json(name=name, status='completed'),
            )

        mock_api.add_handler('POST', '/files/f1/direct/complete', serve_completion)

    def test_upload_io_uses_hash_name_and_direct_upload(self, client, mock_api):
        payload = b'binary blob'
        digest = hashlib.sha256(payload).hexdigest()
        expected_name = f'{digest}.h5'
        self._serve_direct_upload(mock_api)

        file = client.files.upload_io(io.BytesIO(payload))
        plan_request = mock_api.find_requests('POST', '/files/direct')[0]
        body = json.loads(plan_request.content)
        assert body['file_name'] == expected_name
        assert body['size'] == len(payload)
        assert mock_api.find_requests('PUT', '/u')[0].content == payload
        assert file.name == expected_name
        assert file.status == 'completed'

    def test_upload_io_reports_progress(self, client, mock_api):
        self._serve_direct_upload(mock_api)

        seen = []
        client.files.upload_io(
            io.BytesIO(b'x' * 10), name='m.h5', upload_callback=seen.append,
        )
        assert seen == [10]

    def test_upload_io_appends_extension(self, client, mock_api):
        self._serve_direct_upload(mock_api)

        client.files.upload_io(io.BytesIO(b'x'), name='raw', extension='bin')
        body = json.loads(
            mock_api.find_requests('POST', '/files/direct')[0].content,
        )
        assert body['file_name'] == 'raw.bin'

    def test_upload_io_returns_existing_file(self, client, mock_api):
        payload = b'known content'
        digest = hashlib.sha256(payload).hexdigest()
        existing = make_file_json(name=f'{digest}.h5', status='completed')
        mock_api.add('GET', '/files', json={'data': [existing]})

        file = client.files.upload_io(io.BytesIO(payload))
        assert file.name == f'{digest}.h5'
        # The existence lookup is the only request.
        assert len(mock_api.requests) == 1

    def test_upload_ising_hash_named_file_skips_the_upload(self, client, mock_api):
        # The API already holds a file named by the content hash.
        def serve_stored_file(request):
            name = request.url.params['name']
            return httpx.Response(
                200, json={'data': [make_file_json(name=name, status='completed')]},
            )

        mock_api.add_handler('GET', '/files', serve_stored_file)
        file = client.files.upload_ising({'a': 1.0}, {})
        assert file.name.endswith('.h5')
        assert len(mock_api.requests) == 1

    def test_upload_ising_normalizes_name_and_skips_the_upload(self, client, mock_api):
        mock_api.add(
            'GET', '/files',
            json={'data': [make_file_json(name='inst.h5', status='completed')]},
        )
        file = client.files.upload_ising(
            [1.0, -1.0], [[0.0, 1.0], [1.0, 0.0]], name='inst.txt',
        )
        assert file.name == 'inst.h5'
        lookup = mock_api.find_requests('GET', '/files')[0]
        assert lookup.url.params['name'] == 'inst.h5'
        assert len(mock_api.requests) == 1

    def test_in_flight_upload_of_the_same_name_raises(self, client, mock_api):
        mock_api.add(
            'GET', '/files',
            json={'data': [make_file_json(name='inst.h5', status='uploading')]},
        )
        mock_api.add('POST', '/files/direct', status_code=409, json={})
        with pytest.raises(ConflictError, match='still uploading'):
            client.files.upload_ising([1.0], {}, name='inst')

    def test_upload_qubo_uploads_valid_hdf5(self, client, mock_api):
        accept_puts(mock_api, '/u')
        mock_api.add('GET', '/files', json={'data': []})

        def serve_upload_plan(request):
            body = json.loads(request.content)
            return httpx.Response(200, json={
                'file': make_file_json(name=body['file_name'], size=body['size']),
                'uploadUrl': 'https://blob.test/u',
                'expiresAt': FUTURE,
            })

        mock_api.add_handler('POST', '/files/direct', serve_upload_plan)
        mock_api.add(
            'POST',
            '/files/f1/direct/complete',
            json=make_file_json(status='completed'),
        )

        file = client.files.upload_qubo({'a': 1.0, 'b': -1.0}, {('a', 'b'): 0.5})
        assert file.status == 'completed'

        uploaded = mock_api.find_requests('PUT', '/u')[0].content
        with h5py.File(io.BytesIO(uploaded), 'r') as hdf:
            assert hdf['Ising']['L'][()] == 2
            assert hdf['Ising'].attrs['var_type'] == 'BINARY'
        direct_request = mock_api.find_requests('POST', '/files/direct')[0]
        direct_body = json.loads(direct_request.content)
        assert direct_body['file_name'] == (
            hashlib.sha256(uploaded).hexdigest() + '.h5'
        )
