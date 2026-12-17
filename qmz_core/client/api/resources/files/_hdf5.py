"""HDF5 layout of the models that the solvers read."""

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

import hashlib
import typing as t

import h5py
import numpy as np
from dimod.vartypes import BINARY, SPIN, Vartype, as_vartype
from dimod.views.quadratic import Linear, Quadratic

if t.TYPE_CHECKING:
    from dimod.sampleset import SampleSet

    from qmz_core.types.instance import (
        BiasesType,
        BiasType,
        CouplingsType,
        CouplingType,
        VariableType,
        VartypeLike,
    )

    class _NormalizedModel(t.TypedDict):
        biases: np.ndarray[tuple[int], np.dtype[np.number]]
        rows: np.ndarray[tuple[int], np.dtype[np.integer]]
        cols: np.ndarray[tuple[int], np.dtype[np.integer]]
        values: np.ndarray[tuple[int], np.dtype[np.number]]
        labels: np.ndarray[tuple[int], np.dtype[np.object_]]
        variables: list[VariableType]
        idx_dtype: np.dtype[np.integer]
        size: int
        offset: float
        vartype: Vartype


SPARSE_THRESHOLD = 0.15
"""The couplings are stored sparse when at least this fraction of them is zero."""

CHUNK_THRESHOLD = 1000
"""A dataset is stored in chunks when one of its axes is longer than this."""

VECTOR_CHUNK_LENGTH = 10_000
"""Chunk length of the biases, the labels and the sparse couplings."""

MATRIX_CHUNK_LENGTH = 1000
"""Chunk length along each axis of the dense couplings and the initial state."""

FLOAT32_ENERGY_LIMIT = 1e7
"""The initial energies are stored as float64 when their largest magnitude
reaches this value."""


def write_model(  # noqa: PLR0913
    file: t.IO,
    biases: BiasesType,
    couplings: CouplingsType,
    *,
    vartype: VartypeLike = SPIN,
    init_state: SampleSet | None = None,
    offset: float = 0.0,
) -> None:
    """Write a binary quadratic model in the HDF5 layout the solver reads.

    The model is the group ``Ising`` with the attributes ``sparsity``, ``type``
    and ``var_type`` and the datasets ``biases``, ``L`` and ``labels``. The group
    name is only a label. ``var_type`` carries the variable domain. Sparse
    couplings are a subgroup of type ``SparseMatrixCSC`` with the datasets ``I``,
    ``J``, ``V`` and ``dims``. Their indices are 1-based to match the solver.
    Dense couplings are one dataset.

    ``offset`` is a scalar dataset that is written only when it is not zero. The
    solver reads an absent dataset as zero and ignores attributes. Labels are
    stored as strings so that non-integer variables survive.

    An initial state is stored as the group ``Spectrum`` with the attributes
    ``type`` and ``var_type``. Without them the solver would read it as a SPIN
    spectrum. Its columns are matched to the model variables by label.

    A diagonal coupling is added to the offset for SPIN and to the bias for
    BINARY. The two entries of a symmetric pair must agree within the default
    tolerances of `numpy.isclose`. The first entry is kept. Integer data is
    stored in the smallest integer type that holds it. Other data is stored as
    float64 when any value is a Python float or a NumPy float64, or a magnitude
    exceeds the float32 range. Data whose floats are all float32 or narrower is
    stored as float32.

    Raises:
        ValueError: The variable domain of ``init_state`` differs from that of
            the model, or a model variable has no column in it. The model is
            empty. A coupling key does not have one or two variables. The two
            entries of a symmetric pair do not agree within the tolerances of
            `numpy.isclose`.
        TypeError: The shape of ``init_state`` does not fit the model. The
            biases or the couplings have an unsupported type or shape. The two
            labels of a coupling cannot be compared.

    """
    normalized = _normalize_model_inputs(
        biases, couplings, vartype=vartype, offset=offset,
    )
    spectrum = (
        None if init_state is None else _align_init_state(init_state, normalized)
    )

    # libver='latest' speeds up the writing of large files.
    with h5py.File(file, 'w', libver='latest') as hdf:
        group = hdf.require_group('Ising')
        group.attrs['type'] = 'BinaryQuadraticModel'
        group.attrs['var_type'] = normalized['vartype'].name
        if normalized['offset'] != 0.0:
            group.create_dataset('offset', data=float(normalized['offset']))
        group.create_dataset(
            'biases',
            data=normalized['biases'],
            chunks=_choose_chunk_shape(normalized['biases'], VECTOR_CHUNK_LENGTH),
        )
        group.create_dataset(
            'L', data=normalized['size'], dtype=normalized['idx_dtype'],
        )
        group.create_dataset(
            'labels',
            data=normalized['labels'],
            chunks=_choose_chunk_shape(normalized['labels'], VECTOR_CHUNK_LENGTH),
        )
        _write_couplings(group, normalized)
        if spectrum is not None:
            _write_spectrum(hdf, *spectrum, normalized)


