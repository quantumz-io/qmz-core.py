"""Sample set of the result of a job."""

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

import json
import typing as t

from dimod.sampleset import SampleSet
from dimod.vartypes import as_vartype

if t.TYPE_CHECKING:
    import h5py
    import numpy as np


class ResultSampleSet(SampleSet):
    """Samples of a job with their energies.

    The class is a dimod ``SampleSet`` and adds direct access to the sample and
    energy arrays. The dimod documentation describes the inherited interface.
    """

    @property
    def energy(self) -> np.ndarray:
        """Energies of the samples, one per row of `sample`."""
        return self.record.energy

    @property
    def sample(self) -> np.ndarray:
        """States of the samples. Each row is a sample and each column a variable."""
        return self.record.sample

    @classmethod
    def from_result(cls, file: h5py.File) -> ResultSampleSet:
        """Read the sample set of an HDF5 result file.

        The states and energies come from the ``Spectrum`` group. The variable
        domain comes from the ``var_type`` attribute of that group. A group without the
        attribute holds spins. Equal samples are aggregated. The metadata and every
        other dataset of the group are stored in ``info``. The variables take their
        labels from the ``labels`` dataset when the group has one.

        Args:
            file: The open result file.

        Raises:
            KeyError: The file has no ``Spectrum`` group, or the group lacks one
                of the datasets ``states``, ``energies`` and ``metadata``.

        """
        spectrum = file['Spectrum']
        samples = spectrum['states']
        energies = spectrum['energies']

        info = json.loads(spectrum['metadata'][()])

        labels = spectrum.get('labels', None)

        for key in spectrum.keys() - {'states', 'energies', 'metadata', 'labels'}:
            info[key] = spectrum[key][()]

        # h5py returns the fixed-length string attributes of the solver as
        # bytes.
        var_type = spectrum.attrs.get('var_type', 'SPIN')
        if isinstance(var_type, bytes):
            var_type = var_type.decode()

        sampleset = cls.from_samples(
            samples,
            energy=energies,
            vartype=as_vartype(var_type),
            info=info,
            aggregate_samples=True,
        )

        if labels is not None:
            sampleset.relabel_variables(dict(enumerate(labels.asstr(encoding='utf-8'))))

        return sampleset
