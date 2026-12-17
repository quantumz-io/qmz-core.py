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

"""Atomic tests for qmz_core.solvers."""

import json

import httpx
import pytest
from pydantic import Field, ValidationError

from conftest import make_file_json
from qmz_core import (
    File,
    Job,
    Problem,
    Qmz,
    QmzError,
    set_default_client,
    use_client,
)
from qmz_core.backends import BaseBackend, QmzAlice
from qmz_core.solvers import BaseParameters, BaseSolver

JOB = {
    'id': 'j1',
    'createdAt': '2026-12-15T10:00:00Z',
    'updatedAt': '2026-12-15T10:00:00Z',
    'status': 'pending',
}


class _OtherBackend(BaseBackend):
    id: str = 'other-backend'


class _Parameters(BaseParameters):
    num_rep: int = 4096
    num_steps: int = 5000


class _Solver(BaseSolver):
    id: str = 'test-solver'
    backend: BaseBackend = Field(default_factory=QmzAlice)
    parameters: _Parameters = Field(default_factory=_Parameters)


@pytest.fixture
def sample_probe(client, mock_api, monkeypatch):
    """Capture what solver.sample forwards to the upload and to the job."""
    captured = {
        'canceled': False,
        'result': object(),
        'wait_error': None,
        'cancel_error': None,
    }

    def fake_upload(instance, **kwargs):
        captured['instance'] = instance
        captured.update(kwargs)
        return File.model_validate(make_file_json())

    def fake_result(job, timeout=None):
        captured['job'] = job
        if captured['wait_error'] is not None:
            raise captured['wait_error']
        return captured['result']

    def fake_cancel(job):
        captured['canceled'] = True
        if captured['cancel_error'] is not None:
            raise captured['cancel_error']

    mock_api.add('POST', '/jobs', json=[JOB])
    monkeypatch.setattr(client.files, 'upload', fake_upload)
    monkeypatch.setattr(Job, 'result', fake_result)
    monkeypatch.setattr(Job, 'cancel', fake_cancel)
    return captured


class TestSampleDispatch:
    def test_single_positional_instance(self, client, sample_probe):
        result = _Solver().sample('inst.h5', name='run')
        assert sample_probe['instance'] == 'inst.h5'
        assert sample_probe['name'] == 'run'
        assert sample_probe['job'].id == 'j1'
        assert result is sample_probe['result']

    def test_two_positionals_become_tuple(self, client, sample_probe):
        _Solver().sample([1.0], [[0.0]])
        assert sample_probe['instance'] == ([1.0], [[0.0]])

    def test_kwargs_become_instance_dict(self, client, sample_probe):
        _Solver().sample(biases=[1.0], couplings=[[0.0]])
        assert sample_probe['instance'] == {
            'biases': [1.0], 'couplings': [[0.0]],
        }

    def test_upload_options_are_forwarded(self, client, sample_probe):
        problem = Problem.model_validate({
            'id': 'p1',
            'name': 'demo',
            'createdAt': '2026-12-15T10:00:00Z',
            'updatedAt': '2026-12-15T10:00:00Z',
        })
        _Solver().sample(
            [1.0], [[0.0]], vartype='BINARY', problem=problem, force=True,
        )
        assert sample_probe['vartype'] == 'BINARY'
        assert sample_probe['problem_id'] == 'p1'
        assert sample_probe['force'] is True

    def test_three_positionals_raise(self, client, sample_probe):
        with pytest.raises(TypeError, match='1 or 2 positional arguments'):
            _Solver().sample(1, 2, 3)

    def test_positionals_and_keywords_raise(self, client, sample_probe):
        with pytest.raises(TypeError, match='not both'):
            _Solver().sample([1.0], biases=[1.0], couplings=[[0.0]])

    @pytest.mark.parametrize(
        'kwargs',
        [{}, {'biases': [1.0]}, {'bias': [1.0], 'couplings': [[0.0]]}],
    )
    def test_missing_model_raises(self, client, sample_probe, kwargs):
        with pytest.raises(TypeError, match='biases and couplings'):
            _Solver().sample(**kwargs)


class TestSampleWaitFailure:
    def test_lost_connection_keeps_job_running(self, client, sample_probe):
        sample_probe['wait_error'] = ConnectionError('lost')
        with pytest.raises(ConnectionError, match='lost'):
            _Solver().sample('inst.h5')
        assert not sample_probe['canceled']

    @pytest.mark.parametrize('error', [TimeoutError('slow'), KeyboardInterrupt()])
    def test_other_wait_failures_cancel_job(self, client, sample_probe, error):
        sample_probe['wait_error'] = error
        with pytest.raises(type(error)):
            _Solver().sample('inst.h5')
        assert sample_probe['canceled']

    @pytest.mark.parametrize(
        'cancel_error', [QmzError('refused'), httpx.ConnectError('unreachable')],
    )
    def test_failed_cancel_is_logged(
        self, client, sample_probe, caplog, cancel_error,
    ):
        sample_probe['wait_error'] = TimeoutError('slow')
        sample_probe['cancel_error'] = cancel_error
        with pytest.raises(TimeoutError, match='slow'):
            _Solver().sample('inst.h5')
        (record,) = [
            record for record in caplog.records
            if 'Failed to cancel job' in record.getMessage()
        ]
        assert record.levelname == 'WARNING'
        assert record.exc_info[1] is cancel_error

    def test_unexpected_cancel_error_propagates(self, client, sample_probe):
        sample_probe['wait_error'] = TimeoutError('slow')
        sample_probe['cancel_error'] = AttributeError('cancel bug')
        with pytest.raises(AttributeError, match='cancel bug') as caught:
            _Solver().sample('inst.h5')
        assert caught.value.__context__ is sample_probe['wait_error']