def _align_init_state(
    init_state: SampleSet, normalized: _NormalizedModel,
) -> tuple[np.ndarray, np.ndarray]:
    """Return the states and the energies of ``init_state``.

    The state columns come in the order of the model variables.

    Raises:
        ValueError: The variable domain of ``init_state`` differs from that of
            the model, or a model variable has no column in it.
        TypeError: The shape of ``init_state`` does not fit the model.

    """
    var_type_name = normalized['vartype'].name
    if init_state.vartype is not normalized['vartype']:
        msg = (
            f"Initial SampleSet vartype {init_state.vartype.name} does not "
            f"match the model vartype {var_type_name}. Convert it with "
            f"init_state.change_vartype('{var_type_name}')."
        )
        raise ValueError(msg)

    states = init_state.record.sample
    energies = init_state.record.energy
    num_rep = energies.shape[0]
    size = normalized['size']
    if energies.shape != (num_rep,) or states.shape != (num_rep, size):
        msg = (
            'Initial SampleSet needs to have consistent size and fit the '
            f'instance. Its states have shape {states.shape} and its energies '
            f'shape {energies.shape}. The model has {size} variables.'
        )
        raise TypeError(msg)
    variables = normalized['variables']
    missing = [v for v in variables if v not in init_state.variables]
    if missing:
        msg = f'Initial SampleSet has no column for model variables {missing}.'
        raise ValueError(msg)
    # The SampleSet orders its columns independently of the model.
    states = states[:, [init_state.variables.index(v) for v in variables]]
    return states, energies


def _choose_chunk_shape(array: np.ndarray, max_length: int) -> tuple[int, ...] | None:
    """Return the chunk shape of the dataset of ``array``.

    Chunked datasets speed up the I/O of large models. An array is chunked when
    one of its axes is longer than `CHUNK_THRESHOLD`. A chunk then spans at most
    ``max_length`` entries along each axis. The function returns None when the
    dataset is stored contiguously.
    """
    if all(length <= CHUNK_THRESHOLD for length in array.shape):
        return None
    return tuple(min(length, max_length) for length in array.shape)


def _write_couplings(group: h5py.Group, normalized: _NormalizedModel) -> None:
    """Write the couplings of the model to ``group`` as a sparse or dense matrix.

    The matrix is sparse when at least `SPARSE_THRESHOLD` of its entries are
    zero.
    """
    size = normalized['size']
    idx_dtype = normalized['idx_dtype']
    rows = normalized['rows']
    cols = normalized['cols']
    values = normalized['values']

    total_entries = max(1, size * size)
    zero_fraction = (total_entries - len(values)) / total_entries
    if zero_fraction >= SPARSE_THRESHOLD:
        group.attrs['sparsity'] = 'sparse'
        couplings_group = group.create_group('couplings')
        couplings_group.attrs['type'] = 'SparseMatrixCSC'
        couplings_group.create_dataset(
            'dims',
            data=np.array([size, size], dtype=idx_dtype),
            dtype=idx_dtype,
        )
        for name, data in (('I', rows), ('J', cols), ('V', values)):
            couplings_group.create_dataset(
                name, data=data, chunks=_choose_chunk_shape(data, VECTOR_CHUNK_LENGTH),
            )
        return

    group.attrs['sparsity'] = 'dense'
    dense = np.zeros((size, size), dtype=values.dtype)
    # rows and cols are 1-based.
    if len(values):
        dense[rows - 1, cols - 1] = values
    group.create_dataset(
        'couplings',
        data=dense,
        dtype=dense.dtype,
        chunks=_choose_chunk_shape(dense, MATRIX_CHUNK_LENGTH),
    )


