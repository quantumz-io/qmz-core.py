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


"""Atomic tests for the methods of Job that reach the API through its client."""

import io
import json

import pytest

from conftest import FakeWS, make_job, make_job_json, write_result_h5
from qmz_core import Job, Qmz, use_client
from qmz_core.types import JobLogEntry, JobResultMetadata


def make_finished_message(status: str = 'completed', **overrides) -> bytes:
    payload = {
        'finished': True,
        'status': status,
        'statusMessage': None,
        'updatedAt': '2026-01-02T03:04:05Z',
        'statistics': {'usage_time': 1.5},
        'timeline': [],
    }
    payload.update(overrides)
    return json.dumps(payload).encode()


@pytest.fixture
def job(client, mock_api) -> Job:
    """A running job retrieved through the client."""
    mock_api.add('GET', '/jobs/j1', json=make_job_json())
    retrieved = client.jobs.retrieve('j1')
    mock_api.requests.clear()
    return retrieved


class TestBinding:
    def test_retrieved_job_uses_the_client(self, job, mock_api):
        mock_api.add('POST', '/jobs/j1/cancel', json={})
        job.cancel()
        assert mock_api.find_requests('POST', '/jobs/j1/cancel')

    def test_listed_jobs_use_the_client(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': [make_job_json()]})
        (listed,) = client.jobs.list()
        mock_api.add('POST', '/jobs/j1/cancel', json={})
        listed.cancel()
        assert mock_api.find_requests('POST', '/jobs/j1/cancel')

    def test_created_job_uses_the_client(self, client, mock_api):
        mock_api.add('POST', '/jobs', json=[make_job_json()])
        created = client.jobs.create(
            file_id='f1', solver_id='s', backend_id='b', parameters={},
        )
        mock_api.add('POST', '/jobs/j1/cancel', json={})
        created.cancel()
        assert mock_api.find_requests('POST', '/jobs/j1/cancel')

    def test_job_without_client_uses_the_client_of_the_context(
        self, client, mock_api,
    ):
        mock_api.add('POST', '/jobs/j1/cancel', json={})
        with use_client(client):
            make_job().cancel()
        assert mock_api.find_requests('POST', '/jobs/j1/cancel')

    def test_retrieved_job_ignores_the_client_of_the_context(self, job, mock_api):
        mock_api.add('POST', '/jobs/j1/cancel', json={})
        with Qmz(token='other', url='https://other.test') as other, use_client(other):
            job.cancel()
        assert mock_api.find_requests('POST', '/jobs/j1/cancel')

    def test_file_of_a_retrieved_job_uses_the_client(self, client, mock_api):
        file_json = {
            'id': 'f1', 'name': 'm.h5', 'size': 1, 'uploadedBytes': 1,
            'status': 'completed', 'createdAt': '2026-01-01T00:00:00Z',
        }
        mock_api.add('GET', '/jobs/j1', json=make_job_json(file=file_json))
        mock_api.add('DELETE', '/files/f1', json={})
        client.jobs.retrieve('j1').file.delete()
        assert mock_api.find_requests('DELETE', '/files/f1')

    def test_client_does_not_change_equality(self, job):
        assert job == make_job()


class TestWait:
    def test_wait_updates_the_job_in_place(self, job, fake_websockets):
        fake_websockets(FakeWS([make_finished_message()]))
        assert job.wait() is job
        assert job.status == 'completed'
        assert job.is_finished
        assert job.statistics.usage_time == 1.5

    def test_wait_passes_timeouts(self, job, client, monkeypatch):
        calls = []

        def fake_wait(waited, timeout=None, *, reconnect_timeout=300):
            calls.append((waited, timeout, reconnect_timeout))
            return waited

        monkeypatch.setattr(client.jobs, 'wait', fake_wait)
        job.wait(5, reconnect_timeout=7)
        assert calls == [(job, 5, 7)]

    def test_refresh_updates_the_job_in_place(self, job, mock_api):
        mock_api.add('GET', '/jobs/j1', json=make_job_json(
            status='failed', statusMessage='out of memory',
        ))
        assert job.refresh() is job
        assert job.status == 'failed'
        assert job.status_message == 'out of memory'


class TestResult:
    def test_result_waits_and_caches(self, job, mock_api, fake_websockets, temp_dir):
        write_result_h5(temp_dir / 'j1.hdf5', states=[[1, -1]], energies=[-2.0])
        paths = fake_websockets(FakeWS([make_finished_message()]))

        first = job.result()
        assert first.energy.tolist() == [-2.0]
        assert paths == ['jobs/j1/status-updates']
        (temp_dir / 'j1.hdf5').unlink()
        assert job.result() is first
        assert mock_api.requests == []

    def test_result_of_job_without_result_raises(
        self, job, mock_api, fake_websockets,
    ):
        mock_api.add('GET', '/jobs/j1', json=make_job_json(status='failed'))
        fake_websockets(FakeWS([make_finished_message(status='failed')]))
        with pytest.raises(RuntimeError, match='has no result'):
            job.result()

    def test_result_timeout_raises(self, job, fake_websockets):
        fake_websockets(FakeWS([TimeoutError()]))
        with pytest.raises(TimeoutError, match='did not end within 1 seconds'):
            job.result(timeout=1)

    def test_download_result_writes_the_content(self, mock_api, client):
        mock_api.add('GET', '/jobs/j1', json=make_job_json(status='completed'))
        completed = client.jobs.retrieve('j1')
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/r"')
        mock_api.add('GET', '/r', content=b'hdf5')
        destination = io.BytesIO()
        completed.download_result(destination)
        assert destination.getvalue() == b'hdf5'

    def test_save_result_writes_the_file(self, client, mock_api, temp_dir, tmp_path):
        mock_api.add('GET', '/jobs/j1', json=make_job_json(status='completed'))
        completed = client.jobs.retrieve('j1')
        write_result_h5(temp_dir / 'j1.hdf5', states=[[1]], energies=[0.0])
        completed.save_result(tmp_path / 'out.hdf5')
        assert (tmp_path / 'out.hdf5').read_bytes() == (
            temp_dir / 'j1.hdf5'
        ).read_bytes()


class TestOtherMethods:
    def test_cancel_posts_cancel(self, job, mock_api):
        mock_api.add('POST', '/jobs/j1/cancel', json={})
        job.cancel()
        assert mock_api.find_requests('POST', '/jobs/j1/cancel')

    def test_stream_updates_yields_updates(self, job, fake_websockets):
        fake_websockets(FakeWS([make_finished_message()]))
        (update,) = job.stream_updates()
        assert update.status == 'completed'

    def test_list_logs_returns_log_entries(self, job, mock_api):
        mock_api.add('GET', '/jobs/j1/logs', json=[
            {'timestamp': '2026-01-01T00:00:00Z', 'category': 'ERROR', 'message': 'hi'},
        ])
        (entry,) = job.list_logs()
        assert isinstance(entry, JobLogEntry)

    def test_retrieve_result_metadata_returns_the_metadata(self, job, mock_api):
        mock_api.add(
            'GET', '/jobs/j1/result_metadata', json={'type': 'default', 'items': []},
        )
        assert isinstance(job.retrieve_result_metadata(), JobResultMetadata)
