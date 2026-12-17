# Solvers & Backends

This package defines no solver. A solver SDK subclasses the base classes
`BaseSolver`, `BaseParameters` and `BaseBackend`. The package also provides
the `QmzAlice` backend.

## Define a solver

A solver subclasses `BaseSolver` and sets three fields.

| Field | Meaning |
| --- | --- |
| `id` | ID of the solver on the QMZ platform. |
| `backend` | Default backend, a `BaseBackend` instance. |
| `parameters` | Default parameters, an instance of a `BaseParameters` subclass. |

```python
from pydantic import Field
from qmz_core import BaseBackend, BaseParameters, BaseSolver, QmzAlice


class MyParameters(BaseParameters):
    num_rep: int = Field(default=100, ge=1, description="Number of samples.")
    num_steps: int = Field(default=5000, ge=1, description="Number of steps.")


class MySolver(BaseSolver):
    id: str = "00000000-0000-0000-0000-000000000000"
    backend: BaseBackend = Field(default_factory=QmzAlice)
    parameters: MyParameters = Field(default_factory=MyParameters)


solver = MySolver()
```

`default_factory` gives every solver instance its own backend and parameters
objects. The examples in the other pages use a `solver` built this way.

An unknown field passed to the solver constructor raises
`pydantic.ValidationError`.

## Choose the client

A solver takes no client argument. It submits through the current client at
each call. A `with` block on a `Qmz` client or `use_client` selects that
client for the block. Outside every block the solver uses the default client.

```python
from qmz_core import Qmz, set_default_client, use_client
from qmz_core.client.config import load_config

with Qmz(load_config("path/to/config.json")):
    result = solver.sample(h, J)

other = Qmz(token="qmz_sk_...")
with use_client(other):  # other stays open after the block
    result = solver.sample(h, J)

set_default_client(Qmz())  # Used outside every block
```

The default client starts as a `Qmz()` that reads the environment on first
use. Change it with `set_default_client`. [The current
client](configuration.md#the-current-client) describes the rules.

## Set parameters

The parameters of a solver are a pydantic model. A submitted job sends every
field that is not `None` to the platform under its field name. An unknown
parameter name or an invalid assignment raises `pydantic.ValidationError`.

Set a parameter on an existing solver.

```python
solver.parameters.num_rep = 2048
```

Or pass the parameters to the constructor.

```python
params = MyParameters(num_steps=4000, timeout=60)
solver = MySolver(parameters=params)
```

`BaseParameters` defines the field `timeout`. It is the maximum time in
seconds that the job may run for. The platform cancels the job at this time.
It must be a positive integer. By default it is unset.

## Choose a backend

A backend is the hardware that runs the job. The package includes the
`QmzAlice` backend. Replace the backend of a solver by assignment or in the
constructor.

```python
from qmz_core import QmzAlice

solver.backend = QmzAlice()
```

A new backend subclasses `BaseBackend` and sets `id` to the backend's ID on
the QMZ platform.

```python
from qmz_core import BaseBackend


class MyBackend(BaseBackend):
    id: str = "11111111-1111-1111-1111-111111111111"


solver = MySolver(backend=MyBackend())
```

## Submit a model

Every solver has two entry points.

- `sample` uploads the model, submits the job, waits for the job to end and
  returns the result as a `ResultSampleSet`.
- `submit` takes an uploaded `File` and returns the `Job` without waiting.
  Any other argument raises `TypeError`.
  [Submit a job](jobs.md#submit-a-job) describes that `Job`.

```python
import numpy as np

solver = MySolver()

# Ising model with spins in {-1, +1}
h = np.array([1.0, -1.0, 0.0])
J = np.array([[0, -1, 0], [-1, 0, -1], [0, -1, 0]])
result = solver.sample(h, J)
print(result.vartype)  # Vartype.SPIN

# QUBO with bits in {0, 1}
q = np.array([1.0, 1.0, 1.0])
Q = np.array([[0, -2, 0], [-2, 0, -2], [0, -2, 0]])
result = solver.sample(q, Q, vartype="BINARY")
print(result.vartype)  # Vartype.BINARY
print(result.first)    # Sample(sample={0: 1, 1: 1, 2: 1}, energy=-1.0, ...)
```

The result is in the domain of the submitted model.

### Model forms

With one positional argument `sample` accepts every model that
`client.files.upload` accepts.

- a file path
- a `File`
- a `(biases, couplings)` tuple
- a dictionary with the keys `"biases"` and `"couplings"`
- a `dimod.BinaryQuadraticModel`

`sample` also takes the biases and the couplings as two positional arguments
or as the keyword arguments `biases=` and `couplings=`. An unknown keyword
argument of `sample` raises `TypeError`.

| Argument | Meaning |
| --- | --- |
| `vartype` | Variable domain of in-memory data. `"SPIN"` selects an Ising model and `"BINARY"` a QUBO. |
| `init_state` | Optional `dimod.SampleSet` of initial states in the domain of the model. |
| `name`, `force` | File name and overwrite behavior, as in `client.files.upload`. |
| `problem` | `Problem` that the file belongs to. Without it the file is temporary. |

By default biases and couplings are `"SPIN"` in every form. A dictionary with
a `"vartype"` key uses that key. A `vartype` argument that conflicts with the
key raises `ValueError`. A `BinaryQuadraticModel` keeps its own domain unless
`vartype` is given. A different `vartype` converts the model. A file path or a
`File` takes neither `vartype` nor `init_state`. Passing one with them raises
`ValueError`.

Plain arrays get an energy offset through a file. Upload it first with
`client.files.upload_ising(...)` or `client.files.upload_qubo(...)` and pass
it to `sample` or `submit`. [Variable domain and
offset](problems-and-files.md#variable-domain-and-offset) describes both.

### Failures while waiting

`sample` cancels the job before it raises an error from waiting. A
`ConnectionError` from a lost connection to the API does not cancel the job. The
job then keeps running and `client.jobs.retrieve(job_id).wait()` waits for it
again.
