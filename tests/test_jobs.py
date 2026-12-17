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

"""Atomic tests for the jobs resource and the job types and objects."""

import io
import json
import re
import ssl
import time
import warnings
from contextlib import contextmanager

import httpx
import pydantic
import pytest
from websockets.exceptions import ConnectionClosedError
from websockets.frames import Close

from conftest import FakeWS, make_job, make_job_json, write_result_h5
from qmz_core import APIStatusError, File, JobCanceledWarning, NotFoundError
from qmz_core.client.api._http import APIClient
from qmz_core.client.api._http.status_errors import build_status_error
from qmz_core.client.api.resources.jobs import _status_stream as stream_module
from qmz_core.types import (
    CreationPeriod,
    JobLogEntry,
    JobStatus,
    LogCategory,
    LogPeriod,
)


def make_update_json(*, finished: bool, status: str = 'running', **overrides) -> dict:
    payload = {
        'finished': finished,
        'status': status,
        'statusMessage': None,
        'updatedAt': '2026-01-02T03:04:05Z',
        'statistics': {'usage_time': 1.5, 'total_cost': 0.25},
        'timeline': [
            {'name': 'created', 'value': '2026-01-01T00:00:00Z'},
            {'name': 'running', 'value': 0.5},
        ],
    }
    payload.update(overrides)
    return payload


def make_update_message(
    *, finished: bool, status: str = 'running', **overrides,
) -> bytes:
    payload = make_update_json(finished=finished, status=status, **overrides)
    return json.dumps(payload).encode()


class TestJobType:
    def test_validates_camel_payload_with_file(self):
        job = make_job(
            file={
                'id': 'f1',
                'name': 'inst.h5',
                'size': 10,
                'uploadedBytes': 10,
                'createdAt': '2026-01-01T00:00:00Z',
                'status': 'completed',
            },
        )
        assert isinstance(job.file, File)
        assert job.file.name == 'inst.h5'

    def test_file_defaults_to_none(self):
        assert make_job().file is None

    def test_result_available_defaults_to_none(self):
        assert make_job().result_available is None
        assert make_job(resultAvailable=True).result_available is True

    def test_status_stored_as_value(self):
        assert make_job(status='completed').status == JobStatus.COMPLETED.value

    def test_log_entry_str_shows_time_category_and_message(self):
        row = JobLogEntry.model_validate({'category': 'INFO', 'message': 'hello'})
        assert str(row) == 'None [INFO] hello'

    @pytest.mark.parametrize(
        ('status', 'finished'),
        [
            ('created', False),
            ('pending', False),
            ('running', False),
            ('paused', False),
            ('completed', True),
            ('failed', True),
            ('canceled', True),
        ],
    )
    def test_is_finished(self, status, finished):
        assert make_job(status=status).is_finished is finished

    @pytest.mark.parametrize(
        ('status', 'result_available', 'expected'),
        [
            ('completed', None, True),
            ('failed', None, False),
            ('canceled', None, False),
            ('canceled', True, True),
            ('completed', False, False),
        ],
    )
    def test_has_result(self, status, result_available, expected):
        job = make_job(status=status, resultAvailable=result_available)
        assert job.has_result is expected

    def test_enum_values_match_api(self):
        assert JobStatus.CANCELED.value == 'canceled'
        assert CreationPeriod.LAST_3_MONTHS.value == 'last3Months'
        assert LogPeriod.LAST_12_HOURS.value == 'last12Hours'
        assert LogCategory.PROGRESS.value == 'PROGRESS'