def _write_spectrum(
    hdf: h5py.File,
    states: np.ndarray,
    energies: np.ndarray,
    normalized: _NormalizedModel,
) -> None:
    """Write the initial states and their energies as the group ``Spectrum``."""
    spectrum = hdf.require_group('Spectrum')
    spectrum.attrs['type'] = 'Spectrum'
    spectrum.attrs['var_type'] = normalized['vartype'].name
    spectrum.create_dataset(
        'L', data=normalized['size'], dtype=normalized['idx_dtype'],
    )
    spectrum.create_dataset(
        'num_rep', data=np.array(energies.shape[0]), dtype=np.int64,
    )

    max_abs_energy = np.abs(energies).max() if len(energies) > 0 else 0.0
    energy_dtype = (
        np.float32 if max_abs_energy < FLOAT32_ENERGY_LIMIT else np.float64
    )
    spectrum.create_dataset(
        'energies',
        data=energies,
        dtype=energy_dtype,
        chunks=_choose_chunk_shape(energies, MATRIX_CHUNK_LENGTH),
    )
    spectrum.create_dataset(
        'states',
        data=states,
        dtype=np.int8,  # -1 and +1 for SPIN and 0 and 1 for BINARY
        chunks=_choose_chunk_shape(states, MATRIX_CHUNK_LENGTH),
    )


def _has_double_precision(value: object) -> bool:
    """Whether ``value`` is a float with more precision than ``float32``.

    A Python float and `numpy.float64` are double precision. So is a wider
    NumPy float.
    """
    if isinstance(value, np.floating):
        return value.dtype.itemsize > np.dtype(np.float32).itemsize
    return isinstance(value, float)


def _select_shared_dtype(
    values: np.ndarray,
    biases: np.ndarray,
    *,
    integral: bool,
    double: bool,
) -> np.dtype:
    """Return the dtype in which both arrays are stored.

    Integral data gets the smallest integer type that fits its range. Other data
    gets ``float64`` when ``double`` is true or a magnitude exceeds the
    ``float32`` range, and ``float32`` otherwise. ``double`` tells whether any
    input value is double precision. Two empty arrays give ``float32``.
    """
    populated = [array for array in (values, biases) if array.size]
    if not populated:
        return np.dtype(np.float32)

    low = min(float(array.min()) for array in populated)
    high = max(float(array.max()) for array in populated)

    if integral:
        candidates = (
            (np.uint8, np.uint16, np.uint32, np.uint64)
            if low >= 0
            else (np.int8, np.int16, np.int32, np.int64)
        )
        for candidate in candidates:
            info = np.iinfo(candidate)
            if info.min <= low and high <= info.max:
                return np.dtype(candidate)

    if double:
        return np.dtype(np.float64)
    magnitude = max(abs(low), abs(high))
    if np.isfinite(magnitude) and magnitude > float(np.finfo(np.float32).max):
        return np.dtype(np.float64)
    return np.dtype(np.float32)


def _sort_pair(
    u: VariableType, v: VariableType,
) -> tuple[VariableType, VariableType]:
    """Return the two labels of a coupling with the smaller one first.

    Raises:
        TypeError: The two labels cannot be compared.

    """
    try:
        is_reversed = v < u
    except TypeError as err:
        msg = (f'Coupling labels must be comparable. The pair ({u!r}, {v!r}) has '
               f'labels of types {type(u).__name__} and {type(v).__name__}.')
        raise TypeError(msg) from err
    return (v, u) if is_reversed else (u, v)


def _convert_biases(biases: BiasesType) -> dict[VariableType, BiasType]:
    """Return the biases as a dict from variable label to bias.

    An array or a list is labelled by position.

    Raises:
        TypeError: The biases have an unsupported type or are not
            one-dimensional.

    """
    if isinstance(biases, (Linear, dict)):
        return dict(biases)
    if isinstance(biases, (list, np.ndarray)):
        bias_array = np.asarray(biases)
        if bias_array.ndim != 1:
            msg = (
                'Biases array must be one-dimensional or a dict of labels and '
                'biases.'
            )
            raise TypeError(msg)
        return {i: bias_array[i] for i in range(len(bias_array))}
    msg = 'Unsupported bias type. Expected Linear, dict, list, or ndarray.'
    raise TypeError(msg)


