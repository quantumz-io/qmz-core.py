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

"""Shared pytest fixtures for the qmz_core test suite."""

from __future__ import annotations

import json
import os

import h5py
import numpy as np
import pytest


def write_result_h5(
    path,
    *,
    states,
    energies,
    metadata=None,
    labels=None,
    extra=None,
    attrs=None,
) -> None:
    """Write a solver result file with a ``Spectrum`` group.

    ``metadata`` defaults to an empty dict. ``attrs`` become attributes of
    the group and ``extra`` adds one dataset per key.
    """
    with h5py.File(path, 'w') as hdf:
        spectrum = hdf.require_group('Spectrum')
        for key, value in (attrs or {}).items():
            spectrum.attrs[key] = value
        spectrum.create_dataset('states', data=np.asarray(states, dtype=np.int8))
        spectrum.create_dataset('energies', data=np.asarray(energies))
        spectrum.create_dataset(
            'metadata', data=json.dumps({} if metadata is None else metadata),
        )
        if labels is not None:
            spectrum.create_dataset('labels', data=labels)
        for key, value in (extra or {}).items():
            spectrum.create_dataset(key, data=value)


@pytest.fixture(autouse=True)
def _no_qmz_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the API URL and token of the environment out of every test."""
    for name in list(os.environ):
        if name.startswith('QMZ'):
            monkeypatch.delenv(name)
