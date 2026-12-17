"""Base classes of the solvers and of their parameters."""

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

import logging
import typing as t

import httpx
from pydantic import BaseModel, ConfigDict, Field

from qmz_core.backends import BaseBackend  # noqa: TC001  pydantic needs it at runtime
from qmz_core.client import get_current_client
from qmz_core.errors import QmzError
from qmz_core.types import file as _file_types
from qmz_core.types._base import IdentifiedModel

if t.TYPE_CHECKING:
    from dimod.sampleset import SampleSet

    from qmz_core import problems
    from qmz_core.client import Qmz
    from qmz_core.files import File
    from qmz_core.jobs import Job
    from qmz_core.types.instance import (
        BiasesType,
        CouplingsType,
        InstanceLike,
        VartypeLike,
    )
    from qmz_core.types.result import ResultSampleSet

__all__ = ['BaseParameters', 'BaseSolver']

_logger = logging.getLogger(__name__)


def _get_instance_from_args(args: tuple, kwargs: dict[str, t.Any]) -> InstanceLike:
    """Return the model that the positional or keyword arguments give.

    One positional argument is the model and two are the biases and the
    couplings. Without positional arguments the keywords ``biases`` and
    ``couplings`` give the model.

    Raises:
        TypeError: Positional arguments and keywords are both given, more than
            two positional arguments are given, or the keywords are not exactly
            ``biases`` and ``couplings``.

    """
    if args and kwargs:
        msg = (f'Pass the model as positional arguments or as the keywords biases '
               f'and couplings, not both. Got {len(args)} positional arguments '
               f'and the keywords {sorted(kwargs)}.')
        raise TypeError(msg)
    if len(args) == 1:
        return args[0]
    if len(args) == 2:  # noqa: PLR2004
        return args
    if args:
        msg = f'Expected 1 or 2 positional arguments, got {len(args)}.'
        raise TypeError(msg)
    if set(kwargs) != {'biases', 'couplings'}:
        msg = ('Expected the model as 1 or 2 positional arguments or as the '
               f'keywords biases and couplings. Got the keywords {sorted(kwargs)}.')
        raise TypeError(msg)
    return kwargs  # type: ignore[return-value]


class BaseParameters(BaseModel):
    """Base class of the parameters of a solver.

    Unknown parameter names raise ``ValidationError``. Assignments are
    validated.
    """

    model_config = ConfigDict(extra='forbid', validate_assignment=True)

    timeout: t.Optional[int] = Field(
        default=None,
        gt=0,
        repr=False,
        description=(
            'Maximum run time of the job in seconds. The API cancels the job '
            'when it runs longer.'
        ),
    )


