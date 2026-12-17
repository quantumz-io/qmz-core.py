"""Endpoints of the jobs, their status stream and their results."""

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

import typing as t
import warnings
from collections import deque
from contextlib import closing
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile, gettempdir

import h5py

from qmz_core.client.api.resources._base import APIResource, ResourceClient
from qmz_core.client.api.resources.jobs._status_stream import stream_status_messages
from qmz_core.errors import JobCanceledWarning
from qmz_core.types.job import (
    CreationPeriod,
    Job,
    JobLogEntry,
    JobResultMetadata,
    JobStatus,
    JobUpdate,
    LogCategory,
    LogPeriod,
)
from qmz_core.types.result import ResultSampleSet

if t.TYPE_CHECKING:
    from os import PathLike


JobT = t.TypeVar('JobT', bound=Job)


class Jobs(APIResource, t.Generic[JobT]):
    """Jobs of the user. A job is one run of a solver on a file.

    Every method raises `APIStatusError` when the API refuses a request.
    """

    def __init__(self, client: ResourceClient, job_class: type[JobT]) -> None:
        """Create the resource of ``client`` that returns ``job_class``."""
        super().__init__(client)
        self._job_class = job_class

    def create(
        self,
        *,
        file_id: str,
        solver_id: str,
        backend_id: str,
        parameters: t.Mapping[str, t.Any],
        problem_id: str | None = None,
    ) -> JobT:
        """Submit a file to a solver as a job.

        The call returns as soon as the API accepts the job.
        `BaseSolver.submit` fills the arguments from a solver.

        Args:
            file_id: The file that holds the model.
            solver_id: The solver that runs the job.
            backend_id: The backend that the solver runs on.
            parameters: The parameters of the solver. Each value must be
                serializable to JSON.
            problem_id: The problem of the file. None for a temporary file.

        Returns:
            The submitted job.

        """
        body = {
            'problemId': problem_id,
            'solvers': [{
                'solverId': solver_id,
                'backendId': backend_id,
                'files': [{'fileId': file_id}],
                'parameters': dict(parameters),
            }],
        }
        response = self._http.post('jobs', json=body)
        return self._parse_list(response, self._job_class)[0]

    def retrieve(self, job_id: str) -> JobT:
        """Get a job by its id."""
        response = self._http.get(f'jobs/{job_id}')
        return self._parse(response, self._job_class)

    def list(
        self,
        status: JobStatus | None = None,
        created_at: CreationPeriod | None = None,
        limit: int = 1000,
    ) -> list[JobT]:
        """Get the jobs of the user, newest first.

        Args:
            status: Keep only the jobs with this status.
            created_at: Keep only the jobs created in this period.
            limit: Maximum number of jobs to return.

        Returns:
            The matching jobs.

        """
        params: dict[str, int | str] = {
            '_page': 1,
            '_limit': limit,
            '_sort': 'created_at',
            '_order': 'desc',
        }
        if status:
            params['status'] = status.value
        if created_at:
            params['createdAt'] = created_at.value
        response = self._http.get('jobs', params=params)
        return self._parse_page(response, self._job_class)

    def cancel(self, job_id: str) -> None:
        """Request that a job be canceled.

        The call does not wait. A job that has not ended yet ends with the status
        ``canceled``. Use `wait` to observe the final status.

        Raises:
            APIStatusError: The API rejected the request. A job that has already
                ended is rejected.

        """
        self._http.post(f'jobs/{job_id}/cancel')

    def list_logs(
        self,
        job_id: str,
        category: LogCategory | None = None,
        time_period: LogPeriod = LogPeriod.ALL_TIME,
        msg: str | None = None,
    ) -> list[JobLogEntry]:
        """Get the log entries of a job.

        Args:
            job_id: The job.
            category: Keep only the entries of this category.
            time_period: Keep only the entries of this time window.
            msg: Keep only the entries whose message contains this text.

        Returns:
            The entries that match every filter.

        Example:
            >>> errors = client.jobs.list_logs('job123', category=LogCategory.ERROR)
            >>> for entry in errors:
            ...     print(entry)

        """
        params: dict[str, str] = {'time_period': time_period.value}
        if category:
            params['category'] = category.value
        if msg:
            params['q'] = msg
        response = self._http.get(f'jobs/{job_id}/logs', params=params)
        return self._parse_list(response, JobLogEntry)

    def retrieve_result_metadata(self, job_id: str) -> JobResultMetadata:
        """Get the metadata of the result of a job."""
        response = self._http.get(f'jobs/{job_id}/result_metadata')
        return self._parse(response, JobResultMetadata)

    def stream_updates(
        self,
        job_id: str,
        timeout: float | None = None,
        *,
        reconnect_timeout: float | None = 300,
    ) -> t.Generator[JobUpdate, None, None]:
        """Yield the status updates of a job until it ends.

        A dropped connection to the API is reopened without losing an update.

        Args:
            job_id: The job.
            timeout: Maximum time in seconds to wait for the job to end. None
                waits indefinitely.
            reconnect_timeout: Maximum time in seconds without a connection to
                the API. None keeps reconnecting indefinitely.

        Yields:
            The updates in the order the API sends them.

        Raises:
            TimeoutError: The job did not end within ``timeout`` seconds.
            ConnectionError: The connection to the API stayed down for
                ``reconnect_timeout`` seconds. The job may still be running.
            ssl.SSLError: The TLS exchange with the API failed.

        """
        messages = stream_status_messages(
            self._http, job_id, timeout, reconnect_timeout,
        )
        with closing(messages):
            for message in messages:
                update = JobUpdate.model_validate_json(message)
                yield update
                if update.finished:
                    return

    def wait(
        self,
        job: JobT,
        timeout: float | None = None,
        *,
        reconnect_timeout: float | None = 300,
    ) -> JobT:
        """Block until a job completes, fails or is canceled.

        The call returns ``job`` itself at once when it already has one of these
        statuses. No warning is emitted then. A dropped connection to the API is
        reopened without losing an update.

        A job that ends canceled while the call waits emits `JobCanceledWarning`
        with its status message.
        A job that exceeds the ``timeout`` parameter of its solver ends canceled with
        the message ``job timeout``.

        Args:
            job: The job.
            timeout: Maximum time in seconds to wait. None waits indefinitely.
            reconnect_timeout: Maximum time in seconds without a connection to
                the API. None keeps reconnecting indefinitely.

        Returns:
            ``job`` itself when it had already ended. Otherwise a copy of ``job``
            with the status, statistics and timeline of its last update.

        Raises:
            TimeoutError: The job did not end within ``timeout`` seconds.
            ConnectionError: The connection to the API stayed down for
                ``reconnect_timeout`` seconds. The job may still be running.
            ssl.SSLError: The TLS exchange with the API failed.

        """
        if job.is_finished:
            return job
        updates = self.stream_updates(
            job.id, timeout, reconnect_timeout=reconnect_timeout,
        )
        (last_update,) = deque(updates, maxlen=1)
        finished = job.model_copy(update={
            'status': last_update.status,
            'status_message': last_update.status_message,
            'result_available': last_update.result_available,
            'updated_at': last_update.updated_at,
            'statistics': last_update.statistics,
            'timeline': last_update.timeline,
        })
        if finished.status == JobStatus.CANCELED.value:
            msg = f'Job {job.id} was canceled.'
            if finished.status_message:
                msg += f' Its status message is {finished.status_message!r}.'
            warnings.warn(
                msg,
                JobCanceledWarning,
                stacklevel=2,
            )
        return finished

    def download_result(
        self, job: Job, destination: t.IO[bytes], chunk_size: int = 1024 * 1024,
    ) -> None:
        """Download the HDF5 result file of a job.

        A job whose state says it has no result is retrieved again first. Its
        state may be stale. The content is written to ``destination``.

        Args:
            job: The job.
            destination: Binary file object to write to.
            chunk_size: Size in bytes of the chunks written to ``destination``.

        Raises:
            RuntimeError: The job has no result. The message gives the status of
                the job and its status message.

        """
        if not job.has_result:
            job = self.retrieve(job.id)
            if not job.has_result:
                msg = f'Job {job.id} has no result. Its status is {job.status}.'
                if job.status_message:
                    msg += f' Its status message is {job.status_message!r}.'
                raise RuntimeError(msg)
        url_response = self._http.get(f'jobs/{job.id}/result')
        url = self._parse_string(url_response)
        with self._storage.stream(url) as response:
            for chunk in response.iter_bytes(chunk_size):
                destination.write(chunk)

    def save_result(self, job: Job, path: str | bytes | PathLike) -> None:
        """Save the HDF5 result file of a job to ``path``.

        The file is copied from the cache that `load_result` reads. It is
        downloaded to the cache first when it is not there yet.

        Raises:
            RuntimeError: The job has no result.

        """
        copyfile(self._ensure_cached_result(job), path)

    def load_result(self, job: Job) -> ResultSampleSet:
        """Get the result of a job as a sample set.

        The result file is downloaded on the first call for a job and cached in
        the temporary directory of the system.

        Raises:
            RuntimeError: The job has no result.

        """
        with h5py.File(self._ensure_cached_result(job), 'r') as file:
            return ResultSampleSet.from_result(file)

    def _ensure_cached_result(self, job: Job) -> Path:
        """Return the path of the cached result file and download it when needed.

        The file is ``<job id>.hdf5`` in the temporary directory of the system. A
        missing or empty file is downloaded to a partial file that is then renamed.
        An interrupted download therefore leaves no cached file.
        """
        cached = (Path(gettempdir()) / job.id).with_suffix('.hdf5')
        if cached.exists() and cached.stat().st_size > 0:
            return cached

        partial_path: Path | None = None
        try:
            with NamedTemporaryFile(
                dir=cached.parent, prefix=f'{job.id}.', suffix='.part', delete=False,
            ) as partial_file:
                partial_path = Path(partial_file.name)
                self.download_result(job, partial_file)
            partial_path.replace(cached)
        finally:
            if partial_path is not None:
                partial_path.unlink(missing_ok=True)
        return cached
