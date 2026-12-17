"""Groups of endpoints of the QMZ API.

A `Qmz` client holds one instance of each as ``client.problems``,
``client.files``, ``client.jobs`` and ``client.api_keys``. A resource returns
instances of the classes that its client gives it. `Qmz` gives the classes of
`qmz_core.jobs`, `qmz_core.files`, `qmz_core.problems` and
`qmz_core.api_keys`.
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

from qmz_core.client.api.resources.api_keys import ApiKeys
from qmz_core.client.api.resources.files import Files
from qmz_core.client.api.resources.jobs import Jobs
from qmz_core.client.api.resources.problems import Problems

__all__ = [
    'ApiKeys',
    'Files',
    'Jobs',
    'Problems',
]
