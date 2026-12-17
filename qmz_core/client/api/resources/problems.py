"""Endpoints of the problems."""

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
from qmz_core.types.problem import Problem

ProblemT = t.TypeVar('ProblemT', bound=Problem)


class Problems(APIResource, t.Generic[ProblemT]):
    """Problems of the user. A problem groups related files.

    Every method raises `APIStatusError` when the API refuses the request.
    """

    def __init__(self, client: ResourceClient, problem_class: type[ProblemT]) -> None:
        """Create the resource of ``client`` that returns ``problem_class``."""
        super().__init__(client)
        self._problem_class = problem_class

    def create(self, name: str) -> ProblemT:
        """Create a problem.

        Args:
            name: Name of the problem.

        Returns:
            The new problem.

        """
        response = self._http.post('problems', json={'name': name})
        return self._parse(response, self._problem_class)

    def retrieve(self, problem_id: str) -> ProblemT:
        """Get a problem by its id."""
        response = self._http.get(f'problems/{problem_id}')
        return self._parse(response, self._problem_class)

    def list(self, name: str | None = None, limit: int = 1000) -> list[ProblemT]:
        """Get the problems of the user.

        Args:
            name: Keep only the problems whose name contains this text.
            limit: Maximum number of problems to return.

        Returns:
            The matching problems.

        """
        params: dict[str, int | str] = {'_page': 1, '_limit': limit}
        if name:
            params['q'] = name
        response = self._http.get('problems', params=params)
        return self._parse_page(response, self._problem_class)
