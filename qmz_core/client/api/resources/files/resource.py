"""Endpoints of the files, and upload of models in every supported form."""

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

import os
import typing as t
from pathlib import Path
from tempfile import NamedTemporaryFile

from dimod import BinaryQuadraticModel
from dimod.vartypes import BINARY, SPIN, as_vartype

from qmz_core.client.api.resources.files._direct_upload import DirectFileUploads
from qmz_core.client.api.resources.files._hdf5 import hash_content, write_model
from qmz_core.client.api.resources.files._records import FileT

if t.TYPE_CHECKING:
    from dimod.sampleset import SampleSet

    from qmz_core.types.instance import (
        BiasesType,
        CouplingsType,
        InstanceDict,
        InstanceLike,
        InstanceTuple,
        VartypeLike,
    )


def _reject_upload_options(
    name: str | None, problem_id: str | None, *, force: bool,
) -> None:
    """Raise ValueError when ``name``, ``problem_id`` or ``force`` is given.

    A `File` is already uploaded. Its name and its problem are fixed.
    """
    given = [
        option
        for option, value in (
            ('name', name), ('problem_id', problem_id), ('force', force or None),
        )
        if value is not None
    ]
    if given:
        msg = (f'Cannot pass {", ".join(given)} with a File instance. The file is '
               'already uploaded.')
        raise ValueError(msg)


def _reject_vartype_and_init_state(
    kind: str, vartype: VartypeLike | None, init_state: SampleSet | None,
) -> None:
    """Raise ValueError when ``vartype`` or ``init_state`` is given.

    A `File` or an instance path holds stored content that fixes the variable
    domain and takes no initial states. ``kind`` names that instance in the message.
    """
    if init_state is not None:
        msg = f'Cannot pass init_state with {kind}. Its content is already stored.'
        raise ValueError(msg)
    if vartype is not None:
        msg = (f'Cannot pass vartype with {kind}. Its content already fixes '
               'the domain.')
        raise ValueError(msg)