class BaseSolver(IdentifiedModel):
    """Base class of the solvers.

    A solver submits a model to a backend as a job. A subclass sets `id` to the id
    of the solver in the API and gives `backend` and `parameters` their defaults.

    The solver reaches the API through the current client. It looks the client
    up at each call. An unknown argument of the constructor raises
    ``ValidationError``.

    Example:
        >>> with Qmz(token=token):
        ...     result = MySolver().sample(bqm)

    """

    model_config = ConfigDict(extra='forbid')

    parameters: BaseParameters = Field(
        description='The parameters sent with every job of this solver.',
    )
    backend: BaseBackend = Field(
        description='The backend that runs the jobs of this solver.',
    )

    @property
    def client(self) -> Qmz:
        """The current client. The solver submits through it."""
        return get_current_client()

    @t.overload
    def sample(
        self,
        instance: InstanceLike,
        *,
        name: str | None = None,
        problem: problems.Problem | None = None,
        vartype: VartypeLike | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
    ) -> ResultSampleSet:
        ...

    @t.overload
    def sample(
        self,
        biases: BiasesType,
        couplings: CouplingsType,
        *,
        name: str | None = None,
        problem: problems.Problem | None = None,
        vartype: VartypeLike | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
    ) -> ResultSampleSet:
        ...

    def sample(
        self,
        *args: t.Any,
        name: str | None = None,
        problem: problems.Problem | None = None,
        vartype: VartypeLike | None = None,
        init_state: SampleSet | None = None,
        force: bool = False,
        **kwargs: t.Any,
    ) -> ResultSampleSet:
        """Solve a model and return the result.

        The model is uploaded as a file unless it already is one. A job is then
        submitted and the call blocks until the job ends.

        The model is given in one of three forms. One positional argument is anything
        `Files.upload` accepts. Two positional arguments are the biases and the
        couplings. The keyword arguments ``biases`` and ``couplings`` are the third
        form.

        Every exception that `Job.result` raises cancels the job before it
        propagates. This covers errors while waiting and while downloading or
        reading the result. It also covers ``KeyboardInterrupt``. Only a
        ``ConnectionError`` propagates without a cancel and leaves the job
        running. An API or network error of the cancel request is logged as a
        warning and the original exception is raised. Any other error of the
        cancel propagates. A job that ends canceled emits `JobCanceledWarning`.

        Args:
            *args: The model in the first or the second form.
            name: Name of the uploaded file. `Files.upload` describes the
                default.
            problem: Problem that the file belongs to. Without it the file is
                temporary.
            vartype: Variable domain. ``'SPIN'`` selects an Ising model and
                ``'BINARY'`` a QUBO. A dictionary or a tuple defaults to
                ``'SPIN'``. A dictionary with a ``vartype`` key uses that key. A
                ``BinaryQuadraticModel`` keeps its own domain unless ``vartype``
                is given. It is then converted to ``vartype``. A
                `~qmz_core.files.File` or a path does not take it.
            init_state: Initial states in the domain of the model. A
                `~qmz_core.files.File` or a path does not take it.
            force: Upload the content again and replace a completed file with the
                same name.
            **kwargs: The model in the third form.

        Returns:
            The samples of the job with their energies.

        Raises:
            TypeError: The arguments do not give the model in exactly one of the
                three forms. The model has an unsupported type. The biases or the
                couplings have an unsupported type or shape. The two labels of a
                coupling cannot be compared. The shape of ``init_state`` does not
                fit the model.
            ValueError: ``vartype`` conflicts with the ``vartype`` key of a
                dictionary. ``vartype`` or ``init_state`` is given with a
                `~qmz_core.files.File` or a path. ``name``, ``problem`` or
                ``force`` is given with a `~qmz_core.files.File`. The model has
                no variables. A coupling key does not have one or two variables.
                The two entries of a symmetric pair do not agree within the
                tolerances of `numpy.isclose`. The domain of ``init_state`` differs
                from that of the model. A model variable has no column in
                ``init_state``.
            FileNotFoundError: The path does not exist.
            APIStatusError: The API refused a request.
            ConnectionError: The connection to the API was lost and could not
                be reopened. The job may still be running.
            RuntimeError: The job ended without a result.

        Example:
            >>> result = solver.sample([1, -1], [[0, -1], [-1, 0]])
            >>> result.first.energy

        """
        file = self.client.files.upload(
            _get_instance_from_args(args, kwargs),
            name=name,
            problem_id=None if problem is None else problem.id,
            vartype=vartype,
            init_state=init_state,
            force=force,
        )
        job = self.submit(file)
        try:
            return job.result()
        except ConnectionError:
            raise
        except BaseException:
            try:
                job.cancel()
            except (QmzError, httpx.HTTPError):
                _logger.warning(
                    'Failed to cancel job %s after an error.', job.id, exc_info=True,
                )
            raise

    def submit(self, file: File) -> Job:
        """Submit an uploaded file to this solver as a job and return without waiting.

        The job runs on `backend` and belongs to the problem of the file. Every
        parameter that is not None is sent with the job. `sample` uploads a
        model before it submits it.

        Args:
            file: The file that holds the model. `Files.upload` creates it.

        Returns:
            The submitted job. Its `Job.result` blocks until the job ends.

        Raises:
            TypeError: ``file`` is not a `~qmz_core.files.File`.
            APIStatusError: The API refused the request.

        """
        if not isinstance(file, _file_types.File):
            msg = (f'Expected a File, got {type(file).__name__}. Upload the model '
                   f'with client.files.upload or pass it to sample.')
            raise TypeError(msg)
        return self.client.jobs.create(
            file_id=file.id,
            solver_id=self.id,
            backend_id=self.backend.id,
            parameters=self.parameters.model_dump(mode='json', exclude_none=True),
            problem_id=file.problem_id,
        )
