# API reference

The reference is generated from the docstrings of the package.

| Module | Contents |
|---|---|
| {py:mod}`qmz_core` | `Qmz`, `use_client`, `use_access_token`, the objects, the solver bases, the errors and the warnings |
| {py:mod}`qmz_core.solvers` | `BaseSolver` and `BaseParameters` |
| {py:mod}`qmz_core.backends` | `BaseBackend` and the `QmzAlice` backend |
| {py:mod}`qmz_core.jobs` | `Job` with the methods that reach the API |
| {py:mod}`qmz_core.files` | `File` with the methods that reach the API |
| {py:mod}`qmz_core.problems` | `Problem` with the methods that reach the API |
| {py:mod}`qmz_core.api_keys` | `ApiKey` with the methods that reach the API |
| {py:mod}`qmz_core.client` | `Qmz` and the current client |
| {py:mod}`qmz_core.client.config` | `QMZConfig`, `load_config` and `generate_py_config_file` |
| {py:mod}`qmz_core.client.api.resources` | The resources `Problems`, `Files`, `Jobs` and `ApiKeys` that a client holds |
| {py:mod}`qmz_core.types` | The plain data of `Problem`, `File`, `Job` and `ApiKey`, the job details, `ResultSampleSet` and the forms of a model |
| {py:mod}`qmz_core.errors` | The errors and the warnings |

Modules and packages whose name starts with an underscore are private. The
names that the other modules list in ``__all__`` are the public API. The
modules of `qmz_core.client.api` may move between releases. Every other
module in the table keeps its import path. The package itself exports the
names most programs need.

```python
from qmz_core import (
    APIStatusError,
    BaseBackend,
    BaseParameters,
    BaseSolver,
    File,
    Job,
    Problem,
    Qmz,
    QmzAlice,
    use_access_token,
    use_client,
)
```

```{toctree}
:hidden:

client
objects
solvers
config
api
types
```
