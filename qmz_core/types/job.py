"""Types of a job, of its status updates and of its log."""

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
from datetime import datetime  # noqa: TC003  pydantic needs it at runtime
from enum import Enum

from pydantic import Field

from qmz_core.types._base import IdentifiedModel, QmzModel
from qmz_core.types.file import File  # noqa: TC001  pydantic needs it at runtime


class LogCategory(Enum):
    """Category of a job log entry."""

    DEBUG = 'DEBUG'
    """Debug message."""
    INFO = 'INFO'
    """Informational message."""
    NOTICE = 'NOTICE'
    """Notice."""
    WARNING = 'WARNING'
    """Warning about a possible problem."""
    ERROR = 'ERROR'
    """Failed operation."""
    CRITICAL = 'CRITICAL'
    """Error that needs immediate attention."""
    PROGRESS = 'PROGRESS'
    """Progress of the job."""


class CreationPeriod(Enum):
    """Creation period used to filter jobs."""

    TODAY = 'today'
    """Jobs created today."""
    YESTERDAY = 'yesterday'
    """Jobs created yesterday."""
    LAST_WEEK = 'lastWeek'
    """Jobs created in the last week."""
    LAST_MONTH = 'lastMonth'
    """Jobs created in the last month."""
    LAST_3_MONTHS = 'last3Months'
    """Jobs created in the last three months."""
    LAST_YEAR = 'lastYear'
    """Jobs created in the last year."""
    ALL = 'all'
    """No filter on the creation date."""


class LogPeriod(Enum):
    """Time window used to filter job log entries."""

    ALL_TIME = 'allTime'
    """No filter on the time."""
    LAST_HOUR = 'lastHour'
    """Entries of the last hour."""
    LAST_12_HOURS = 'last12Hours'
    """Entries of the last 12 hours."""
    LAST_24_HOURS = 'last24Hours'
    """Entries of the last 24 hours."""
    LAST_3_DAYS = 'last3Days'
    """Entries of the last three days."""
    LAST_WEEK = 'lastWeek'
    """Entries of the last week."""
    LAST_MONTH = 'lastMonth'
    """Entries of the last month."""


class JobStatus(Enum):
    """Status of a job."""

    CREATED = 'created'
    """The job exists and is not queued yet."""
    PENDING = 'pending'
    """The job waits in the queue."""
    RUNNING = 'running'
    """The solver is running."""
    PAUSED = 'paused'
    """The job is paused. The API does not pause jobs."""
    CANCELED = 'canceled'
    """The job was canceled before it completed."""
    COMPLETED = 'completed'
    """The job ended successfully."""
    FAILED = 'failed'
    """The job ended with an error."""


class JobResultType(Enum):
    """Layout of the result metadata of a job."""

    MATRIX = 'matrix'
    """Matrix data."""
    DEFAULT = 'default'
    """Generic result data."""
    PARALLEL_TEMPERING = 'parallelTempering'
    """Result of a parallel tempering solver."""


class JobTimelineEntry(QmzModel):
    """One entry of the timeline of a job."""

    name: JobStatus = Field(description='The status the entry refers to.')
    value: t.Union[datetime, float] = Field(
        description=(
            'Time of the status change. An aggregate entry holds a duration '
            'in hours instead.'
        ),
    )


class JobStatistics(QmzModel):
    """Time, cost and quota figures of a job."""

    usage_time: float = Field(default=0.0, description='Usage time in seconds.')
    pending_time: float = Field(default=0.0, description='Pending time in seconds.')
    running_time: float = Field(default=0.0, description='Running time in seconds.')
    quota_solver_time: float = Field(
        default=0.0,
        description='Solver time in seconds that the quota is computed from.',
    )
    cost_solver_time: float = Field(
        default=0.0,
        description='Solver time in seconds that the cost is computed from.',
    )
    solver_cost: float = Field(
        default=0.0, description='Solver cost in dollars per second.',
    )
    solver_usage_scale: float = Field(
        default=1.0, description='Scaling factor of the solver quota usage.',
    )
    backend_cost_scale: float = Field(
        default=1.0, description='Scaling factor of the backend cost.',
    )
    backend_usage_scale: float = Field(
        default=1.0, description='Scaling factor of the backend quota usage.',
    )
    total_cost: float = Field(
        default=0.0, description='Total cost of the job in dollars.',
    )
    total_quota_usage: int = Field(
        default=0, description='Total quota usage of the job.',
    )


