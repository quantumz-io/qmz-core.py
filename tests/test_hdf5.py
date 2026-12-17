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

"""Atomic tests for qmz_core.client.api.resources.files._hdf5."""

from __future__ import annotations

import hashlib
import io

import dimod
import h5py
import numpy as np
import pytest
from dimod import BinaryQuadraticModel
from dimod.sampleset import SampleSet

from conftest import write_result_h5
from qmz_core import ResultSampleSet
from qmz_core.client.api.resources.files import _hdf5 as hdf5


class TestNormalizeModelInputs:
    def test_dict_inputs_keep_labels_and_mirror_couplings(self):
        normalized = hdf5._normalize_model_inputs(
            {'a': 1.0, 'b': -2.0}, {('a', 'b'): 0.5},
        )
        assert normalized['size'] == 2
        assert list(normalized['labels']) == ['a', 'b']
        assert normalized['biases'].tolist() == [1.0, -2.0]
        entries = set(
            zip(
                normalized['rows'].tolist(),
                normalized['cols'].tolist(),
                normalized['values'].tolist(),
            ),
        )
        assert entries == {(1, 2, 0.5), (2, 1, 0.5)}

    def test_array_inputs_extract_nonzeros(self):
        couplings = np.array([[0.0, 2.0], [2.0, 0.0]])
        normalized = hdf5._normalize_model_inputs([0.5, -0.5], couplings)
        entries = set(
            zip(normalized['rows'].tolist(), normalized['cols'].tolist()),
        )
        assert entries == {(1, 2), (2, 1)}

    def test_entries_are_in_column_major_order(self):
        couplings = {('a', 'b'): 1.0, ('a', 'c'): 2.0, ('b', 'c'): 3.0}
        normalized = hdf5._normalize_model_inputs(
            {'a': 0, 'b': 0, 'c': 0}, couplings,
        )
        cols = normalized['cols'].tolist()
        rows = normalized['rows'].tolist()
        assert cols == sorted(cols)
        # Rows ascend within a column.
        for c in set(cols):
            in_col = [r for r, cc in zip(rows, cols) if cc == c]
            assert in_col == sorted(in_col)

    def test_spin_diagonal_folds_into_offset(self):
        # s_i * s_i == 1, so a diagonal coupling is a constant.
        one_elem = hdf5._normalize_model_inputs({0: 0.5}, {(0,): 2.0}, offset=1.0)
        pair_elem = hdf5._normalize_model_inputs({0: 0.5}, {(0, 0): 2.0}, offset=1.0)
        for normalized in (one_elem, pair_elem):
            assert normalized['vartype'] is dimod.SPIN
            assert normalized['values'].tolist() == []
            assert normalized['biases'].tolist() == [0.5]
            assert normalized['offset'] == 3.0

    def test_binary_diagonal_folds_into_biases(self):
        # x_i * x_i == x_i, so a diagonal coupling is a linear term.
        one_elem = hdf5._normalize_model_inputs(
            {0: 0.5}, {(0,): 2.0}, vartype='BINARY',
        )
        pair_elem = hdf5._normalize_model_inputs(
            {0: 0.5}, {(0, 0): 2.0}, vartype=dimod.BINARY,
        )
        for normalized in (one_elem, pair_elem):
            assert normalized['vartype'] is dimod.BINARY
            assert normalized['values'].tolist() == []
            assert normalized['biases'].tolist() == [2.5]
            assert normalized['offset'] == 0.0

    def test_full_qubo_matrix_matches_dimod(self):
        # With empty biases the diagonal of a full Q matrix is the linear part.
        Q = np.array([[-1.0, 2.0], [2.0, -3.0]])
        normalized = hdf5._normalize_model_inputs({}, Q, vartype='BINARY')
        bqm = BinaryQuadraticModel.from_qubo({(0, 0): -1.0, (0, 1): 2.0, (1, 1): -3.0})
        assert normalized['biases'].tolist() == [bqm.linear[0], bqm.linear[1]]
        entries = set(
            zip(
                normalized['rows'].tolist(),
                normalized['cols'].tolist(),
                normalized['values'].tolist(),
            ),
        )
        assert entries == {(1, 2, 2.0), (2, 1, 2.0)}

    def test_diagonal_entries_accumulate(self):
        normalized = hdf5._normalize_model_inputs(
            {}, {(0,): 1.0, (0, 0): 2.0}, vartype='BINARY',
        )
        assert normalized['biases'].tolist() == [3.0]

    def test_invalid_vartype_raises(self):
        with pytest.raises(TypeError):
            hdf5._normalize_model_inputs({0: 1.0}, {}, vartype='QUBIT')

    def test_couplings_extend_biases_with_zeros(self):
        normalized = hdf5._normalize_model_inputs({}, {('x', 'y'): 1.0})
        assert normalized['size'] == 2
        assert normalized['biases'].tolist() == [0.0, 0.0]

    def test_symmetric_mismatch_raises(self):
        couplings = np.array([[0.0, 1.0], [2.0, 0.0]])
        with pytest.raises(ValueError, match='mismatched values'):
            hdf5._normalize_model_inputs([0.0, 0.0], couplings)

    def test_matching_symmetric_couplings_are_accepted(self):
        normalized = hdf5._normalize_model_inputs(
            {0: 0.0, 1: 0.0}, {(0, 1): 1.0, (1, 0): 1.0},
        )
        assert len(normalized['values']) == 2

    def test_empty_instance_raises(self):
        with pytest.raises(ValueError, match='Empty instance'):
            hdf5._normalize_model_inputs({}, {})

    def test_bad_shapes_raise(self):
        with pytest.raises(TypeError, match='one-dimensional'):
            hdf5._normalize_model_inputs(np.zeros((2, 2)), {})
        with pytest.raises(TypeError, match='square'):
            hdf5._normalize_model_inputs([0.0], np.zeros((1, 2)))
        with pytest.raises(TypeError, match='Unsupported bias type'):
            hdf5._normalize_model_inputs('nope', {})
        with pytest.raises(TypeError, match='Unsupported coupling type'):
            hdf5._normalize_model_inputs({0: 1.0}, 'nope')

    def test_long_coupling_key_raises(self):
        with pytest.raises(ValueError, match='1 or 2 elements'):
            hdf5._normalize_model_inputs({0: 0.0}, {(0, 1, 2): 1.0})

    def test_offset_is_carried(self):
        normalized = hdf5._normalize_model_inputs({0: 1.0}, {}, offset=2.5)
        assert normalized['offset'] == 2.5

    def test_single_element_key_extends_biases(self):
        normalized = hdf5._normalize_model_inputs({}, {('z',): 1.0})
        assert list(normalized['labels']) == ['z']
        assert normalized['biases'].tolist() == [0.0]

    @pytest.mark.parametrize(
        ('biases', 'couplings'),
        [
            ({'b': 1.0, 'a': 2.0}, {('c', 'a'): 1.0}),
            ({'a': 1.0, 'b': 2.0, 'c': 0.5}, {('c', 'a'): 1.0, ('b', 'c'): 1.0}),
            ([1.0, 2.0], {(3, 0): 1.0}),
            ({}, {(2, 0): 1.0, (1, 0): 1.0}),
        ],
    )
    @pytest.mark.parametrize('vartype', ['SPIN', 'BINARY'])
    def test_variable_order_matches_dimod(self, biases, couplings, vartype):
        normalized = hdf5._normalize_model_inputs(biases, couplings, vartype=vartype)
        bqm = BinaryQuadraticModel(biases, couplings, vartype)
        assert normalized['variables'] == list(bqm.variables)

    @pytest.mark.parametrize('biases', [[], [1.0], [1.0, 0.0, 2.0, 0.5], {2: 1.0}])
    @pytest.mark.parametrize('vartype', ['SPIN', 'BINARY'])
    def test_matrix_variable_order_matches_dimod(self, biases, vartype):
        # Variable 3 has no coupling and variable 1 couples only to itself.
        Q = np.array([
            [1.0, 0.0, -2.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [-2.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 0.0],
        ])
        normalized = hdf5._normalize_model_inputs(biases, Q, vartype=vartype)
        bqm = BinaryQuadraticModel(biases, Q, vartype)
        assert normalized['variables'] == list(bqm.variables) == [0, 1, 2, 3]
        assert normalized['size'] == 4

    @pytest.mark.parametrize('dtype', [np.float32, np.float64])
    def test_bqm_is_stored_in_its_own_dtype(self, dtype):
        bqm = BinaryQuadraticModel(
            {'a': 0.1}, {('a', 'b'): 0.3}, 0, 'SPIN', dtype=dtype,
        )
        normalized = hdf5._normalize_model_inputs(bqm.linear, bqm.quadratic)
        assert normalized['biases'].dtype == np.dtype(dtype)
        assert normalized['values'].dtype == np.dtype(dtype)
        assert normalized['biases'][0] == bqm.linear['a']
        assert normalized['values'][0] == bqm.quadratic[('a', 'b')]

    def test_bqm_views_keep_bqm_variable_order(self):
        bqm = BinaryQuadraticModel('SPIN')
        bqm.add_linear_from({'a': 1.0, 'b': 0.0, 'c': 0.0})
        bqm.add_quadratic('c', 'a', 1.0)
        normalized = hdf5._normalize_model_inputs(bqm.linear, bqm.quadratic)
        assert normalized['variables'] == list(bqm.variables) == ['a', 'b', 'c']

    def test_select_shared_dtype_empty_defaults_to_float32(self):
        dtype = hdf5._select_shared_dtype(
            np.array([]), np.array([]), integral=True, double=False,
        )
        assert dtype == np.dtype(np.float32)

    @pytest.mark.parametrize(
        ('biases', 'couplings', 'expected'),
        [
            ({0: 1, 1: 2}, {(0, 1): 3}, np.uint8),
            ({0: -1, 1: 2}, {(0, 1): 3}, np.int8),
            ({0: 1, 1: 300}, {(0, 1): 3}, np.uint16),
            ({0: 0.5, 1: 2.0}, {(0, 1): 3.0}, np.float64),
            ({0: np.float32(0.5), 1: 2}, {(0, 1): np.float32(3)}, np.float32),
            ({0: np.float32(0.5), 1: 2}, {(0, 1): 3.0}, np.float64),
            (np.array([0.5, 2.0], np.float32), np.zeros((2, 2), np.float32),
             np.float32),
            (np.array([0.5, 2.0]), np.zeros((2, 2)), np.float64),
            ({0: 2**200, 1: 0}, {(0, 1): np.float32(1)}, np.float64),
        ],
    )
    def test_biases_and_couplings_share_the_smallest_fitting_dtype(
        self, biases, couplings, expected,
    ):
        normalized = hdf5._normalize_model_inputs(biases, couplings)
        assert normalized['values'].dtype == np.dtype(expected)
        assert normalized['biases'].dtype == np.dtype(expected)


class TestWriteModel:
    def _write_model_file(self, tmp_path, biases, couplings, **kwargs):
        path = tmp_path / 'instance.h5'
        # h5py needs a handle open for reading and writing.
        with path.open('wb+') as f:
            hdf5.write_model(f, biases, couplings, **kwargs)
        return path

    def test_sparse_model_is_stored_as_csc_triplets(self, tmp_path):
        path = self._write_model_file(
            tmp_path, {'a': 1.0, 'b': -1.0}, {('a', 'b'): 0.5}, offset=1.5,
        )
        with h5py.File(path, 'r') as hdf:
            ising = hdf['Ising']
            assert ising.attrs['sparsity'] == 'sparse'
            assert ising.attrs['type'] == 'BinaryQuadraticModel'
            assert ising.attrs['var_type'] == 'SPIN'
            # The solver reads the offset from a dataset and not from an attribute.
            assert 'offset' not in ising.attrs
            assert ising['offset'][()] == 1.5
            assert ising['offset'].shape == ()
            assert ising['L'][()] == 2
            assert ising['biases'][:].tolist() == [1.0, -1.0]
            assert [
                label.decode() if isinstance(label, bytes) else label
                for label in ising['labels'].asstr()[:]
            ] == ['a', 'b']
            label_type = h5py.check_string_dtype(ising['labels'].dtype)
            assert (label_type.encoding, label_type.length) == ('utf-8', None)
            couplings = ising['couplings']
            assert couplings.attrs['type'] == 'SparseMatrixCSC'
            assert couplings['dims'][:].tolist() == [2, 2]
            triplets = set(
                zip(
                    couplings['I'][:].tolist(),
                    couplings['J'][:].tolist(),
                    couplings['V'][:].tolist(),
                ),
            )
            assert triplets == {(1, 2, 0.5), (2, 1, 0.5)}

    def test_dense_model_is_stored_as_a_matrix(self, tmp_path):
        # In seven fully coupled variables only the diagonal is zero. That
        # share of zeros is below the sparsity threshold.
        n = 7
        couplings = np.ones((n, n)) - np.eye(n)
        path = self._write_model_file(tmp_path, np.zeros(n), couplings)
        with h5py.File(path, 'r') as hdf:
            ising = hdf['Ising']
            assert ising.attrs['sparsity'] == 'dense'
            dense = ising['couplings'][:]
            assert dense.tolist() == couplings.tolist()

    def test_zero_offset_writes_no_dataset(self, tmp_path):
        path = self._write_model_file(tmp_path, {0: 1.0, 1: -1.0}, {(0, 1): 0.5})
        with h5py.File(path, 'r') as hdf:
            assert 'offset' not in hdf['Ising']
            assert 'offset' not in hdf['Ising'].attrs

    def test_binary_model_stores_its_var_type_and_no_spectrum(self, tmp_path):
        path = self._write_model_file(
            tmp_path,
            {0: 1.0, 1: -1.0},
            {(0, 1): 0.5},
            vartype='BINARY',
            offset=-2.0,
        )
        with h5py.File(path, 'r') as hdf:
            ising = hdf['Ising']
            assert ising.attrs['var_type'] == 'BINARY'
            assert ising.attrs['type'] == 'BinaryQuadraticModel'
            assert ising['offset'][()] == -2.0
            assert 'Spectrum' not in hdf

    def test_init_state_is_stored_as_a_spin_spectrum(self, tmp_path):
        states = np.array([[1, -1], [-1, 1]], dtype=np.int8)
        init_state = SampleSet.from_samples(
            states, energy=[-1.0, -1.0], vartype='SPIN',
        )
        path = self._write_model_file(
            tmp_path,
            {0: 0.0, 1: 0.0},
            {(0, 1): 1.0},
            init_state=init_state,
        )
        with h5py.File(path, 'r') as hdf:
            spectrum = hdf['Spectrum']
            assert spectrum.attrs['type'] == 'Spectrum'
            assert spectrum.attrs['var_type'] == 'SPIN'
            assert spectrum['L'][()] == 2
            assert spectrum['num_rep'][()] == 2
            assert spectrum['energies'].dtype == np.float32
            assert spectrum['states'].dtype == np.int8
            assert spectrum['states'][:].tolist() == states.tolist()

    def test_binary_init_state_is_stored_as_a_binary_spectrum(self, tmp_path):
        states = np.array([[1, 0], [0, 1]], dtype=np.int8)
        init_state = SampleSet.from_samples(
            states, energy=[0.0, 0.0], vartype='BINARY',
        )
        path = self._write_model_file(
            tmp_path,
            {0: 0.0, 1: 0.0},
            {(0, 1): 1.0},
            vartype='BINARY',
            init_state=init_state,
        )
        with h5py.File(path, 'r') as hdf:
            spectrum = hdf['Spectrum']
            assert spectrum.attrs['var_type'] == 'BINARY'
            assert spectrum['states'][:].tolist() == states.tolist()

    def test_init_state_columns_follow_model_labels(self, tmp_path):
        init_state = SampleSet.from_samples(
            {'a': 1, 'b': -1}, energy=[0.0], vartype='SPIN',
        )
        path = self._write_model_file(
            tmp_path,
            {'b': 0.0, 'a': 0.0},
            {('b', 'a'): 1.0},
            init_state=init_state,
        )
        with h5py.File(path, 'r') as hdf:
            labels = hdf['Ising']['labels'].asstr()[:].tolist()
            states = hdf['Spectrum']['states'][0].tolist()
        assert labels != list(init_state.variables)
        assert dict(zip(labels, states)) == {'a': 1, 'b': -1}

    def test_result_relabelled_by_position_warm_starts_its_model(self, tmp_path):
        biases = {'b': 0.0, 'a': 0.0}
        couplings = {('c', 'a'): 1.0}
        bqm = BinaryQuadraticModel(biases, couplings, 'SPIN')
        states = [[1, 1, -1]]
        # The solver returns the columns in upload order, labelled with the
        # uploaded labels as strings.
        labels = hdf5._normalize_model_inputs(biases, couplings)['labels']
        result = SampleSet.from_samples(
            (states, list(labels)), vartype='SPIN', energy=[0.0], sort_labels=False,
        )
        init_state = result.relabel_variables(
            dict(zip(result.variables, bqm.variables)), inplace=False,
        )
        path = self._write_model_file(
            tmp_path, biases, couplings, init_state=init_state,
        )
        with h5py.File(path, 'r') as hdf:
            assert hdf['Spectrum']['states'][:].tolist() == states

    @pytest.mark.parametrize(
        ('biases', 'couplings'),
        [
            ({'b': 0.0, 'a': 0.0}, {('c', 'a'): 1.0}),
            ([0.0, 0.0], {(3, 0): 1.0}),
        ],
    )
    def test_hdf5_result_relabelled_by_position_matches_model(
        self, tmp_path, biases, couplings,
    ):
        bqm = BinaryQuadraticModel(biases, couplings, 'SPIN')
        labels = hdf5._normalize_model_inputs(biases, couplings)['labels']
        states = [[1, 1, -1], [-1, 1, 1]]
        result_path = tmp_path / 'result.h5'
        write_result_h5(
            result_path,
            states=states,
            energies=[0.0, 1.0],
            metadata={},
            labels=np.array(list(labels), dtype=h5py.string_dtype()),
        )
        with h5py.File(result_path, 'r') as hdf:
            result = ResultSampleSet.from_result(hdf)
        result = result.relabel_variables(
            dict(zip(result.variables, bqm.variables)), inplace=False,
        )

        rows = [[sample[v] for v in bqm.variables] for sample in result.samples()]
        assert sorted(rows) == sorted(states)
        path = self._write_model_file(tmp_path, biases, couplings, init_state=result)
        with h5py.File(path, 'r') as hdf:
            assert sorted(hdf['Spectrum']['states'][:].tolist()) == sorted(states)

    def test_non_comparable_coupling_labels_raise(self, tmp_path):
        with pytest.raises(TypeError, match=r'comparable.*str.*int'):
            self._write_model_file(tmp_path, {}, {('a', 1): 1.0})

    def test_init_state_missing_label_raises(self, tmp_path):
        init_state = SampleSet.from_samples(
            {'a': 1, 'c': -1}, energy=[0.0], vartype='SPIN',
        )
        with pytest.raises(ValueError, match=r"no column for model variables \['b'\]"):
            self._write_model_file(
                tmp_path,
                {'a': 0.0, 'b': 0.0},
                {('a', 'b'): 1.0},
                init_state=init_state,
            )

    def test_init_state_vartype_mismatch_raises(self, tmp_path):
        init_state = SampleSet.from_samples(
            np.array([[1, -1]], dtype=np.int8), energy=[0.0], vartype='SPIN',
        )
        with pytest.raises(ValueError, match='does not match the model vartype BINARY'):
            self._write_model_file(
                tmp_path,
                {0: 0.0, 1: 0.0},
                {(0, 1): 1.0},
                vartype='BINARY',
                init_state=init_state,
            )

    def test_large_sparse_instance_is_chunked(self, tmp_path):
        # A dataset with an axis longer than 1000 is chunked.
        n = 1500
        chain = {(i, i + 1): 1.0 for i in range(n - 1)}
        path = self._write_model_file(tmp_path, np.zeros(n), chain)
        with h5py.File(path, 'r') as hdf:
            ising = hdf['Ising']
            assert ising.attrs['sparsity'] == 'sparse'
            for dataset in ('biases', 'labels'):
                assert ising[dataset].chunks is not None
            for dataset in ('I', 'J', 'V'):
                assert ising['couplings'][dataset].chunks is not None

    def test_large_dense_instance_is_chunked(self, tmp_path):
        n = 1050
        path = self._write_model_file(tmp_path, np.zeros(n), np.ones((n, n)))
        with h5py.File(path, 'r') as hdf:
            ising = hdf['Ising']
            assert ising.attrs['sparsity'] == 'dense'
            assert ising['couplings'].chunks is not None

    def test_large_init_state_is_chunked(self, tmp_path):
        num_rep = 1500
        states = np.tile([1, -1], (num_rep, 1)).astype(np.int8)
        init_state = SampleSet.from_samples(
            states, energy=np.zeros(num_rep), vartype='SPIN',
        )
        path = self._write_model_file(
            tmp_path,
            {0: 0.0, 1: 0.0},
            {(0, 1): 1.0},
            init_state=init_state,
        )
        with h5py.File(path, 'r') as hdf:
            spectrum = hdf['Spectrum']
            assert spectrum['energies'].chunks is not None
            assert spectrum['states'].chunks is not None

    def test_init_state_size_mismatch_raises(self, tmp_path):
        init_state = SampleSet.from_samples(
            np.array([[1, -1, 1]], dtype=np.int8),
            energy=[0.0],
            vartype='SPIN',
        )
        with pytest.raises(TypeError, match='consistent size'):
            self._write_model_file(
                tmp_path,
                {0: 0.0, 1: 0.0},
                {(0, 1): 1.0},
                init_state=init_state,
            )


class TestHashContent:
    def test_matches_sha256(self):
        payload = b'some content' * 100
        expected = hashlib.sha256(payload).hexdigest()
        assert hdf5.hash_content(io.BytesIO(payload)) == expected

    def test_hashes_the_remaining_content_only(self):
        stream = io.BytesIO(b'headbody')
        stream.seek(4)
        assert hdf5.hash_content(stream) == hashlib.sha256(b'body').hexdigest()
