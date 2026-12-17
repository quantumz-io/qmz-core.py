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

"""Atomic tests for the objects and for QmzAPIClientMixin."""

import io
import json

import dimod
import pytest

from conftest import FakeWS, make_file_json, make_job_json
from qmz_core import ApiKey, File, Job, Problem, Qmz, use_client
from qmz_core import types as plain_types
from qmz_core.client._mixin import QmzAPIClientMixin

PROBLEM_JSON = {
    'id': 'p1',
    'name': 'prob',
    'createdAt': '2026-01-01T00:00:00Z',
    'updatedAt': '2026-01-01T00:00:00Z',
}
PROBLEM = Problem.model_validate(PROBLEM_JSON)
API_KEY_JSON = {
    'id': 'key-1',
    'hint': 'AbCd',
    'status': 'active',
    'legacy': False,
    'createdAt': '2026-12-15T10:00:00Z',
}


@pytest.fixture
def other_client():
    """A client of another host. A request through it fails the test."""
    with Qmz(token='other', url='https://other.test') as other:
        yield other


class TestTypesAndObjects:
    @pytest.mark.parametrize('cls', [Job, File, Problem, ApiKey])
    def test_object_subclasses_the_type_of_the_same_name(self, cls):
        plain = getattr(plain_types, cls.__name__)
        assert issubclass(cls, plain)
        assert issubclass(cls, QmzAPIClientMixin)
        assert not issubclass(plain, QmzAPIClientMixin)

    def test_types_have_no_api_methods(self):
        assert not hasattr(plain_types.Job, 'refresh')
        assert not hasattr(plain_types.File, 'download')
        assert not hasattr(plain_types.Problem, 'list_files')

    def test_type_and_object_with_the_same_data_differ(self):
        data = make_file_json()
        assert File.model_validate(data) != plain_types.File.model_validate(data)


class TestClassMethodsUseTheContext:
    def test_job_retrieve(self, client, mock_api, other_client):
        mock_api.add('GET', '/jobs/j1', json=make_job_json())
        with use_client(client):
            job = Job.retrieve('j1')
        assert isinstance(job, Job)
        assert job._client is client

    def test_class_methods_take_no_client(self, client):
        with pytest.raises(TypeError):
            Job.retrieve('j1', client=client)

    def test_job_create_submits_through_the_solver(self):
        file = File.model_validate(make_file_json())
        submitted = []

        class _Solver:
            def submit(self, file):
                submitted.append(file)
                return 'job'

        assert Job.create(file, _Solver()) == 'job'
        assert submitted == [file]

    def test_problem_create(self, client, mock_api):
        mock_api.add('POST', '/problems', json=PROBLEM_JSON)
        with use_client(client):
            assert Problem.create('prob').id == 'p1'
        assert json.loads(
            mock_api.find_requests('POST', '/problems')[0].content,
        ) == {'name': 'prob'}

    def test_api_key_retrieve_current(self, client, mock_api):
        mock_api.add('GET', '/api-keys/current', json=API_KEY_JSON)
        with use_client(client):
            assert ApiKey.retrieve_current().id == 'key-1'

    @pytest.mark.parametrize(
        ('call', 'resource', 'method', 'args', 'kwargs'),
        [
            (lambda: Job.list(limit=5), 'jobs', 'list', (),
             {'status': None, 'created_at': None, 'limit': 5}),
            (lambda: File.retrieve('f1'), 'files', 'retrieve', ('f1',), {}),
            (lambda: File.list('m', 3, exact=True, problem=PROBLEM), 'files', 'list',
             ('m', 3), {'exact': True, 'problem_id': 'p1'}),
            (lambda: File.find('m.h5'), 'files', 'find', ('m.h5',),
             {'problem_id': None}),
            (lambda: File.create('m.h5', 10, force=True), 'files', 'create',
             ('m.h5', 10), {'problem_id': None, 'force': True}),
            (lambda: File.upload('m.h5', name='n'), 'files', 'upload', ('m.h5',),
             {'name': 'n', 'problem_id': None, 'vartype': None, 'init_state': None,
              'force': False, 'upload_callback': None}),
            (lambda: File.upload_bqm('bqm', vartype='SPIN'), 'files', 'upload_bqm',
             ('bqm',), {'name': None, 'problem_id': None, 'vartype': 'SPIN',
                        'init_state': None, 'force': False,
                        'upload_callback': None}),
            (lambda: File.upload_ising([1], [[0]], offset=2.0), 'files',
             'upload_ising', ([1], [[0]]),
             {'name': None, 'problem_id': None, 'init_state': None, 'force': False,
              'offset': 2.0, 'upload_callback': None}),
            (lambda: File.upload_qubo([1], [[0]], offset=2.0), 'files',
             'upload_qubo', ([1], [[0]]),
             {'name': None, 'problem_id': None, 'init_state': None, 'force': False,
              'offset': 2.0, 'upload_callback': None}),
            (lambda: File.upload_path('m.h5', problem=PROBLEM), 'files',
             'upload_path', ('m.h5',),
             {'name': None, 'problem_id': 'p1', 'force': False,
              'upload_callback': None}),
            (lambda: File.upload_io('data', extension='txt'), 'files', 'upload_io',
             ('data',), {'name': None, 'extension': 'txt', 'problem_id': None,
                         'force': False, 'upload_callback': None}),
            (lambda: Problem.retrieve('p1'), 'problems', 'retrieve', ('p1',), {}),
            (lambda: Problem.list('pro', 7), 'problems', 'list', ('pro', 7), {}),
            (lambda: ApiKey.rotate_current(overlap_seconds=0, apply=False),
             'api_keys', 'rotate_current', (),
             {'overlap_seconds': 0, 'apply': False}),
            (ApiKey.revoke_current, 'api_keys', 'revoke_current', (), {}),
        ],
    )
    def test_forwards_to_the_resource_of_the_context(  # noqa: PLR0917  parametrized
        self, client, monkeypatch, call, resource, method, args, kwargs,
    ):
        calls = []

        def record(*got_args, **got_kwargs):
            calls.append((got_args, got_kwargs))
            return 'returned'

        monkeypatch.setattr(getattr(client, resource), method, record)
        with use_client(client):
            returned = call()
        assert calls == [(args, kwargs)]
        assert returned in ('returned', None)