class TestWait:
    def test_finished_job_skips_websocket(self, client, monkeypatch):
        def refuse_open_websocket(self, path):
            msg = 'open_websocket must not be called for a finished job'
            raise AssertionError(msg)

        monkeypatch.setattr(APIClient, 'open_websocket', refuse_open_websocket)
        for status in ('completed', 'failed', 'canceled'):
            job = make_job(status=status)
            assert client.jobs.wait(job) is job

    def test_waits_until_finished(self, client, fake_websockets):
        ws = FakeWS([
            make_update_message(finished=False),
            make_update_message(finished=True, status='canceled', resultAvailable=True),
        ])
        paths = fake_websockets(ws)

        job = make_job()
        with pytest.warns(JobCanceledWarning):
            finished = client.jobs.wait(job)
        assert finished.status == 'canceled'
        assert finished.result_available is True
        assert paths == ['jobs/j1/status-updates']
        assert ws.recv_calls == 2

    def test_returns_updated_copy(self, client, fake_websockets):
        fake_websockets(FakeWS([
            make_update_message(
                finished=True, status='completed', statusMessage='Job ended',
            ),
        ]))

        job = make_job()
        finished = client.jobs.wait(job)
        assert finished is not job
        assert job.status == 'running'
        assert finished.id == job.id
        assert finished.created_at == job.created_at
        assert finished.status == 'completed'
        assert finished.status_message == 'Job ended'
        assert finished.statistics.usage_time == 1.5
        assert finished.statistics.total_cost == 0.25
        assert [entry.name for entry in finished.timeline] == [
            JobStatus.CREATED.value, JobStatus.RUNNING.value,
        ]
        assert finished.updated_at.year == 2026
        assert finished.updated_at.day == 2

    def test_missing_result_available_stays_unknown(self, client, fake_websockets):
        fake_websockets(
            FakeWS([make_update_message(finished=True, status='completed')]),
        )
        assert client.jobs.wait(make_job()).result_available is None

    def test_canceled_job_warns_with_status_message(self, client, fake_websockets):
        fake_websockets(FakeWS([
            make_update_message(finished=False),
            make_update_message(
                finished=True, status='canceled', statusMessage='job timeout',
            ),
        ]))

        with pytest.warns(JobCanceledWarning) as caught:
            client.jobs.wait(make_job())
        assert [str(w.message) for w in caught] == [
            "Job j1 was canceled. Its status message is 'job timeout'.",
        ]
        assert caught[0].filename == __file__

    def test_completed_job_does_not_warn(self, client, fake_websockets):
        fake_websockets(
            FakeWS([make_update_message(finished=True, status='completed')]),
        )
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            client.jobs.wait(make_job())

    def test_timeout_raises(self, client, fake_websockets):
        def delay_unfinished_update():
            time.sleep(0.05)
            return make_update_message(finished=False)

        fake_websockets(FakeWS([delay_unfinished_update] * 2))
        with pytest.raises(TimeoutError, match='did not end within'):
            client.jobs.wait(make_job(), timeout=0.01)


class TestStreamUpdates:
    def test_yields_updates_until_finished(self, client, fake_websockets):
        fake_websockets(FakeWS([
            make_update_message(finished=False),
            make_update_message(
                finished=True,
                status='completed',
                statusMessage='done',
                resultAvailable=True,
            ),
            make_update_message(finished=False),
        ]))

        updates = list(client.jobs.stream_updates('j1'))
        assert [u.finished for u in updates] == [False, True]
        assert [u.result_available for u in updates] == [None, True]
        assert updates[-1].status == 'completed'
        assert updates[-1].status_message == 'done'
        assert updates[-1].statistics.usage_time == 1.5

    def test_timeout_raises(self, client, fake_websockets):
        def delay_unfinished_update():
            time.sleep(0.05)
            return make_update_message(finished=False)

        fake_websockets(FakeWS([delay_unfinished_update] * 2))
        with pytest.raises(TimeoutError, match='did not end within'):
            list(client.jobs.stream_updates('j1', timeout=0.01))

    def test_recv_waits_at_most_the_remaining_timeout(self, client, fake_websockets):
        ws = FakeWS([TimeoutError()])
        fake_websockets(ws)
        with pytest.raises(TimeoutError, match='did not end within 5 seconds'):
            client.jobs.wait(make_job(), timeout=5)
        (recv_timeout,) = ws.recv_timeouts
        assert 0 < recv_timeout <= 5

    def test_recv_blocks_without_timeout(self, client, fake_websockets):
        ws = FakeWS([make_update_message(finished=True, status='completed')])
        fake_websockets(ws)
        client.jobs.wait(make_job())
        assert ws.recv_timeouts == [None]

    def test_closing_updates_closes_the_socket(self, client, monkeypatch):
        closed = []

        @contextmanager
        def fake_open_websocket(_self, path):
            try:
                yield FakeWS([make_update_message(finished=False)])
            finally:
                closed.append(path)

        monkeypatch.setattr(APIClient, 'open_websocket', fake_open_websocket)
        updates = client.jobs.stream_updates('j1')
        next(updates)
        updates.close()
        assert closed == ['jobs/j1/status-updates']


