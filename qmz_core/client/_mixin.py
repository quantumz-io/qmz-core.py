"""Base class of the objects that reach the API."""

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

from pydantic import BaseModel, PrivateAttr

from qmz_core.client._context import get_current_client
from qmz_core.client.api.resources._base import CLIENT_CONTEXT_KEY

if t.TYPE_CHECKING:
    from qmz_core.client._qmz import Qmz


class QmzAPIClientMixin(BaseModel):
    """Mixin that stores the client that the methods of an API object call.

    It adds no field and goes before the type in the bases, as in
    ``class Job(QmzAPIClientMixin, types.Job)``. It is a pydantic model because
    pydantic keeps the private attributes of models only.

    An object read through a client keeps that client. The resources of the
    client pass it in the validation context under ``CLIENT_CONTEXT_KEY``. Nested
    objects therefore keep it too. An object made from data in any other way
    stores no client. Each of its calls uses the client that
    `get_current_client` returns at that moment. Two objects are equal when
    their fields are equal. The client does not count.
    """

    _client: t.Optional[Qmz] = PrivateAttr(default=None)

    def model_post_init(self, context: t.Any, /) -> None:  # noqa: ANN401
        """Keep the client of the validation context."""
        super().model_post_init(context)
        if isinstance(context, dict) and CLIENT_CONTEXT_KEY in context:
            self._client = context[CLIENT_CONTEXT_KEY]

    def __eq__(self, other: object) -> bool:
        """Compare the fields. The private attributes do not count."""
        if not isinstance(other, QmzAPIClientMixin):
            return NotImplemented
        return type(self) is type(other) and self.__dict__ == other.__dict__

    __hash__ = None  # type: ignore[assignment]

    def _get_client(self) -> Qmz:
        """Return the client that read the object, or else the current client."""
        if self._client is not None:
            return self._client
        return get_current_client()