class TestFileMethods:
    @pytest.fixture
    def file(self, client, mock_api) -> File:
        mock_api.add('GET', '/files/f1', json=make_file_json())
        retrieved = client.files.retrieve('f1')
        mock_api.requests.clear()
        return retrieved

    def test_refresh_updates_in_place(self, file, mock_api):
        mock_api.add('GET', '/files/f1', json=make_file_json(status='completed'))
        assert file.refresh() is file
        assert file.status == 'completed'

    def test_download_writes_the_content(self, file, mock_api):
        mock_api.add('GET', '/files/f1/download', text='"https://blob.test/f1"')
        mock_api.add('GET', '/f1', content=b'model')
        destination = io.BytesIO()
        file.download(destination)
        assert destination.getvalue() == b'model'

    def test_cancel_upload_and_delete(self, file, mock_api):
        mock_api.add('DELETE', '/files/f1/cancel', json={})
        mock_api.add('DELETE', '/files/f1', json={})
        file.cancel_upload()
        file.delete()
        assert mock_api.find_requests('DELETE', '/files/f1/cancel')
        assert mock_api.find_requests('DELETE', '/files/f1')

    def test_upload_content_updates_in_place(self, file, mock_api, fake_websockets):
        ws = FakeWS()
        paths = fake_websockets(ws)
        mock_api.add('GET', '/files/f1', json=make_file_json(status='completed'))
        sent = []
        assert file.upload_content(
            io.BytesIO(b'abc'), chunk_size=2, upload_callback=sent.append,
        ) is file
        assert paths == ['files/f1/upload/ws']
        assert ws.sent == [b'ab', b'c', b'']
        assert sent == [2, 1]
        assert file.status == 'completed'


class TestProblemMethods:
    @pytest.fixture
    def problem(self, client, mock_api) -> Problem:
        mock_api.add('GET', '/problems/p1', json=PROBLEM_JSON)
        retrieved = client.problems.retrieve('p1')
        mock_api.requests.clear()
        return retrieved

    def test_refresh_updates_in_place(self, problem, mock_api):
        mock_api.add('GET', '/problems/p1', json={**PROBLEM_JSON, 'name': 'new'})
        assert problem.refresh() is problem
        assert problem.name == 'new'

    def test_list_files_lists_the_files_of_the_problem(self, problem, mock_api):
        mock_api.add('GET', '/problems/p1/files', json={'data': [make_file_json()]})
        (file,) = problem.list_files('data', exact=True)
        assert isinstance(file, File)
        params = mock_api.find_requests('GET', '/problems/p1/files')[0].url.params
        assert params['name'] == 'data'

    def test_new_file_registers_a_file_of_the_problem(self, problem, mock_api):
        mock_api.add(
            'POST',
            '/problems/p1/files/upload-request',
            json=make_file_json(problem_id='p1'),
        )
        file = problem.new_file('m.h5', 10)
        assert isinstance(file, File)
        assert file.problem_id == 'p1'
        request = mock_api.find_requests('POST', '/problems/p1/files/upload-request')[0]
        assert json.loads(request.content) == {
            'file_name': 'm.h5', 'size': 10, 'force': False,
        }

    def test_find_file_searches_the_problem(self, problem, mock_api):
        mock_api.add('GET', '/problems/p1/files', json={'data': []})
        assert problem.find_file('m.h5') is None
        params = mock_api.find_requests('GET', '/problems/p1/files')[0].url.params
        assert params['name'] == 'm.h5'

    def test_upload_file_attaches_the_file_to_the_problem(
        self, problem, client, monkeypatch,
    ):
        calls = []
        monkeypatch.setattr(
            client.files, 'upload', lambda *a, **kw: calls.append((a, kw)),
        )
        bqm = dimod.BinaryQuadraticModel('SPIN')
        problem.upload_file(bqm, name='m')
        assert calls == [((bqm,), {
            'name': 'm', 'problem_id': 'p1', 'vartype': None, 'init_state': None,
            'force': False, 'upload_callback': None,
        })]