def make_ping_timeout() -> ConnectionClosedError:
    return ConnectionClosedError(
        rcvd=None, sent=Close(1011, 'keepalive ping timeout'), rcvd_then_sent=None,
    )


def make_handshake_rejection(status: int) -> APIStatusError:
    request = httpx.Request('GET', 'wss://api.test/jobs/j1/status-updates')
    return build_status_error(httpx.Response(status, request=request))


@pytest.fixture
def sleeps(monkeypatch):
    """Record reconnect delays instead of sleeping."""
    delays = []
    monkeypatch.setattr(stream_module.time, 'sleep', delays.append)
    return delays


class TestStatusReconnect:
    def test_wait_reconnects_after_ping_timeout(
        self, client, fake_websockets, sleeps, caplog,
    ):
        paths = fake_websockets(
            FakeWS([make_update_message(finished=False), make_ping_timeout()]),
            FakeWS([make_update_message(finished=True, status='completed')]),
        )
        with caplog.at_level('WARNING', logger=stream_module.__name__):
            finished = client.jobs.wait(make_job())
        assert finished.status == 'completed'
        assert paths == ['jobs/j1/status-updates'] * 2
        assert sleeps == [1.0]
        assert 'keepalive ping timeout' in caplog.text

    def test_wait_retries_unreachable_server_with_backoff(
        self, client, fake_websockets, sleeps,
    ):
        paths = fake_websockets(
            OSError('Network is unreachable'),
            TimeoutError('timed out during opening handshake'),
            FakeWS([make_update_message(finished=True, status='completed')]),
        )
        assert client.jobs.wait(make_job()).status == 'completed'
        assert len(paths) == 3
        assert sleeps == [1.0, 2.0]

    def test_backoff_resets_after_a_message(self, client, fake_websockets, sleeps):
        fake_websockets(
            OSError('down'),
            FakeWS([make_update_message(finished=False), make_ping_timeout()]),
            FakeWS([make_update_message(finished=True, status='completed')]),
        )
        client.jobs.wait(make_job())
        assert sleeps == [1.0, 1.0]

    def test_gives_up_after_reconnect_timeout(self, client, fake_websockets, sleeps):
        cause = OSError('Network is unreachable')
        fake_websockets(cause)
        with pytest.raises(
            ConnectionError,
            match=re.escape("client.jobs.retrieve('j1').wait()"),
        ) as info:
            client.jobs.wait(make_job(), reconnect_timeout=0)
        assert info.value.__cause__ is cause
        assert sleeps == []

    def test_server_that_closes_without_messages_exhausts_reconnect_timeout(
        self, client, fake_websockets, monkeypatch,
    ):
        clock = [0.0]
        monkeypatch.setattr(stream_module.time, 'monotonic', lambda: clock[0])
        monkeypatch.setattr(
            stream_module.time, 'sleep', lambda s: clock.__setitem__(0, clock[0] + s),
        )
        paths = fake_websockets(*(FakeWS([make_ping_timeout()]) for _ in range(20)))
        with pytest.raises(ConnectionError, match='within 10 seconds'):
            client.jobs.wait(make_job(), reconnect_timeout=10)
        assert len(paths) == 5  # opened at t = 0, 1, 3, 7, 15

    @pytest.mark.parametrize('status', [401, 403, 404])
    def test_rejected_handshake_is_not_retried(
        self, client, fake_websockets, sleeps, status,
    ):
        rejection = make_handshake_rejection(status)
        paths = fake_websockets(rejection)
        with pytest.raises(APIStatusError) as info:
            client.jobs.wait(make_job())
        assert info.value is rejection
        assert len(paths) == 1
        assert sleeps == []

    def test_certificate_error_is_not_retried(self, client, fake_websockets, sleeps):
        failure = ssl.SSLCertVerificationError('certificate verify failed')
        paths = fake_websockets(failure)
        with pytest.raises(ssl.SSLCertVerificationError) as info:
            client.jobs.wait(make_job())
        assert info.value is failure
        assert len(paths) == 1
        assert sleeps == []

    def test_connection_closed_during_tls_is_retried(
        self, client, fake_websockets, sleeps,
    ):
        paths = fake_websockets(
            ssl.SSLEOFError('EOF occurred in violation of protocol'),
            FakeWS([make_update_message(finished=True, status='completed')]),
        )
        assert client.jobs.wait(make_job()).status == 'completed'
        assert len(paths) == 2
        assert sleeps == [1.0]

    def test_timeout_bounds_reconnect_wait(self, client, fake_websockets, monkeypatch):
        clock = [0.0]
        monkeypatch.setattr(stream_module.time, 'monotonic', lambda: clock[0])
        delays = []

        def sleep(seconds):
            delays.append(seconds)
            clock[0] += seconds

        monkeypatch.setattr(stream_module.time, 'sleep', sleep)
        fake_websockets(*(OSError('down') for _ in range(10)))
        with pytest.raises(TimeoutError, match=r'did not end within 2\.5 seconds'):
            client.jobs.wait(make_job(), timeout=2.5)
        assert delays == [1.0, 1.5]

    def test_updates_continue_across_reconnect(self, client, fake_websockets, sleeps):
        fake_websockets(
            FakeWS([make_update_message(finished=False), make_ping_timeout()]),
            FakeWS([make_update_message(finished=True, status='completed')]),
        )
        updates = list(client.jobs.stream_updates('j1'))
        assert [u.finished for u in updates] == [False, True]
        assert updates[-1].status == 'completed'

    @pytest.mark.parametrize('status', [429, 500, 503])
    def test_server_side_rejection_is_retried(
        self, client, fake_websockets, sleeps, status,
    ):
        paths = fake_websockets(
            make_handshake_rejection(status),
            FakeWS([make_update_message(finished=True, status='completed')]),
        )
        assert client.jobs.wait(make_job()).status == 'completed'
        assert len(paths) == 2
        assert sleeps == [1.0]


