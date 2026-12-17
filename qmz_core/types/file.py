"""Type of a file."""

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

import typing as t
from datetime import datetime  # noqa: TC003  pydantic needs it at runtime

from pydantic import Field

from qmz_core.types._base import IdentifiedModel


class File(IdentifiedModel):
    """The data of a file on the QMZ platform.

    A file holds one binary quadratic model. It belongs to a problem or is
    temporary. `qmz_core.files.File` adds the methods that reach the API.
    """

    name: str = Field(description='The name of the file.')
    size: int = Field(description='The size of the file in bytes.')
    uploaded_bytes: int = Field(
        description='The number of bytes that have been uploaded.',
    )
    problem_id: t.Optional[str] = Field(
        default=None,
        description=(
            'The id of the problem the file belongs to. None marks a temporary '
            'file. The API deletes temporary files after its retention period.'
        ),
    )
    created_at: datetime = Field(
        description='The date and time when the file was created.',
    )
    updated_at: t.Optional[datetime] = Field(
        default=None,
        description='The date and time when the file was updated.',
    )
    status: str = Field(description='The status of the file upload.')

    @property
    def is_temporary(self) -> bool:
        """Whether the file belongs to no problem."""
        return self.problem_id is None
