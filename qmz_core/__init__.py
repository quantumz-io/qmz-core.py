"""Core client of the QMZ platform API.

The modules form layers. Each one imports only from those below it.

- `qmz_core.solvers` and `qmz_core.backends` hold the base classes that
  solver SDKs subclass. The package defines no solver.
- `qmz_core.jobs`, `qmz_core.files`, `qmz_core.problems` and
  `qmz_core.api_keys` hold the objects. They subclass the plain types and
  add the methods that reach the API.
- `qmz_core.client` holds the client `Qmz` and its options. Its function
  `use_client` selects the client that solvers and objects use.
- `qmz_core.client.api.resources` holds the resources of a client, such as
  `Jobs` and `Files`.
- `qmz_core.types` holds the plain data and `qmz_core.errors` the
  errors and warnings.

Modules and packages whose name starts with an underscore are private. The
names in ``__all__`` of this package, of its top-level modules, of
`qmz_core.client` and of `qmz_core.client.config` keep their import
path between releases. The modules of `qmz_core.client.api` may move
between releases.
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