class TestJobEndpoints:
    def test_create_posts_job_body(self, client, mock_api):
        mock_api.add('POST', '/jobs', json=[make_job_json(status='pending')])
        job = client.jobs.create(
            file_id='f1',
            solver_id='s1',
            backend_id='b1',
            parameters={'num_rep': 4},
            problem_id='p1',
        )
        assert job.id == 'j1'
        assert job.status == 'pending'
        (request,) = mock_api.find_requests('POST', '/jobs')
        assert json.loads(request.content) == {
            'problemId': 'p1',
            'solvers': [{
                'solverId': 's1',
                'backendId': 'b1',
                'files': [{'fileId': 'f1'}],
                'parameters': {'num_rep': 4},
            }],
        }

    def test_create_for_temporary_file_sends_null_problem(self, client, mock_api):
        mock_api.add('POST', '/jobs', json=[make_job_json()])
        client.jobs.create(file_id='f1', solver_id='s1', backend_id='b1', parameters={})
        (request,) = mock_api.find_requests('POST', '/jobs')
        assert json.loads(request.content)['problemId'] is None

    def test_list_logs_params_and_parsing(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/logs', json=[
            {
                'timestamp': '2026-01-01T00:00:00Z',
                'category': 'ERROR',
                'message': 'boom',
            },
        ])
        logs = client.jobs.list_logs(
            'j1',
            category=LogCategory.ERROR,
            time_period=LogPeriod.LAST_HOUR,
            msg='boom',
        )
        assert logs[0].message == 'boom'
        params = mock_api.find_requests('GET', '/jobs/j1/logs')[0].url.params
        assert params['category'] == 'ERROR'
        assert params['time_period'] == 'lastHour'
        assert params['q'] == 'boom'

    def test_list_logs_default_params(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/logs', json=[])
        assert client.jobs.list_logs('j1') == []
        params = mock_api.find_requests('GET', '/jobs/j1/logs')[0].url.params
        assert dict(params) == {'time_period': 'allTime'}

    def test_retrieve_result_metadata_parses_the_items(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/result_metadata', json={
            'type': 'default',
            'items': [{'name': 'energy', 'label': 'Energy', 'values': [1.0]}],
        })
        metadata = client.jobs.retrieve_result_metadata('j1')
        assert metadata.type == 'default'
        assert metadata.items[0].name == 'energy'

    def test_retrieve_returns_the_job(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1', json=make_job_json(status='completed'))
        job = client.jobs.retrieve('j1')
        assert job.id == 'j1'
        assert job.status == 'completed'

    def test_retrieve_missing_job_raises(self, client, mock_api):
        mock_api.add(
            'GET', '/jobs/j1', json={'message': 'no such job'}, status_code=404,
        )
        with pytest.raises(NotFoundError, match='no such job'):
            client.jobs.retrieve('j1')

    def test_cancel_posts_without_retrieving(self, client, mock_api):
        mock_api.add(
            'POST', '/jobs/j1/cancel', json={'message': 'Job cancel requested'},
        )
        assert client.jobs.cancel('j1') is None
        assert mock_api.find_requests('POST', '/jobs/j1/cancel')
        assert not mock_api.find_requests('GET', '/jobs/j1')

    def test_cancel_of_finished_job_raises(self, client, mock_api):
        mock_api.add(
            'POST',
            '/jobs/j1/cancel',
            json={'message': 'job finished'},
            status_code=400,
        )
        with pytest.raises(APIStatusError, match='job finished'):
            client.jobs.cancel('j1')

    def test_list_filters(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': [make_job_json()]})
        jobs = client.jobs.list(
            status=JobStatus.COMPLETED,
            created_at=CreationPeriod.LAST_WEEK,
            limit=5,
        )
        assert jobs[0].id == 'j1'
        params = mock_api.find_requests('GET', '/jobs')[0].url.params
        assert params['status'] == 'completed'
        assert params['createdAt'] == 'lastWeek'
        assert params['_limit'] == '5'
        assert params['_page'] == '1'
        assert params['_sort'] == 'created_at'
        assert params['_order'] == 'desc'

    def test_list_without_filters(self, client, mock_api):
        mock_api.add('GET', '/jobs', json={'data': []})
        assert client.jobs.list() == []
        params = mock_api.find_requests('GET', '/jobs')[0].url.params
        assert 'status' not in params
        assert 'createdAt' not in params


class TestDownloadResult:
    def test_streams_to_file(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/res"')
        mock_api.add('GET', '/res', content=b'result-bytes')
        buffer = io.BytesIO()
        job = make_job(status='completed', resultAvailable=True)
        client.jobs.download_result(job, buffer)
        assert buffer.getvalue() == b'result-bytes'

    def test_storage_request_carries_no_credential(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/res"')
        mock_api.add('GET', '/res', content=b'ok')
        client.jobs.download_result(make_job(status='completed'), io.BytesIO())
        (storage_request,) = mock_api.find_requests('GET', '/res')
        assert 'Authorization' not in storage_request.headers
        (api_request,) = mock_api.find_requests('GET', '/jobs/j1/result')
        assert api_request.headers['Authorization'] == 'Bearer test-token'

    def test_result_url_must_be_a_json_string(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/result', json=None)
        job = make_job(status='completed', resultAvailable=True)
        with pytest.raises(pydantic.ValidationError):
            client.jobs.download_result(job, io.BytesIO())

    def test_canceled_job_with_a_result_downloads(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/res"')
        mock_api.add('GET', '/res', content=b'partial')
        buffer = io.BytesIO()
        job = make_job(status='canceled', resultAvailable=True)
        client.jobs.download_result(job, buffer)
        assert buffer.getvalue() == b'partial'

    def test_retrieves_then_fails_without_a_result(self, client, mock_api):
        mock_api.add(
            'GET', '/jobs/j1',
            json=make_job_json(status='canceled', resultAvailable=False),
        )
        with pytest.raises(RuntimeError, match='has no result'):
            client.jobs.download_result(make_job(), io.BytesIO())
        assert mock_api.find_requests('GET', '/jobs/j1')

    def test_missing_result_error_includes_status_message(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1', json=make_job_json(
            status='failed', resultAvailable=False, statusMessage='out of memory',
        ))
        message = (
            'has no result. Its status is failed. '
            "Its status message is 'out of memory'."
        )
        message = re.escape(message)
        with pytest.raises(RuntimeError, match=message):
            client.jobs.download_result(make_job(), io.BytesIO())

    def test_running_job_downloads_once_retrieved_as_completed(self, client, mock_api):
        mock_api.add(
            'GET', '/jobs/j1',
            json=make_job_json(status='completed', resultAvailable=True),
        )
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/res"')
        mock_api.add('GET', '/res', content=b'ok')
        buffer = io.BytesIO()
        client.jobs.download_result(make_job(status='running'), buffer)
        assert buffer.getvalue() == b'ok'

    def test_completed_job_without_result_flag_downloads(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/res"')
        mock_api.add('GET', '/res', content=b'ok')
        buffer = io.BytesIO()
        client.jobs.download_result(make_job(status='completed'), buffer)
        assert buffer.getvalue() == b'ok'
        assert not mock_api.find_requests('GET', '/jobs/j1')

    def test_failed_job_without_result_flag_raises(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1', json=make_job_json(status='failed'))
        with pytest.raises(RuntimeError, match='has no result'):
            client.jobs.download_result(make_job(status='failed'), io.BytesIO())

    def test_storage_error_raises_without_signature(self, client, mock_api):
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/res?sig=secret"')
        mock_api.add('GET', '/res', text='expired', status_code=403)
        with pytest.raises(APIStatusError, match='expired') as info:
            client.jobs.download_result(make_job(status='completed'), io.BytesIO())
        assert 'secret' not in str(info.value)


class TestCachedResult:
    def test_downloads_once(self, client, mock_api, temp_dir):
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/res"')
        mock_api.add('GET', '/res', content=b'cached')

        job = make_job(status='completed', resultAvailable=True)
        target = temp_dir / 'first.h5'
        client.jobs.save_result(job, target)
        assert target.read_bytes() == b'cached'
        assert (temp_dir / 'j1.hdf5').read_bytes() == b'cached'
        requests_after_first = len(mock_api.requests)

        second = temp_dir / 'second.h5'
        client.jobs.save_result(job, second)
        assert second.read_bytes() == b'cached'
        assert len(mock_api.requests) == requests_after_first

    def test_failed_download_leaves_no_cached_file(self, client, mock_api, temp_dir):
        mock_api.add('GET', '/jobs/j1/result', text='"https://blob.test/res"')
        mock_api.add('GET', '/res', text='gone', status_code=404)
        with pytest.raises(APIStatusError):
            client.jobs.save_result(make_job(status='completed'), temp_dir / 'out.h5')
        assert list(temp_dir.iterdir()) == []

    def test_save_result_copies_cached_file(self, client, mock_api, temp_dir):
        (temp_dir / 'j1.hdf5').write_bytes(b'result-payload')
        target = temp_dir / 'saved.h5'
        client.jobs.save_result(make_job(status='completed'), target)
        assert target.read_bytes() == b'result-payload'
        assert mock_api.requests == []

    def test_load_result_reads_cached_file(self, client, mock_api, temp_dir):
        write_result_h5(temp_dir / 'j1.hdf5', states=[[1, -1]], energies=[-1.0])
        result = client.jobs.load_result(make_job(status='completed'))
        assert result.energy.tolist() == [-1.0]
        assert result.sample.tolist() == [[1, -1]]
        assert mock_api.requests == []

    def test_load_result_without_result_raises(self, client, mock_api, temp_dir):
        mock_api.add('GET', '/jobs/j1', json=make_job_json(status='failed'))
        with pytest.raises(RuntimeError, match='has no result'):
            client.jobs.load_result(make_job(status='failed'))
        assert list(temp_dir.iterdir()) == []
