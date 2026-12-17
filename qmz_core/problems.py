"""Problem object, with the methods that reach the API."""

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

from qmz_core.client import get_current_client
from qmz_core.client._mixin import QmzAPIClientMixin
from qmz_core.types import problem as _types

if t.TYPE_CHECKING:
    from dimod.sampleset import SampleSet
    from typing_extensions import Self

    from qmz_core.files import File
    from qmz_core.types.instance import InstanceLike, VartypeLike


__all__ = ['Problem']


class Problem(QmzAPIClientMixin, _types.Problem):
    """A problem on the QMZ platform. A problem groups related files.

    The class methods create and read problems with the current client. An
    object read through a client uses that client. Any other object uses the
    current client.
    `Problems` and `Files` describe the errors.
    """

    @classmethod
    def create(cls, name: str) -> Problem:
        """Create a problem named ``name``."""
        return get_current_client().problems.create(name)

    @classmethod
    def retrieve(cls, problem_id: str) -> Problem:
        """Get a problem by its id."""
        return get_current_client().problems.retrieve(problem_id)

    @classmethod
    def list(cls, name: str | None = None, limit: int = 1000) -> list[Problem]:
        """Get the problems of the user. `Problems.list` describes the filters."""
        return get_current_client().problems.list(name, limit)

    def refresh(self) -> Self:
        """Read the problem again from the API and update this object in place.

        Returns:
            This problem.

        """
        self._update_from(self._get_client().problems.retrieve(self.id))
        return self

    def list_files(
        self, name: str | None = None, limit: int = 1000, *, exact: bool = False,
    ) -> list[File]:
        """Get the files of the problem. `Files.list` describes the filters."""
        return self._get_client().files.list(
            name, limit, exact=exact, problem_id=self.id,
        )

    def new_file(self, name: str, size: int) -> File:
        """Register a new file of the problem for `File.upload_content`.

        `Files.create` describes the arguments and the errors.
        """
        return self._get_client().files.create(name, size, problem_id=self.id)

    def find_file(self, name: str) -> File | None:
        """Get the file of the problem named ``name``, or None."""
        return self._get_client().files.find(name, problem_id=self.id)

    def upload_file(  # noqa: PLR0913
        self,
        instance: InstanceLike,
        *,
        name: str | None = None,
        vartype: VartypeLike | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> File:
        """Upload a model as a file of the problem.

        `Files.upload` describes the arguments.
        """
        return self._get_client().files.upload(
            instance,
            name=name,
            problem_id=self.id,
            vartype=vartype,
            init_state=init_state,
            force=force,
            upload_callback=upload_callback,
        )