class Files(DirectFileUploads[FileT]):
    """Files of the user. A file holds one binary quadratic model.

    A file belongs to a problem or is temporary. The API deletes temporary
    files after its retention period. Every method raises `APIStatusError` when
    the API refuses a request.

    The ``upload*`` methods create a file and send its content. When a
    completed file with the same name exists in the same problem, they return it
    and do not upload. Set ``force`` to upload again.

    An in-memory model is written to an HDF5 file before the upload. Biases and
    couplings that are all Python or NumPy integers are stored in the smallest
    integer type that holds them. Other values are stored as float64 when any
    value is a Python float or a NumPy float64, or a magnitude exceeds the
    float32 range. Values whose floats are all float32 are stored as float32.
    """

    def upload(  # noqa: PLR0913
        self,
        instance: InstanceLike,
        *,
        name: str | None = None,
        problem_id: str | None = None,
        vartype: VartypeLike | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> FileT:
        """Upload a model in any supported form.

        The form of ``instance`` selects the method. A
        `~qmz_core.types.File` is returned unchanged. A path goes to
        `upload_path` and a ``BinaryQuadraticModel`` to `upload_bqm`. A dictionary
        holds the keys ``biases`` and ``couplings`` and an optional ``vartype``. A
        tuple holds the biases and the couplings.

        Args:
            instance: The model.
            name: Name of the file. A path keeps a given name and defaults to
                its file name. For in-memory data a given name is cut before its
                first dot and ``.h5`` is appended. In-memory data defaults to the
                SHA-256 hash of its HDF5 content followed by ``.h5``.
            problem_id: Problem that the file belongs to. Without it the file is
                temporary.
            vartype: Variable domain of a dictionary or a tuple. The default is
                ``'SPIN'``. A ``vartype`` key of a dictionary sets the domain
                too. A ``BinaryQuadraticModel`` keeps its own domain by default
                and is converted when ``vartype`` differs from it. A
                `~qmz_core.types.File` or a path does not take it because its
                content already fixes the domain.
            init_state: Initial states in the domain of the model. A
                `~qmz_core.types.File` or a path does not take it.
            force: Upload the content again and replace a completed file with the
                same name.
            upload_callback: Called with the number of bytes of each uploaded
                part. A `~qmz_core.types.File` is returned without an upload, so
                the callback is not called.

        Returns:
            The file that holds the model.

        Raises:
            TypeError: ``instance`` has an unsupported type. The biases or the
                couplings have an unsupported type or shape. The two labels of a
                coupling cannot be compared. The shape of ``init_state`` does not
                fit the model.
            ValueError: ``vartype`` disagrees with the ``vartype`` key of a
                dictionary. ``vartype`` or ``init_state`` is given with a
                `~qmz_core.types.File` or a path. ``name``, ``problem_id`` or
                ``force`` is given with a `~qmz_core.types.File`. The model is
                empty. A coupling key does not have one or two variables. The
                two entries of a symmetric pair do not agree within the
                tolerances of `numpy.isclose`. The domain of ``init_state``
                differs from the
                domain of the model, or a model variable has no column in it.
                An upload URL has expired.
            FileNotFoundError: ``instance`` is a path that does not exist.
            ConflictError: A file with this name is still uploading. Without
                ``force`` a completed file with this name also conflicts.

        """
        if isinstance(instance, self._file_class):
            _reject_vartype_and_init_state('a File instance', vartype, init_state)
            _reject_upload_options(name, problem_id, force=force)
            return instance
        if isinstance(instance, (Path, str)):
            _reject_vartype_and_init_state('an instance path', vartype, init_state)
            return self.upload_path(
                instance,
                name=name,
                problem_id=problem_id,
                force=force,
                upload_callback=upload_callback,
            )
        if isinstance(instance, BinaryQuadraticModel):
            return self.upload_bqm(
                instance,
                name=name,
                problem_id=problem_id,
                vartype=vartype,
                init_state=init_state,
                force=force,
                upload_callback=upload_callback,
            )
        if isinstance(instance, dict):
            return self._upload_dict(
                instance,
                name=name,
                problem_id=problem_id,
                vartype=vartype,
                init_state=init_state,
                force=force,
                upload_callback=upload_callback,
            )
        if isinstance(instance, tuple):
            return self._upload_tuple(
                instance,
                name=name,
                problem_id=problem_id,
                vartype=vartype,
                init_state=init_state,
                force=force,
                upload_callback=upload_callback,
            )
        msg = (
            f'Unsupported instance type {type(instance)}. '
            'Expected a File, Path, str, dict, tuple or BinaryQuadraticModel.'
        )
        raise TypeError(msg)

    def _upload_dict(  # noqa: PLR0913
        self,
        data: InstanceDict,
        *,
        name: str | None,
        problem_id: str | None,
        vartype: VartypeLike | None,
        init_state: SampleSet | None,
        force: bool,
        upload_callback: t.Callable[[int], None] | None,
    ) -> FileT:
        if 'vartype' in data:
            data_vartype = as_vartype(data['vartype'])
            if vartype is not None and as_vartype(vartype) is not data_vartype:
                msg = (
                    f"vartype={as_vartype(vartype).name} conflicts with the "
                    f"instance's vartype={data_vartype.name}."
                )
                raise ValueError(msg)
            vartype = data_vartype
        return self._upload_quadratic(
            data['biases'],
            data['couplings'],
            vartype=SPIN if vartype is None else vartype,
            name=name,
            problem_id=problem_id,
            init_state=init_state,
            force=force,
            upload_callback=upload_callback,
        )

    def _upload_tuple(  # noqa: PLR0913
        self,
        data: InstanceTuple,
        *,
        name: str | None,
        problem_id: str | None,
        vartype: VartypeLike | None,
        init_state: SampleSet | None,
        force: bool,
        upload_callback: t.Callable[[int], None] | None,
    ) -> FileT:
        return self._upload_quadratic(
            data[0],
            data[1],
            vartype=SPIN if vartype is None else vartype,
            name=name,
            problem_id=problem_id,
            init_state=init_state,
            force=force,
            upload_callback=upload_callback,
        )

    def upload_bqm(  # noqa: PLR0913
        self,
        bqm: BinaryQuadraticModel,
        *,
        name: str | None = None,
        problem_id: str | None = None,
        vartype: VartypeLike | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> FileT:
        """Upload a dimod ``BinaryQuadraticModel``.

        The model is uploaded in its own variable domain with its offset. Its
        biases and couplings keep the precision of its dtype. A float64 model,
        the dimod default, is stored as float64 and a float32 model as float32.

        Args:
            bqm: The model.
            name: Name of the file. A given name is cut before its first dot and
                ``.h5`` is appended. The default is the SHA-256 hash of the HDF5
                content followed by ``.h5``.
            problem_id: Problem that the file belongs to. Without it the file is
                temporary.
            vartype: Variable domain to convert the model to before the upload.
                The default keeps the domain of the model.
            init_state: Initial states in the domain of the uploaded model.
            force: Upload the content again and replace a completed file with the
                same name.
            upload_callback: Called with the number of bytes of each uploaded
                part.

        Returns:
            The file that holds the model.

        Raises:
            TypeError: The two labels of a coupling cannot be compared. The
                shape of ``init_state`` does not fit the model.
            ValueError: The model is empty. The domain of ``init_state``
                differs from the domain of the uploaded model, or a model
                variable has no column in it. An upload URL has expired.
            ConflictError: A file with this name is still uploading. Without
                ``force`` a completed file with this name also conflicts.

        """
        if vartype is not None and as_vartype(vartype) is not bqm.vartype:
            bqm = bqm.change_vartype(as_vartype(vartype), inplace=False)
        return self._upload_quadratic(
            bqm.linear,
            bqm.quadratic,
            vartype=bqm.vartype,
            name=name,
            problem_id=problem_id,
            init_state=init_state,
            force=force,
            offset=bqm.offset,
            upload_callback=upload_callback,
        )

    def upload_ising(  # noqa: PLR0913
        self,
        biases: BiasesType,
        couplings: CouplingsType,
        *,
        name: str | None = None,
        problem_id: str | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        offset: float = 0.0,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> FileT:
        """Upload an Ising model.

        The energy is ``sum_i h_i s_i + sum_{i<j} J_ij s_i s_j + offset`` with
        ``s_i`` in {-1, +1}. A coupling ``(i, i)`` is a constant and is added to the
        offset.

        The model is written to a temporary HDF5 file that is uploaded and then
        deleted.

        Args:
            biases: The linear terms ``h``.
            couplings: The quadratic terms ``J``.
            name: Name of the file. A given name is cut before its first dot and
                ``.h5`` is appended. The default is the SHA-256 hash of the HDF5
                content followed by ``.h5``.
            problem_id: Problem that the file belongs to. Without it the file is
                temporary.
            init_state: Initial states. Their variable domain must be SPIN.
            force: Upload the content again and replace a completed file with the
                same name.
            offset: Constant energy term.
            upload_callback: Called with the number of bytes of each uploaded
                part.

        Returns:
            The file that holds the model.

        Raises:
            TypeError: The biases or the couplings have an unsupported type or
                shape. The two labels of a coupling cannot be compared. The
                shape of ``init_state`` does not fit the model.
            ValueError: The model is empty. A coupling key does not have one or
                two variables. The two entries of a symmetric pair do not agree
                within the tolerances of `numpy.isclose`. The domain of
                ``init_state`` is not SPIN, or
                a model variable has no column in it. An upload URL has expired.
            ConflictError: A file with this name is still uploading. Without
                ``force`` a completed file with this name also conflicts.

        """
        return self._upload_quadratic(
            biases,
            couplings,
            vartype=SPIN,
            name=name,
            problem_id=problem_id,
            init_state=init_state,
            force=force,
            offset=offset,
            upload_callback=upload_callback,
        )

    def upload_qubo(  # noqa: PLR0913
        self,
        biases: BiasesType,
        couplings: CouplingsType,
        *,
        name: str | None = None,
        problem_id: str | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        offset: float = 0.0,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> FileT:
        """Upload a QUBO model.

        The energy is ``sum_i q_i x_i + sum_{i<j} Q_ij x_i x_j + offset`` with
        ``x_i`` in {0, 1}. A coupling ``(i, i)`` is a linear term because
        ``x_i * x_i == x_i`` and is added to the bias of ``i``. A full QUBO matrix can
        therefore be passed as ``couplings`` with empty ``biases``.

        The model is written to a temporary HDF5 file that is uploaded and then
        deleted.

        Args:
            biases: The linear terms ``q``.
            couplings: The quadratic terms ``Q``.
            name: Name of the file. A given name is cut before its first dot and
                ``.h5`` is appended. The default is the SHA-256 hash of the HDF5
                content followed by ``.h5``.
            problem_id: Problem that the file belongs to. Without it the file is
                temporary.
            init_state: Initial states. Their variable domain must be BINARY.
            force: Upload the content again and replace a completed file with the
                same name.
            offset: Constant energy term.
            upload_callback: Called with the number of bytes of each uploaded
                part.

        Returns:
            The file that holds the model.

        Raises:
            TypeError: The biases or the couplings have an unsupported type or
                shape. The two labels of a coupling cannot be compared. The
                shape of ``init_state`` does not fit the model.
            ValueError: The model is empty. A coupling key does not have one or
                two variables. The two entries of a symmetric pair do not agree
                within the tolerances of `numpy.isclose`. The domain of
                ``init_state`` is not BINARY, or
                a model variable has no column in it. An upload URL has expired.
            ConflictError: A file with this name is still uploading. Without
                ``force`` a completed file with this name also conflicts.

        """
        return self._upload_quadratic(
            biases,
            couplings,
            vartype=BINARY,
            name=name,
            problem_id=problem_id,
            init_state=init_state,
            force=force,
            offset=offset,
            upload_callback=upload_callback,
        )

    def _upload_quadratic(  # noqa: PLR0913
        self,
        biases: BiasesType,
        couplings: CouplingsType,
        *,
        vartype: VartypeLike,
        name: str | None,
        problem_id: str | None,
        init_state: SampleSet | None,
        force: bool,
        offset: float = 0.0,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> FileT:
        """Write a binary quadratic model to HDF5 and upload it.

        A given ``name`` is cut before its first dot and ``.h5`` is appended.
        Without ``name`` the file is named after the SHA-256 hash of the HDF5
        content. A completed file with this name is returned without a new
        upload. Set ``force`` to upload again. The model goes through a temporary
        HDF5 file that is deleted at the end.
        """
        if name:
            if (ext_idx := name.find('.')) != -1:
                name = name[:ext_idx]
            name += '.h5'
            if not force and (file := self._find_completed(name, problem_id)):
                return file

        temp_file_path = None
        try:
            with NamedTemporaryFile(delete=False) as temp_file:
                temp_file_path = Path(temp_file.name)
                write_model(
                    temp_file,
                    biases,
                    couplings,
                    vartype=vartype,
                    init_state=init_state,
                    offset=offset,
                )
                temp_file.flush()
                temp_file_size = temp_file.seek(0, os.SEEK_END)
                temp_file.seek(0)
                name = name or (hash_content(temp_file) + '.h5')

            if not force and (file := self._find_completed(name, problem_id)):
                return file
            plan = self._request_upload_plan(
                name, temp_file_size, problem_id=problem_id, force=force,
            )
            return self._upload_direct(plan, temp_file_path, upload_callback)
        finally:
            if temp_file_path is not None:
                temp_file_path.unlink(missing_ok=True)

    def upload_path(
        self,
        path: Path | str,
        *,
        name: str | None = None,
        problem_id: str | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> FileT:
        """Upload a local file.

        Args:
            path: Path of the local file.
            name: Name of the file. The default is the file name of ``path``. It
                must end with a supported extension such as ``.h5``, ``.txt`` or
                ``.csv``.
            problem_id: Problem that the file belongs to. Without it the file is
                temporary.
            force: Upload the content again and replace a completed file with the
                same name.
            upload_callback: Called with the number of bytes of each uploaded
                part.

        Returns:
            The uploaded file.

        Raises:
            FileNotFoundError: ``path`` does not exist.
            ValueError: An upload URL has expired.
            ConflictError: A file with this name is still uploading. Without
                ``force`` a completed file with this name also conflicts.

        """
        path = Path(path)
        if not path.exists():
            msg = f'File {path} does not exist.'
            raise FileNotFoundError(msg)
        name = name or path.name
        if not force and (file := self._find_completed(name, problem_id)):
            return file
        plan = self._request_upload_plan(
            name, path.stat().st_size, problem_id=problem_id, force=force,
        )
        return self._upload_direct(plan, path, upload_callback)

    def upload_io(  # noqa: PLR0913
        self,
        data: t.BinaryIO,
        *,
        name: str | None = None,
        extension: str = 'h5',
        problem_id: str | None = None,
        force: bool = False,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> FileT:
        """Upload the content of a binary stream.

        Args:
            data: Seekable binary file object that holds the content.
            name: Name of the file. The default is the SHA-256 hash of the content.
            extension: Extension added to ``name`` when it has none. It tells the
                API the format of the content.
            problem_id: Problem that the file belongs to. Without it the file is
                temporary.
            force: Upload the content again and replace a completed file with the
                same name.
            upload_callback: Called with the number of bytes of each uploaded
                part.

        Returns:
            The uploaded file.

        Raises:
            ValueError: An upload URL has expired.
            ConflictError: A file with this name is still uploading. Without
                ``force`` a completed file with this name also conflicts.

        """
        if not name:
            data.seek(0)
            name = hash_content(data)
        if name.find('.') == -1:
            name += f'.{extension}'
        if not force and (file := self._find_completed(name, problem_id)):
            return file
        plan = self._request_upload_plan(
            name, data.seek(0, os.SEEK_END), problem_id=problem_id, force=force,
        )
        return self._upload_direct(plan, data, upload_callback)
