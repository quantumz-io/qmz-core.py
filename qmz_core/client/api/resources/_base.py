"""Base class of the groups of endpoints of a client."""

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

import functools
import typing as t

from pydantic import BaseModel, TypeAdapter
from typing_extensions import TypedDict

if t.TYPE_CHECKING:
    import httpx

    from qmz_core.client.api._http import APIClient, StorageClient
    from qmz_core.client.config import QMZConfig

CLIENT_CONTEXT_KEY = 'qmz_client'
"""Key of the client in the pydantic validation context of a response."""

_T = t.TypeVar('_T', bound=BaseModel)
_V = t.TypeVar('_V')


_STRING_ADAPTER = TypeAdapter(str)


class _PaginatedResponse(TypedDict, t.Generic[_T]):
    data: list[_T]


@functools.cache
def _get_list_adapter(cls: type[_T]) -> TypeAdapter[list[_T]]:
    return TypeAdapter(list[cls])


@functools.cache
def _get_page_adapter(cls: type[_T]) -> TypeAdapter[_PaginatedResponse[_T]]:
    return TypeAdapter(_PaginatedResponse[cls])


class ResourceClient(t.Protocol):
    """The part of a client that its resources use."""

    config: QMZConfig
    """The options of the client."""

    _http: APIClient
    """The connection to the API."""

    _storage: StorageClient
    """The connection to the storage hosts."""


class APIResource:
    """Base class of the groups of endpoints of a client.

    A resource builds instances of the classes that its client gives it. The
    ``_parse*`` methods validate a response body with the client in the
    validation context under ``CLIENT_CONTEXT_KEY``. A `QmzAPIClientMixin` they
    return therefore keeps the client.
    """

    def __init__(self, client: ResourceClient) -> None:
        """Create the resource that sends its requests through ``client``."""
        self._client = client

    @property
    def _http(self) -> APIClient:
        """The connection of the client to the API."""
        return self._client._http  # noqa: SLF001

    @property
    def _storage(self) -> StorageClient:
        """The connection of the client to the storage hosts."""
        return self._client._storage  # noqa: SLF001

    def _validate(self, adapter: TypeAdapter[_V], response: httpx.Response) -> _V:
        """Validate the JSON body of ``response`` with ``adapter``."""
        return adapter.validate_json(
            response.content, context={CLIENT_CONTEXT_KEY: self._client},
        )

    def _parse(self, response: httpx.Response, cls: type[_T]) -> _T:
        """Return the object of the JSON body of ``response``."""
        return cls.model_validate_json(
            response.content, context={CLIENT_CONTEXT_KEY: self._client},
        )

    def _parse_list(self, response: httpx.Response, cls: type[_T]) -> list[_T]:
        """Return the objects of the JSON array in ``response``."""
        return self._validate(_get_list_adapter(cls), response)

    def _parse_page(self, response: httpx.Response, cls: type[_T]) -> list[_T]:
        """Return the objects of the page of a paginated response."""
        return self._validate(_get_page_adapter(cls), response)['data']

    def _parse_string(self, response: httpx.Response) -> str:
        """Return the JSON string that is the body of ``response``."""
        return self._validate(_STRING_ADAPTER, response)
