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

"""Atomic tests for qmz_core.backends."""

import pytest
from pydantic import ValidationError

from qmz_core.backends import BaseBackend, QmzAlice


def test_qmz_alice_is_a_backend_with_its_platform_id():
    backend = QmzAlice()
    assert isinstance(backend, BaseBackend)
    assert backend.id == 'a87c8e0c-c883-4d6a-8495-6cd55e95ed96'


def test_backend_id_is_frozen():
    backend = QmzAlice()
    with pytest.raises(ValidationError, match='frozen'):
        backend.id = 'other-backend'
    assert backend.id == 'a87c8e0c-c883-4d6a-8495-6cd55e95ed96'
