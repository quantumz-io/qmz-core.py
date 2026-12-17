"""API key object, with the methods that reach the API."""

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

from qmz_core.client import get_current_client
from qmz_core.client._mixin import QmzAPIClientMixin
from qmz_core.client.api.resources.api_keys import DEFAULT_OVERLAP_SECONDS
from qmz_core.types import api_key as _types

__all__ = ['ApiKey']


class ApiKey(QmzAPIClientMixin, _types.ApiKey):
    """Description of an API key. It never holds the key itself.

    The class methods act on the key that the current client authenticates
    with. `ApiKeys` describes them and their errors.
    """

    @classmethod
    def retrieve_current(cls) -> ApiKey:
        """Return the description of the key that the current client sends."""
        return get_current_client().api_keys.retrieve_current()

    @classmethod
    def rotate_current(
        cls,
        *,
        overlap_seconds: int = DEFAULT_OVERLAP_SECONDS,
        apply: bool = True,
    ) -> str:
        """Replace the key that the current client sends. Return the new key.

        The API returns the new key only once. When ``apply`` is true the new
        key replaces the token in the client's config.
        `ApiKeys.rotate_current` describes the arguments.
        """
        return get_current_client().api_keys.rotate_current(
            overlap_seconds=overlap_seconds, apply=apply,
        )

    @classmethod
    def revoke_current(cls) -> None:
        """Revoke the key that the current client sends.

        The client's config keeps the revoked key. The API refuses the client's
        later requests.
        """
        get_current_client().api_keys.revoke_current()