def _convert_couplings(
    couplings: CouplingsType,
) -> tuple[
    list[tuple[tuple[VariableType, ...], CouplingType]], t.Iterable[VariableType],
]:
    """Return the couplings as key and value pairs, and the variables they imply.

    A matrix gives its nonzero entries keyed by position and implies one
    variable per row. A mapping gives its items and implies the variables of
    its keys in order of appearance.

    Raises:
        TypeError: The couplings have an unsupported type or are not a square
            matrix.

    """
    if isinstance(couplings, (Quadratic, dict)):
        items = list(couplings.items())
        return items, [i for key, _ in items for i in key]
    if isinstance(couplings, (list, np.ndarray)):
        coupling_array = np.asarray(couplings)
        if (
            coupling_array.ndim == 0
            or coupling_array.shape != (len(coupling_array),) * 2
        ):
            msg = 'Couplings array must be square.'
            raise TypeError(msg)
        nz_rows, nz_cols = np.nonzero(coupling_array)
        items = [
            ((i, j), coupling_array[i, j]) for i, j in zip(nz_rows, nz_cols)
        ]
        return items, range(len(coupling_array))
    msg = 'Unsupported coupling type. Expected Quadratic, dict, list, or ndarray.'
    raise TypeError(msg)


def _fold_couplings(
    coupling_items: list[tuple[tuple[VariableType, ...], CouplingType]],
    biases: dict[VariableType, BiasType],
    *,
    vartype: Vartype,
    offset: float,
) -> tuple[dict[tuple[VariableType, VariableType], CouplingType], float]:
    """Return the off-diagonal couplings by sorted label pair, and the offset.

    A diagonal coupling of SPIN is added to the returned offset. A diagonal
    coupling of BINARY is added to its bias in ``biases``. A variable that
    appears only in a coupling is added to ``biases`` with a zero bias.

    Raises:
        ValueError: A coupling key does not have one or two variables, or the
            two entries of a pair do not agree within the default tolerances
            of `numpy.isclose`. A pair that agrees keeps the first entry.
        TypeError: The two labels of a coupling cannot be compared.

    """
    couplings_dict: dict[tuple[VariableType, VariableType], CouplingType] = {}
    for key, val in coupling_items:
        if len(key) not in (1, 2):
            msg = f'Coupling key must have 1 or 2 elements. Key {key!r} has {len(key)}.'
            raise ValueError(msg)
        for i in key:
            biases.setdefault(i, 0)

        if len(key) == 1 or key[0] == key[1]:
            if vartype is BINARY:
                biases[key[0]] += val
            else:
                offset += float(val)
            continue

        canonical_key = _sort_pair(key[0], key[1])
        if canonical_key in couplings_dict:
            existing = couplings_dict[canonical_key]
            if not np.isclose(existing, val):
                u, v = canonical_key
                msg = (
                    f'Symmetric couplings contain mismatched values {existing} '
                    f'and {val} for pair ({u}, {v}).'
                )
                raise ValueError(msg)
        else:
            couplings_dict[canonical_key] = val
    return couplings_dict, offset


