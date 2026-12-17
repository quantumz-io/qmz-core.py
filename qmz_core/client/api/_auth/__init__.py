"""Authentication of the requests to the QMZ API.

A client sends the API key of its config as a bearer token. Inside
`use_access_token` it sends the given access token instead. The credential goes
to the configured URL only. Without TLS it goes to this machine only.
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

from qmz_core.client.api._auth.access_token import use_access_token
from qmz_core.client.api._auth.bearer import BearerAuth
from qmz_core.client.api._auth.key_format import KEY_PREFIX, check_api_key

__all__ = [
    'KEY_PREFIX',
    'BearerAuth',
    'check_api_key',
    'use_access_token',
]