class TestSubmit:
    def test_posts_job_body(self, client, mock_api):
        mock_api.add('POST', '/jobs', json=[JOB])
        solver = _Solver(
            backend=_OtherBackend(),
            parameters=_Parameters(num_rep=8, num_steps=100),
        )
        job = solver.submit(File.model_validate(make_file_json(problem_id='p1')))
        assert isinstance(job, Job)
        assert job.id == 'j1'
        assert not job.is_finished
        mock_api.add('POST', '/jobs/j1/cancel', json={})
        job.cancel()
        assert mock_api.find_requests('POST', '/jobs/j1/cancel')

        body = json.loads(mock_api.find_requests('POST', '/jobs')[0].content)
        assert body['problemId'] == 'p1'
        (entry,) = body['solvers']
        assert entry['solverId'] == solver.id
        assert entry['backendId'] == _OtherBackend().id
        assert entry['files'] == [{'fileId': 'f1'}]
        assert entry['parameters'] == {'num_rep': 8, 'num_steps': 100}

    def test_temporary_file_submits_null_problem(self, client, mock_api):
        mock_api.add('POST', '/jobs', json=[JOB])
        _Solver().submit(File.model_validate(make_file_json()))
        body = json.loads(mock_api.find_requests('POST', '/jobs')[0].content)
        assert body['problemId'] is None

    @pytest.mark.parametrize('model', ['inst.h5', ([1.0], [[0.0]])])
    def test_model_other_than_file_raises(self, client, mock_api, model):
        with pytest.raises(TypeError, match='Expected a File'):
            _Solver().submit(model)
        assert not mock_api.find_requests('POST', '/jobs')


def _submit_and_get_parameters(mock_api, solver):
    mock_api.add('POST', '/jobs', json=[JOB])
    solver.submit(File.model_validate(make_file_json()))
    body = json.loads(mock_api.find_requests('POST', '/jobs')[0].content)
    return body['solvers'][0]['parameters']


class TestTimeout:
    def test_reaches_job_body(self, client, mock_api):
        solver = _Solver(parameters=_Parameters(num_rep=10, timeout=30))
        parameters = _submit_and_get_parameters(mock_api, solver)
        assert parameters['num_rep'] == 10
        assert parameters['timeout'] == 30

    def test_set_after_construction(self, client, mock_api):
        solver = _Solver()
        solver.parameters.timeout = 30
        assert _submit_and_get_parameters(mock_api, solver)['timeout'] == 30

    def test_omitted_when_unset(self, client, mock_api):
        solver = _Solver()
        assert 'timeout' not in _submit_and_get_parameters(mock_api, solver)

    def test_hidden_from_repr(self):
        assert 'timeout' not in repr(_Parameters(timeout=30))

    @pytest.mark.parametrize('value', [0, -5, 'abc', 1.5])
    def test_invalid_value_raises(self, value):
        with pytest.raises(ValidationError, match='timeout'):
            _Parameters(timeout=value)

    def test_invalid_assignment_raises(self):
        parameters = _Parameters()
        with pytest.raises(ValidationError, match='timeout'):
            parameters.timeout = 'abc'


def test_solver_id_is_frozen():
    solver = _Solver()
    with pytest.raises(ValidationError, match='frozen'):
        solver.id = 'other-solver'
    assert solver.id == 'test-solver'


def test_unknown_parameter_raises():
    with pytest.raises(ValidationError, match='num_step'):
        _Parameters(num_step=10)


def test_base_parameters_hold_only_the_timeout():
    assert BaseParameters().model_dump() == {'timeout': None}
    assert BaseParameters(timeout=5).model_dump(exclude_none=True) == {'timeout': 5}


class TestClient:
    def test_uses_the_client_of_the_context(self, client):
        other = Qmz(token='other', url='https://other.test')
        solver = _Solver()
        assert solver.client is client
        with use_client(other):
            assert solver.client is other
        assert solver.client is client
        other.close()

    def test_uses_the_default_client_outside_every_context(self):
        default = Qmz(token='default', url='https://default.test')
        set_default_client(default)
        assert _Solver().client is default
        default.close()

    def test_takes_no_client_argument(self, client):
        with pytest.raises(ValidationError, match='client'):
            _Solver(client=client)
