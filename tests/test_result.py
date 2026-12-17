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

"""Atomic tests for qmz_core.types.result."""


import dimod
import h5py
import numpy as np
import pytest

from conftest import write_result_h5
from qmz_core import ResultSampleSet


def read_sampleset(path) -> ResultSampleSet:
    with h5py.File(path, 'r') as hdf:
        return ResultSampleSet.from_result(hdf)


class TestResultSampleSet:
    def test_from_result_with_labels_and_extras(self, tmp_path):
        path = tmp_path / 'result.h5'
        write_result_h5(
            path,
            states=[[1, -1], [1, -1], [-1, 1]],
            energies=[-1.0, -1.0, -1.0],
            metadata={'solver': 'some-solver'},
            labels=['a', 'b'],
            extra={'truncated': 1},
        )
        sampleset = read_sampleset(path)

        assert isinstance(sampleset, ResultSampleSet)
        assert set(sampleset.variables) == {'a', 'b'}
        assert sampleset.info['solver'] == 'some-solver'
        assert sampleset.info['truncated'] == 1
        # Duplicate states are aggregated.
        assert len(sampleset) == 2
        assert sorted(sampleset.record.num_occurrences.tolist()) == [1, 2]

    def test_vartype_defaults_to_spin_without_attribute(self, tmp_path):
        path = tmp_path / 'result.h5'
        write_result_h5(path, states=[[1, -1]], energies=[-1.0], metadata={})
        assert read_sampleset(path).vartype is dimod.SPIN

    @pytest.mark.parametrize(
        'var_type',
        [
            'BINARY',
            # h5py reads the fixed-length strings of the solver as bytes.
            np.bytes_(b'BINARY'),
        ],
    )
    def test_vartype_follows_spectrum_attribute(self, tmp_path, var_type):
        path = tmp_path / 'result.h5'
        write_result_h5(
            path,
            states=[[1, 0], [0, 1]],
            energies=[-1.0, -2.0],
            metadata={},
            attrs={'type': np.bytes_(b'Spectrum'), 'var_type': var_type},
        )
        sampleset = read_sampleset(path)
        assert sampleset.vartype is dimod.BINARY
        assert sampleset.first.sample == {0: 0, 1: 1}

    def test_energy_and_sample_properties(self, tmp_path):
        path = tmp_path / 'result.h5'
        write_result_h5(path, states=[[1, -1]], energies=[-2.5], metadata={})
        sampleset = read_sampleset(path)
        assert sampleset.energy.tolist() == [-2.5]
        assert sampleset.sample.tolist() == [[1, -1]]