class JobResultMetadataItem(QmzModel):
    """One named series of the result metadata of a job."""

    name: str = Field(description='The name of the item.')
    label: str = Field(description='The label of the item for display.')
    values: list[t.Union[float, str]] = Field(
        default=[],
        description='The data points of the item.',
    )


class JobResultMetadata(QmzModel):
    """Metadata of the result of a job."""

    type: JobResultType = Field(description='The layout of the items.')
    items: list[JobResultMetadataItem] = Field(
        default=[],
        description='The items of the result metadata.',
    )


class JobParameter(QmzModel):
    """Name and value of one solver parameter of a job."""

    name: str = Field(description='The name of the parameter.')
    value: t.Any = Field(description='The value of the parameter.')


class JobLogEntry(QmzModel):
    """One entry of the log of a job."""

    timestamp: t.Optional[datetime] = Field(
        default=None,
        description='The time the entry was recorded.',
    )
    category: LogCategory = Field(description='The category of the entry.')
    message: str = Field(description='The text of the entry.')

    def __str__(self) -> str:
        """Return the entry as one line with its time and category."""
        return f'{self.timestamp} [{self.category}] {self.message}'


class JobUpdate(QmzModel):
    """One status update of a job that the API streams."""

    statistics: JobStatistics = Field(
        description='Statistics about the job execution.',
    )
    timeline: list[JobTimelineEntry] = Field(
        description='Timeline of the job status changes.',
    )
    finished: bool = Field(
        default=False,
        description='True in the last update of the job.',
    )
    status: JobStatus = Field(description='The current status of the job.')
    status_message: t.Optional[str] = Field(
        default=None,
        description=(
            'Additional information about the job status. None when the '
            'API gives none.'
        ),
    )
    updated_at: datetime = Field(
        description='The date and time when the job was last updated.',
    )
    result_available: t.Optional[bool] = Field(
        default=None,
        description=(
            'Whether the job saved a result. A canceled job may have one. '
            'None when the API does not report it.'
        ),
    )


_TERMINAL_STATUSES = frozenset({'completed', 'failed', 'canceled'})
"""Final statuses. A job in one of them no longer changes."""


class Job(IdentifiedModel):
    """The data of a job on the QMZ platform.

    A job is one run of a solver on a file. `qmz_core.jobs.Job` adds the
    methods that reach the API.
    """

    created_at: datetime = Field(
        description='The date and time when the job was created.',
    )
    updated_at: datetime = Field(
        description='The date and time when the job was last updated.',
    )
    status: JobStatus = Field(
        description='The current status of the job.',
    )
    status_message: t.Optional[str] = Field(
        default=None,
        description=(
            'Additional information about the job status. None when the '
            'API gives none.'
        ),
    )
    result_available: t.Optional[bool] = Field(
        default=None,
        description=(
            'Whether the job saved a result. A canceled job may have one. '
            'None when the API does not report it.'
        ),
    )

    statistics: JobStatistics = Field(
        default_factory=JobStatistics,
        description='Statistics about the job execution.',
    )
    timeline: list[JobTimelineEntry] = Field(
        default_factory=list,
        description='Timeline of the job status changes.',
    )

    file: t.Optional[File] = Field(
        default=None,
        description=(
            'The file the job runs on. None when the API does not report it.'
        ),
    )

    @property
    def is_finished(self) -> bool:
        """Whether the job completed, failed or was canceled."""
        return self.status in _TERMINAL_STATUSES

    @property
    def has_result(self) -> bool:
        """Whether the job saved a result.

        A job whose `result_available` is None has a result only when it completed.
        """
        if self.result_available is None:
            return self.status == JobStatus.COMPLETED.value
        return self.result_available
