"""Data of the QMZ API as pydantic models.

The types hold data and reach no API. `qmz_core.jobs.Job`,
`qmz_core.files.File`, `qmz_core.problems.Problem` and
`qmz_core.api_keys.ApiKey` subclass the types of the same name and add the
methods that reach the API.
"""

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

from qmz_core.types.api_key import ApiKey
from qmz_core.types.file import File
from qmz_core.types.instance import (
    BiasesType,
    BiasType,
    CouplingsType,
    CouplingType,
    InstanceDict,
    InstanceLike,
    InstanceTuple,
    VariableType,
    VartypeLike,
)
from qmz_core.types.job import (
    CreationPeriod,
    Job,
    JobLogEntry,
    JobParameter,
    JobResultMetadata,
    JobResultMetadataItem,
    JobResultType,
    JobStatistics,
    JobStatus,
    JobTimelineEntry,
    JobUpdate,
    LogCategory,
    LogPeriod,
)
from qmz_core.types.problem import Problem
from qmz_core.types.result import ResultSampleSet

__all__ = [
    'ApiKey',
    'BiasType',
    'BiasesType',
    'CouplingType',
    'CouplingsType',
    'CreationPeriod',
    'File',
    'InstanceDict',
    'InstanceLike',
    'InstanceTuple',
    'Job',
    'JobLogEntry',
    'JobParameter',
    'JobResultMetadata',
    'JobResultMetadataItem',
    'JobResultType',
    'JobStatistics',
    'JobStatus',
    'JobTimelineEntry',
    'JobUpdate',
    'LogCategory',
    'LogPeriod',
    'Problem',
    'ResultSampleSet',
    'VariableType',
    'VartypeLike',
]
