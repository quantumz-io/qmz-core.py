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

import warnings

from qmz_core.api_keys import ApiKey
from qmz_core.backends import BaseBackend, QmzAlice
from qmz_core.client import (
    Qmz,
    get_current_client,
    set_default_client,
    use_client,
)
from qmz_core.client.api._auth import use_access_token
from qmz_core.client.config import QMZConfig, load_config
from qmz_core.errors import (
    ApiKeyExpiryWarning,
    APIStatusError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    InternalServerError,
    JobCanceledWarning,
    NotFoundError,
    PermissionDeniedError,
    QmzError,
    RateLimitError,
    UnprocessableEntityError,
)
from qmz_core.files import File
from qmz_core.jobs import Job
from qmz_core.problems import Problem
from qmz_core.solvers import BaseParameters, BaseSolver
from qmz_core.types import JobStatus, JobUpdate, ResultSampleSet

try:
    from qmz_core._version import __version__
except ModuleNotFoundError as err:
    if err.name != 'qmz_core._version':
        raise
    warnings.warn(
        'qmz_core._version module not found. '
        'This may happen if the package is not installed properly. '
        "Using default version '0.0.0+unknown'.",
        ImportWarning,
        stacklevel=2,
    )
    __version__ = '0.0.0+unknown'

__all__ = [
    'APIStatusError',
    'ApiKey',
    'ApiKeyExpiryWarning',
    'AuthenticationError',
    'BadRequestError',
    'BaseBackend',
    'BaseParameters',
    'BaseSolver',
    'ConflictError',
    'File',
    'InternalServerError',
    'Job',
    'JobCanceledWarning',
    'JobStatus',
    'JobUpdate',
    'NotFoundError',
    'PermissionDeniedError',
    'Problem',
    'QMZConfig',
    'Qmz',
    'QmzAlice',
    'QmzError',
    'RateLimitError',
    'ResultSampleSet',
    'UnprocessableEntityError',
    'get_current_client',
    'load_config',
    'set_default_client',
    'use_access_token',
    'use_client',
]
