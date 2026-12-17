"""File object, with the methods that reach the API."""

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
from qmz_core.types import file as _types

if t.TYPE_CHECKING:
    from pathlib import Path

    from dimod import BinaryQuadraticModel
    from dimod.sampleset import SampleSet
    from typing_extensions import Self

    from qmz_core.problems import Problem
    from qmz_core.types.instance import (
        BiasesType,
        CouplingsType,
        InstanceLike,
        VartypeLike,
    )


__all__ = ['File']


def _get_problem_id(problem: Problem | None) -> str | None:
    """Return the id of ``problem``, or None for a temporary file."""
    return None if problem is None else problem.id


class File(QmzAPIClientMixin, _types.File):
    """A file on the QMZ platform.

    A file holds one binary quadratic model. It belongs to a problem or is
    temporary. The class methods create, upload and read files with the current
    client. They take the problem of a file as a `~qmz_core.problems.Problem`
    where `Files` takes its id. An object read through a client uses that
    client in the other methods. Any other object uses the current client.
    `Files` describes the errors of every method.
    """

    @classmethod
    def retrieve(cls, file_id: str) -> File:
        """Get a file by its id."""
        return get_current_client().files.retrieve(file_id)

    @classmethod
    def list(
        cls,
        name: str | None = None,
        limit: int = 1000,
        *,
        exact: bool = False,
        problem: Problem | None = None,
    ) -> list[File]:
        """Get files of the user. `Files.list` describes the filters."""
        return get_current_client().files.list(
            name, limit, exact=exact, problem_id=_get_problem_id(problem),
        )

    @classmethod
    def find(cls, name: str, *, problem: Problem | None = None) -> File | None:
        """Get a file by its exact name.

        Without ``problem`` only temporary files are searched. Returns None
        when no file has this name.
        """
        return get_current_client().files.find(
            name, problem_id=_get_problem_id(problem),
        )

    @classmethod
    def create(
        cls,
        name: str,
        size: int,
        *,
        problem: Problem | None = None,
        force: bool = False,
    ) -> File:
        """Register a new file for `upload_content`. `Files.create` describes it."""
        return get_current_client().files.create(
            name, size, problem_id=_get_problem_id(problem), force=force,
        )

    @classmethod
    def upload(  # noqa: PLR0913
        cls,
        instance: InstanceLike,
        *,
        name: str | None = None,
        problem: Problem | None = None,
        vartype: VartypeLike | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> File:
        """Upload a model in any supported form. `Files.upload` describes it."""
        return get_current_client().files.upload(
            instance,
            name=name,
            problem_id=_get_problem_id(problem),
            vartype=vartype,
            init_state=init_state,
            force=force,
            upload_callback=upload_callback,
        )

    @classmethod
    def upload_bqm(  # noqa: PLR0913
        cls,
        bqm: BinaryQuadraticModel,
        *,
        name: str | None = None,
        problem: Problem | None = None,
        vartype: VartypeLike | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> File:
        """Upload a dimod model. `Files.upload_bqm` describes it."""
        return get_current_client().files.upload_bqm(
            bqm,
            name=name,
            problem_id=_get_problem_id(problem),
            vartype=vartype,
            init_state=init_state,
            force=force,
            upload_callback=upload_callback,
        )

    @classmethod
    def upload_ising(  # noqa: PLR0913
        cls,
        biases: BiasesType,
        couplings: CouplingsType,
        *,
        name: str | None = None,
        problem: Problem | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        offset: float = 0.0,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> File:
        """Upload an Ising model. `Files.upload_ising` describes it."""
        return get_current_client().files.upload_ising(
            biases,
            couplings,
            name=name,
            problem_id=_get_problem_id(problem),
            init_state=init_state,
            force=force,
            offset=offset,
            upload_callback=upload_callback,
        )

    @classmethod
    def upload_qubo(  # noqa: PLR0913
        cls,
        biases: BiasesType,
        couplings: CouplingsType,
        *,
        name: str | None = None,
        problem: Problem | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        offset: float = 0.0,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> File:
        """Upload a QUBO model. `Files.upload_qubo` describes it."""
        return get_current_client().files.upload_qubo(
            biases,
            couplings,
            name=name,
            problem_id=_get_problem_id(problem),
            init_state=init_state,
            force=force,
            offset=offset,
            upload_callback=upload_callback,
        )

    @classmethod
    def upload_path(
        cls,
        path: Path | str,
        *,
        name: str | None = None,
        problem: Problem | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> File:
        """Upload a local file. `Files.upload_path` describes it."""
        return get_current_client().files.upload_path(
            path,
            name=name,
            problem_id=_get_problem_id(problem),
            force=force,
            upload_callback=upload_callback,
        )

    @classmethod
    def upload_io(  # noqa: PLR0913
        cls,
        data: t.BinaryIO,
        *,
        name: str | None = None,
        extension: str = 'h5',
        problem: Problem | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> File:
        """Upload a binary stream. `Files.upload_io` describes it."""
        return get_current_client().files.upload_io(
            data,
            name=name,
            extension=extension,
            problem_id=_get_problem_id(problem),
            force=force,
            upload_callback=upload_callback,
        )

    def refresh(self) -> Self:
        """Read the file again from the API and update this object in place.

        Returns:
            This file.

        """
        self._update_from(self._get_client().files.retrieve(self.id))
        return self

    def upload_content(
        self,
        content: t.IO[bytes],
        *,
        chunk_size: int = 1024 * 1024,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> Self:
        """Send the content of a file that `create` registered.

        `Files.upload_content` describes the arguments. This object is updated
        to the state of the file after the upload.

        Returns:
            This file.

        """
        uploaded = self._get_client().files.upload_content(
            self, content, chunk_size=chunk_size, upload_callback=upload_callback,
        )
        self._update_from(uploaded)
        return self

    def download(
        self, destination: t.IO[bytes], chunk_size: int = 1024 * 1024,
    ) -> None:
        """Download the content of the file into ``destination``.

        `Files.download` describes the arguments.
        """
        self._get_client().files.download(self, destination, chunk_size)

    def cancel_upload(self) -> None:
        """Cancel the upload of the file."""
        self._get_client().files.cancel_upload(self.id)

    def delete(self) -> None:
        """Delete the file and its content."""
        self._get_client().files.delete(self.id)
