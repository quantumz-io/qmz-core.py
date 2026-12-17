"""Client of the QMZ API.

`Qmz` is the client. `use_client`, `get_current_client` and
`set_default_client` select the client that solvers and objects use.
`qmz_core.client.config` holds the options of a client.
`qmz_core.client.api.resources` holds the endpoints.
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

from qmz_core.client._context import (
    get_current_client,
    set_default_client,
    use_client,
)
from qmz_core.client._qmz import Qmz

__all__ = [
    'Qmz',
    'get_current_client',
    'set_default_client',
    'use_client',
]
