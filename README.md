# QMZ Core

The QMZ Core library gives Python applications access to the QMZ
optimization platform API. It also provides the base classes for solver SDKs.

The full documentation is at <https://quantumz-io.github.io/qmz-core.py/>.

## Installation

```shell
pip install qmz_core
```

Python 3.9 or newer is required.

## Usage

```shell
export QMZ_TOKEN="qmz_sk_..."
```

```python
from qmz_core import Qmz

client = Qmz()  # Reads the API key from QMZ_TOKEN

problem = client.problems.create('experiment')
file = client.files.upload_ising([1, -1], [[0, -1], [-1, 0]], problem_id=problem.id)

for job in client.jobs.list(limit=5):
    print(job.id, job.status)
```

The argument `token` sets the key in code. By default the client connects to
`https://api.qmz.ai`. Change it with the argument `url` or the environment
variable `QMZ_API_URL`.

## Defining a solver

A solver subclasses `BaseSolver` and sets the solver's platform ID, a default
backend and a parameters model.

```python
from pydantic import Field
from qmz_core import BaseBackend, BaseParameters, BaseSolver, QmzAlice


class MyParameters(BaseParameters):
    num_rep: int = Field(default=100, ge=1)


class MySolver(BaseSolver):
    id: str = '00000000-0000-0000-0000-000000000000'
    backend: BaseBackend = Field(default_factory=QmzAlice)
    parameters: MyParameters = Field(default_factory=MyParameters)


with Qmz():
    result = MySolver().sample([1, -1], [[0, -1], [-1, 0]])
print(result.first.energy)
```

`sample` uploads the model, submits a job, waits for it and returns the
result. `submit` returns the `Job` without waiting.

## Handling errors

The client raises a subclass of `APIStatusError` for an error response from
the API. All errors of the library derive from `QmzError`.

```python
import qmz_core

try:
    job = client.jobs.retrieve(job_id)
except qmz_core.NotFoundError as err:
    print(err.status_code, err.message)
```

| Status code | Error |
|---|---|
| 400 | `BadRequestError` |
| 401 | `AuthenticationError` |
| 403 | `PermissionDeniedError` |
| 404 | `NotFoundError` |
| 409 | `ConflictError` |
| 422 | `UnprocessableEntityError` |
| 429 | `RateLimitError` |
| >=500 | `InternalServerError` |

## API key expiry

The library warns and logs when the API key is about to expire. By default
the warning starts 14 days before the key expires. Change the number of days
with the option `api_key_expiry_warning_days`. `rotate_current` replaces the
key and the client uses the new key from then on. It works only while the key
is still valid.

```python
print(client.api_keys.retrieve_current().expires_at)
new_key = client.api_keys.rotate_current()
```

## Documentation

- [Getting started](https://quantumz-io.github.io/qmz-core.py/getting-started.html)
- [Configuration](https://quantumz-io.github.io/qmz-core.py/guide/configuration.html)
- [Solvers & Backends](https://quantumz-io.github.io/qmz-core.py/guide/solvers-and-backends.html)
- [Problems & Files](https://quantumz-io.github.io/qmz-core.py/guide/problems-and-files.html)
- [Jobs](https://quantumz-io.github.io/qmz-core.py/guide/jobs.html)
- [Results](https://quantumz-io.github.io/qmz-core.py/guide/results.html)

## Development

```shell
pip install -e .[dev]
pytest
ruff check
```

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](https://github.com/quantumz-io/qmz-core.py/blob/main/LICENSE).
