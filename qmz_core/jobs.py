"""Job object, with the methods that reach the API."""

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

from pydantic import Field, PrivateAttr

from qmz_core.client import get_current_client
from qmz_core.client._mixin import QmzAPIClientMixin
from qmz_core.files import File  # noqa: TC001  pydantic needs it at runtime
from qmz_core.types import job as _types
from qmz_core.types.job import LogPeriod

if t.TYPE_CHECKING:
    from os import PathLike

    from typing_extensions import Self

    from qmz_core.solvers import BaseSolver
    from qmz_core.types.job import (
        CreationPeriod,
        JobLogEntry,
        JobResultMetadata,
        JobStatus,
        JobUpdate,
        LogCategory,
    )
    from qmz_core.types.result import ResultSampleSet


__all__ = ['Job']


class Job(QmzAPIClientMixin, _types.Job):
    """A job on the QMZ platform.

    A job is one run of a solver on a file. `BaseSolver.submit` and `create`
    submit it. `retrieve` and `list` read it. A job read through a client uses
    that client. Any other job uses the current client.

    `wait` and `refresh` update the job in place. `result` waits for the job and
    returns its samples. `Jobs` describes the errors.

    Example:
        >>> job = solver.submit(client.files.upload(bqm))
        >>> job.result().first

    """

    # Pyright rejects narrowing the type of an assignable field in a subclass.
    file: t.Optional[File] = Field(  # pyright: ignore[reportIncompatibleVariableOverride]
        default=None,
        description=(
            'The file the job runs on. None when the API does not report it.'
        ),
    )

    _result: t.Optional[ResultSampleSet] = PrivateAttr(default=None)

    @classmethod
    def create(cls, file: File, solver: BaseSolver) -> Job:
        """Submit an uploaded file to a solver as a job and return without waiting.

        It is the same as ``solver.submit(file)``. `BaseSolver.submit`
        describes the arguments and the errors.
        """
        return solver.submit(file)

    @classmethod
    def retrieve(cls, job_id: str) -> Job:
        """Get a job by its id with the current client."""
        return get_current_client().jobs.retrieve(job_id)

    @classmethod
    def list(
        cls,
        status: JobStatus | None = None,
        created_at: CreationPeriod | None = None,
        limit: int = 1000,
    ) -> list[Job]:
        """Get the jobs of the user with the current client.

        `Jobs.list` describes the filters.
        """
        return get_current_client().jobs.list(
            status=status, created_at=created_at, limit=limit,
        )

    def refresh(self) -> Self:
        """Read the job again from the API and update this object in place.

        Returns:
            This job.

        """
        self._update_from(self._get_client().jobs.retrieve(self.id))
        return self

    def wait(
        self,
        timeout: float | None = None,
        *,
        reconnect_timeout: float | None = 300,
    ) -> Self:
        """Block until the job ends and update this object to its final state.

        `Jobs.wait` describes the arguments, the warning and the errors.

        Returns:
            This job.

        """
        finished = self._get_client().jobs.wait(
            self, timeout, reconnect_timeout=reconnect_timeout,
        )
        self._update_from(finished)
        return self

    def result(self, timeout: float | None = None) -> ResultSampleSet:
        """Block until the job ends and return its samples.

        The first call waits with `wait`, then downloads the result file to the
        cache that `Jobs.load_result` uses and reads it. Later calls return the
        same sample set.

        A job that ends canceled emits `JobCanceledWarning`. A canceled job
        that saved a result still returns it.

        Args:
            timeout: Maximum time in seconds to wait. None waits indefinitely.

        Raises:
            TimeoutError: The job did not end within ``timeout`` seconds.
            ConnectionError: The connection to the API was lost and could not
                be reopened. The job may still be running.
            RuntimeError: The job ended without a result.

        """
        if self._result is None:
            self.wait(timeout)
            self._result = self._get_client().jobs.load_result(self)
        return self._result

    def cancel(self) -> None:
        """Request that the job be canceled. `Jobs.cancel` describes the effect."""
        self._get_client().jobs.cancel(self.id)

    def stream_updates(
        self,
        timeout: float | None = None,
        *,
        reconnect_timeout: float | None = 300,
    ) -> t.Generator[JobUpdate, None, None]:
        """Yield the status updates of the job until it ends.

        This object is not updated. `Jobs.stream_updates` describes the arguments
        and the errors.
        """
        return self._get_client().jobs.stream_updates(
            self.id, timeout, reconnect_timeout=reconnect_timeout,
        )

    def list_logs(
        self,
        category: LogCategory | None = None,
        time_period: LogPeriod = LogPeriod.ALL_TIME,
        msg: str | None = None,
    ) -> list[JobLogEntry]:
        """Get the log entries of the job. `Jobs.list_logs` describes the filters."""
        return self._get_client().jobs.list_logs(
            self.id, category=category, time_period=time_period, msg=msg,
        )

    def retrieve_result_metadata(self) -> JobResultMetadata:
        """Get the metadata of the result of the job."""
        return self._get_client().jobs.retrieve_result_metadata(self.id)

    def download_result(
        self, destination: t.IO[bytes], chunk_size: int = 1024 * 1024,
    ) -> None:
        """Download the HDF5 result file of the job into ``destination``.

        `Jobs.download_result` describes the steps and the errors.
        """
        self._get_client().jobs.download_result(self, destination, chunk_size)

    def save_result(self, path: str | bytes | PathLike) -> None:
        """Save the HDF5 result file of the job at ``path``.

        `Jobs.save_result` describes the cache and the errors.
        """
        self._get_client().jobs.save_result(self, path)
