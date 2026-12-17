"""Configuration of a client of the QMZ API.

Every client holds one `QMZConfig`. `load_config` creates it from a traitlets
``Config``, a dict, a config file or the environment.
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

from qmz_core.client.config._config import QMZConfig
from qmz_core.client.config._loading import (
    ConfigLike,
    generate_py_config_file,
    load_config,
)

__all__ = [
    'ConfigLike',
    'QMZConfig',
    'generate_py_config_file',
    'load_config',
]
