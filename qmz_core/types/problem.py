"""Type of a problem."""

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

from __future__ import annotations

from datetime import datetime  # noqa: TC003  pydantic needs it at runtime

from pydantic import Field

from qmz_core.types._base import IdentifiedModel


class Problem(IdentifiedModel):
    """The data of a problem on the QMZ platform.

    A problem groups related files. `qmz_core.problems.Problem` adds the
    methods that reach the API.
    """

    name: str = Field(description='The name of the problem.')
    created_at: datetime = Field(
        description='The date and time when the problem was created.',
    )
    updated_at: datetime = Field(
        description='The date and time when the problem was last updated.',
    )
