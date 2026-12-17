"""Endpoints of the API key that the client authenticates with."""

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

from qmz_core.client.api.resources._base import APIResource, ResourceClient
from qmz_core.types.api_key import ApiKey

DEFAULT_OVERLAP_SECONDS = 24 * 60 * 60
"""Default time in seconds until the replaced key of a rotation expires."""

ApiKeyT = t.TypeVar('ApiKeyT', bound=ApiKey)


class ApiKeys(APIResource, t.Generic[ApiKeyT]):
    """The API key that the client authenticates with.

    The methods need an API key and fail under `use_access_token`. The API
    answers 403 to an access token and the client raises
    `PermissionDeniedError`.

    Example:
        >>> key = client.api_keys.retrieve_current()
        >>> print(key.expires_at)
        >>> new_key = client.api_keys.rotate_current()
        >>> store_in_secret_manager(new_key)

    """

    def __init__(self, client: ResourceClient, api_key_class: type[ApiKeyT]) -> None:
        """Create the resource of ``client`` that returns ``api_key_class``."""
        super().__init__(client)
        self._api_key_class = api_key_class

    def retrieve_current(self) -> ApiKeyT:
        """Return the description of the key that the client authenticates with.

        Raises:
            APIStatusError: The API refused the request.

        """
        response = self._http.get('api-keys/current')
        return self._parse(response, self._api_key_class)

    def rotate_current(
        self,
        *,
        overlap_seconds: int = DEFAULT_OVERLAP_SECONDS,
        apply: bool = True,
    ) -> str:
        """Replace the client's API key with a new one.

        The new key has the name, scopes and lifetime of the replaced one. The
        replaced key expires after ``overlap_seconds``. Other programs that hold
        it can switch to the new key in that time. The replaced key cannot be
        rotated again. A legacy key is replaced by a key of the current format that
        expires after 90 days.

        The API shows the new key in this response only. Store the returned
        value where the program reads its key from.

        Args:
            overlap_seconds: Time in seconds until the replaced key expires.
                Defaults to one day and is at most 7 days. Zero makes the
                replaced key expire at once.
            apply: Store the new key as the ``token`` of this client's config.
                The client's later requests then send the new key. Defaults to
                True.

        Returns:
            The new API key.

        Raises:
            APIStatusError: The API refused the request. The client raises
                `ConflictError` when the key was already rotated.

        """
        response = self._http.post(
            'api-keys/current/rotate',
            json={'overlapSeconds': overlap_seconds},
        )
        new_key: str = response.json()['apiKey']
        if apply:
            self._client.config.token = new_key
        return new_key

    def revoke_current(self) -> None:
        """Revoke the key that the client authenticates with.

        The key and every key rotated from it are revoked at once. Use it when
        the key may have leaked.

        The client's config keeps the revoked key. The API refuses the client's
        requests until a new ``token`` is set.

        Raises:
            APIStatusError: The API refused the request.

        """
        self._http.delete('api-keys/current')
