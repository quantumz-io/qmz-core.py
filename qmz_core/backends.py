"""Backends of the QMZ platform."""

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

from qmz_core.types._base import IdentifiedModel

__all__ = ['BaseBackend', 'QmzAlice']


class BaseBackend(IdentifiedModel):
    """Base class of the backends.

    A backend is the hardware that runs a job. A subclass sets `id` to the id of
    the backend in the API.
    """


class QmzAlice(BaseBackend):
    """Alice backend of the QMZ platform."""

    id: str = 'a87c8e0c-c883-4d6a-8495-6cd55e95ed96'
