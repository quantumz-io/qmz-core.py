# Getting started

This page installs the package, creates a client and solves a first model.

## Install the package

```shell
pip install qmz_core
```

Python 3.9 or newer is required.

## Set the API key

The client reads the API key from the `QMZ_TOKEN` environment variable.

```shell
export QMZ_TOKEN="qmz_sk_..."
```

By default the client connects to `https://api.qmz.ai`. Change it with the
`QMZ_API_URL` environment variable. [Configuration](guide/configuration.md)
lists the other ways to set both.

## Create a client

```python
from qmz_core import Qmz

client = Qmz()  # Reads QMZ_TOKEN and QMZ_API_URL
client = Qmz(token="qmz_sk_...", url="https://api.qmz.ai")
```

The client groups the endpoints by resource as `client.problems`,
`client.files`, `client.jobs` and `client.api_keys`. They return objects such
as {py:class}`~qmz_core.jobs.Job` and {py:class}`~qmz_core.files.File`. Each
object keeps the client that returned it and has methods such as
`job.cancel()` and `file.download(destination)`.

```python
for job in client.jobs.list(limit=5):
    print(job.id, job.status)
```

## Define a solver

The package defines no solver of its own. A solver subclasses
{py:class}`~qmz_core.solvers.BaseSolver` and sets the solver's platform ID, a
default backend and a parameters model.

```python
from pydantic import Field
from qmz_core import BaseBackend, BaseParameters, BaseSolver, QmzAlice


class MyParameters(BaseParameters):
    num_rep: int = Field(default=100, ge=1)


class MySolver(BaseSolver):
    id: str = "00000000-0000-0000-0000-000000000000"
    backend: BaseBackend = Field(default_factory=QmzAlice)
    parameters: MyParameters = Field(default_factory=MyParameters)
```

## Solve a model

{py:meth}`~qmz_core.solvers.BaseSolver.sample` uploads the model, submits a
job, waits for it and returns the result. The solver submits through the
current client. A `with` block on a client makes it the current client.

```python
h = [1, -1]
J = [[0, -1], [-1, 0]]
solver = MySolver()

with Qmz():
    result = solver.sample(h, J)

print(result.first.energy)
```

{py:meth}`~qmz_core.solvers.BaseSolver.submit` returns the
{py:class}`~qmz_core.jobs.Job` without waiting. Its
{py:meth}`~qmz_core.jobs.Job.result` blocks until the job ends.

```python
from qmz_core import File

with Qmz():
    file = File.upload_ising(h, J)
    job = solver.submit(file)
    print(job.result().first)
```

## Next steps

- [Configuration](guide/configuration.md) covers clients, config files and
  authentication.
- [Solvers & Backends](guide/solvers-and-backends.md) covers parameters and
  backends.
- [Problems & Files](guide/problems-and-files.md) covers the model formats.
- [Jobs](guide/jobs.md) and [Results](guide/results.md) cover what happens
  after submission.
