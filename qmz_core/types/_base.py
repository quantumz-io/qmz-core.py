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

from pydantic import BaseModel, ConfigDict, Field
from pydantic._internal._model_construction import ModelMetaclass
from pydantic.alias_generators import to_camel
from pydantic.fields import FieldInfo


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


class _FrozenIdMetaclass(ModelMetaclass):
    """Metaclass that keeps the `id` field of every class frozen.

    A plain default of `id` becomes ``Field(default, frozen=True)``. Creating a
    class raises `TypeError` when its `id` field is still not frozen. This
    happens for an `id` without a default or with a ``Field`` that does not set
    ``frozen=True``.
    """

    def __new__(
        mcs,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, object],
        **kwargs: object,
    ) -> type:
        """Freeze a plain default of `id` and check that `id` is frozen."""
        if 'id' in namespace and not isinstance(namespace['id'], FieldInfo):
            namespace['id'] = Field(namespace['id'], frozen=True)
        cls = super().__new__(mcs, name, bases, namespace, **kwargs)
        if not cls.__pydantic_fields__['id'].frozen:
            msg = (
                f'The id of {name} must be frozen. Give it a plain default or '
                'Field(frozen=True).'
            )
            raise TypeError(msg)
        return cls


class IdentifiedModel(QmzModel, metaclass=_FrozenIdMetaclass):
    """Base class of the types of the objects that have an id in the API.

    `id` is frozen in every subclass. A subclass that declares `id` again gives
    it a plain default or ``Field(frozen=True)``.
    """

    id: str = Field(
        frozen=True,
        description='The id of the object in the API.',
    )

    def _update_from(self, other: IdentifiedModel) -> None:
        """Copy every field of this class except ``id`` from ``other``."""
        for name in type(self).model_fields:
            if name != 'id':
                setattr(self, name, getattr(other, name))