def _build_coupling_arrays(
    couplings_dict: dict[tuple[VariableType, VariableType], CouplingType],
    label_to_idx: dict[VariableType, int],
    idx_dtype: np.dtype[np.integer],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return the 1-based rows and columns and the values of both triangles.

    The entries are sorted in column-major order. The values are ``float``.
    """
    total_entries = 2 * len(couplings_dict)
    unsorted_rows = np.empty(total_entries, dtype=idx_dtype)
    unsorted_cols = np.empty(total_entries, dtype=idx_dtype)
    unsorted_values = np.empty(total_entries, dtype=float)

    for idx, ((u, v), val) in enumerate(couplings_dict.items()):
        i = label_to_idx[u]
        j = label_to_idx[v]
        unsorted_rows[2 * idx] = i + 1
        unsorted_cols[2 * idx] = j + 1
        unsorted_values[2 * idx] = val
        unsorted_rows[2 * idx + 1] = j + 1
        unsorted_cols[2 * idx + 1] = i + 1
        unsorted_values[2 * idx + 1] = val

    # SparseMatrixCSC needs column-major order.
    order = np.lexsort((unsorted_rows, unsorted_cols))
    return unsorted_rows[order], unsorted_cols[order], unsorted_values[order]


def _normalize_model_inputs(
    biases: BiasesType,
    couplings: CouplingsType,
    *,
    vartype: VartypeLike = SPIN,
    offset: float = 0.0,
) -> _NormalizedModel:
    """Convert the model inputs into the arrays that are written to HDF5.

    The variables take the order of ``BinaryQuadraticModel(biases, couplings)``.
    A variable that appears only in the couplings gets a zero bias. The labels
    are converted to strings.

    The couplings come out symmetric with a zero diagonal. The solver expects
    that form. A diagonal coupling ``(i, i)`` is folded the way dimod folds it.
    For SPIN it is added to the offset because ``s_i * s_i == 1``. For BINARY it
    is added to the bias of ``i`` because ``x_i * x_i == x_i``. The pairs are
    1-based and sorted in column-major order. The biases and the couplings
    share the dtype that `_select_shared_dtype` picks.

    Raises:
        TypeError: The biases or the couplings have an unsupported type or
            shape, or the two labels of a coupling cannot be compared.
        ValueError: The model is empty, a coupling key does not have one or
            two variables, or the two entries of a pair do not agree within
            the default tolerances of `numpy.isclose`.

    """
    vartype = as_vartype(vartype)
    biases_dict = _convert_biases(biases)
    coupling_items, coupling_variables = _convert_couplings(couplings)

    # Same variable order as BinaryQuadraticModel(biases, couplings). Results
    # can then be relabelled by position.
    if isinstance(biases, Linear) and isinstance(couplings, (Quadratic, dict)):
        coupling_variables = []
    biases_dict = {**dict.fromkeys(coupling_variables, 0), **biases_dict}

    couplings_dict, offset = _fold_couplings(
        coupling_items, biases_dict, vartype=vartype, offset=float(offset),
    )

    if not biases_dict:
        msg = 'Empty instance. The model has no variables.'
        raise ValueError(msg)

    label_to_idx = {label: idx for idx, label in enumerate(biases_dict.keys())}
    size = len(label_to_idx)

    # Every coupling is off-diagonal and stored in both triangles.
    total_entries = 2 * len(couplings_dict)

    idx_dtype: np.dtype[np.integer] = np.min_scalar_type(
        max(size, total_entries + 1),
    )

    rows_arr, cols_arr, sorted_values = _build_coupling_arrays(
        couplings_dict, label_to_idx, idx_dtype,
    )

    bias_vals = np.array(list(biases_dict.values()), dtype=float)

    # The solver builds a single BinaryQuadraticModel{T} out of the biases
    # and the couplings. Both must therefore be stored under one dtype.
    input_values = (*couplings_dict.values(), *biases_dict.values())
    shared_dtype = _select_shared_dtype(
        sorted_values,
        bias_vals,
        integral=all(isinstance(val, (int, np.integer)) for val in input_values),
        double=any(_has_double_precision(val) for val in input_values),
    )
    values_arr = sorted_values.astype(shared_dtype)
    bias_arr = bias_vals.astype(shared_dtype)

    labels = np.array(
        [str(label) for label in biases_dict],
        dtype=h5py.string_dtype('utf-8'),
    )

    return {
        'biases': bias_arr,
        'rows': rows_arr,
        'cols': cols_arr,
        'values': values_arr,
        'labels': labels,
        'variables': list(biases_dict.keys()),
        'idx_dtype': idx_dtype,
        'size': size,
        'offset': offset,
        'vartype': vartype,
    }


def hash_content(file: t.IO[bytes], chunk_size: int = 1024) -> str:
    """Return the hexadecimal SHA-256 hash of the remaining content of ``file``.

    Args:
        file: Binary file object to read from.
        chunk_size: Size in bytes of the chunks read from the file.

    """
    hasher = hashlib.sha256()
    while chunk := file.read(chunk_size):
        hasher.update(chunk)
    return hasher.hexdigest()
