"""Base classes of the types that mirror API payloads."""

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

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel


class QmzModel(BaseModel):
    """Base class of the types that mirror API payloads.

    Fields have snake case names and are also read from camel case keys. Unknown
    keys are ignored. An enum field holds the value of its member.
    """

    model_config = ConfigDict(
        extra='ignore',
        alias_generator=to_camel,
        use_enum_values=True,
        validate_by_name=True,
        validate_by_alias=True,
    )


class IdentifiedModel(QmzModel):
    """Base class of the types of the objects that have an id in the API.

    `id` is always frozen, also in a subclass that declares it anew with a
    default, such as the id of a solver or a backend. The model refuses to set
    or delete it whatever the ``frozen`` flag of the field says, which such a
    declaration resets.
    """

    id: str = Field(
        frozen=True,
        description='The id of the object in the API.',
    )

    def __setattr__(self, name: str, value: object) -> None:
        """Refuse to change ``id``, then set the attribute as pydantic does."""
        if name == 'id':
            raise _frozen_id_error(self, value)
        super().__setattr__(name, value)

    def __delattr__(self, name: str) -> None:
        """Refuse to delete ``id``, then delete the attribute as pydantic does."""
        if name == 'id':
            raise _frozen_id_error(self, None)
        super().__delattr__(name)

    def _update_from(self, other: IdentifiedModel) -> None:
        """Copy every field of this class except ``id`` from ``other``."""
        for name in type(self).model_fields:
            if name != 'id':
                setattr(self, name, getattr(other, name))


def _frozen_id_error(model: IdentifiedModel, value: object) -> ValidationError:
    """Return the error pydantic raises on assignment to a frozen field."""
    return ValidationError.from_exception_data(
        type(model).__name__,
        [{'type': 'frozen_field', 'loc': ('id',), 'input': value}],
    )
