"""Type of the description of an API key."""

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

from pydantic import AliasChoices, Field

from qmz_core.types._base import IdentifiedModel


class ApiKey(IdentifiedModel):
    """Description of an API key. It never holds the key itself.

    `qmz_core.api_keys.ApiKey` adds the methods that reach the API.
    """

    name: t.Optional[str] = Field(default=None, description='The name of the key.')
    hint: str = Field(
        validation_alias=AliasChoices('apiKey', 'hint'),
        description='The key with all but its last characters masked.',
    )
    scopes: t.Optional[list[str]] = Field(
        default=None,
        description=('The scopes the key is limited to. '
                     'None means the key has every scope of the account.'),
    )
    status: str = Field(description='One of active, expired and revoked.')
    legacy: bool = Field(
        default=False,
        description='Whether the key has the legacy UUID format.',
    )
    created_at: datetime = Field(description='When the key was created.')
    last_used: t.Optional[datetime] = Field(
        default=None, description='When the key last authenticated a request.',
    )
    expires_at: t.Optional[datetime] = Field(
        default=None,
        description=('When the key expires. '
                     'None for a key that never expires.'),
    )
    replaced_by_id: t.Optional[str] = Field(
        default=None,
        description='The id of the key that replaced this one in a rotation.',
    )
