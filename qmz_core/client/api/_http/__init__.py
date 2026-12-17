"""Connections of a client to the API and to the storage hosts.

`APIClient` sends the requests and opens the WebSockets of the API with the
credential. `StorageClient` reads and writes signed storage URLs without it.
Both raise `APIStatusError` for a status other than 2xx. The package does not
use the data types of the API.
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

from qmz_core.client.api._http.api_client import APIClient
from qmz_core.client.api._http.status_errors import (
    build_status_error,
    raise_for_status,
)
from qmz_core.client.api._http.storage_client import StorageClient
from qmz_core.client.api._http.timeouts import DEFAULT_TIMEOUT
from qmz_core.client.api._http.transport.tls import (
    convert_to_httpx_verify,
    convert_to_websocket_ssl,
)

__all__ = [
    'DEFAULT_TIMEOUT',
    'APIClient',
    'StorageClient',
    'build_status_error',
    'convert_to_httpx_verify',
    'convert_to_websocket_ssl',
    'raise_for_status',
]
