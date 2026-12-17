"""Forms of a binary quadratic model that the client accepts."""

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
from pathlib import Path

import numpy as np
from dimod import BinaryQuadraticModel
from dimod.vartypes import Vartype
from dimod.views.quadratic import Linear, Quadratic
from typing_extensions import NotRequired

if t.TYPE_CHECKING:
    from qmz_core.types.file import File

InstanceLike = t.Union[
    'InstanceDict',
    'InstanceTuple',
    'File',
    Path,
    str,
    BinaryQuadraticModel,
]
"""A model in any form that `Files.upload` and `BaseSolver.sample` accept."""

BiasType = t.Union[float, np.number]
"""A linear coefficient."""

CouplingType = BiasType
"""A quadratic coefficient."""

VariableType = t.Hashable
"""A variable label."""

BiasesType = t.Union[
    list[BiasType],
    np.ndarray[tuple[int], np.dtype[np.number]],
    dict[VariableType, BiasType],
    Linear,
]
"""Linear terms as a list, a one-dimensional array or a mapping from variable
to bias."""

CouplingsType = t.Union[
    list[list[CouplingType]],
    np.ndarray[tuple[int, int], np.dtype[np.number]],
    dict[tuple[VariableType, ...], CouplingType],
    Quadratic,
]
"""Quadratic terms as a square nested list, a square array or a mapping from a
tuple of one or two variables to a coupling. A tuple with one variable or with the
same variable twice is a diagonal term."""

InstanceTuple = tuple[BiasesType, CouplingsType]
"""A model as a pair of biases and couplings."""

VartypeLike = t.Union[Vartype, str]
"""A dimod ``Vartype`` or its name. ``'SPIN'`` is the domain of an Ising model
and ``'BINARY'`` that of a QUBO."""


class InstanceDict(t.TypedDict):
    """A binary quadratic model as a dictionary.

    Attributes:
        biases: The linear terms.
        couplings: The quadratic terms.
        vartype: Variable domain. The key is optional and its default is
            ``'SPIN'``.

    """

    biases: BiasesType
    couplings: CouplingsType
    vartype: NotRequired[VartypeLike]
