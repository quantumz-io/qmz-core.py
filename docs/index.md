# QMZ Core

QMZ Core is the Python library for the QMZ optimization platform API. It
provides the client, the types of the API objects and the base classes for
solver SDKs. It defines no solver of its own.

```shell
pip install qmz_core
```

::::{grid} 1 2 2 2
:gutter: 3

:::{grid-item-card} Getting started
:link: getting-started
:link-type: doc

Install the package, set the API key, create a client and define a first
solver.
:::

:::{grid-item-card} User guide
:link: guide/index
:link-type: doc

Clients and configuration, solvers and backends, problems and files, jobs
and results.
:::

:::{grid-item-card} API reference
:link: api/index
:link-type: doc

Every module, class and function, generated from the docstrings.
:::

:::{grid-item-card} Building an SDK
:link: guide/configuration
:link-type: doc

Subclass the client and the configuration so that a solver SDK reads its own
environment variables.
:::
::::

## Concepts

Client
: A {py:class}`~qmz_core.Qmz` client holds a configuration and the
  connections to the API. Its resources create and read the objects below.

Problem
: A problem groups the files that hold the models to solve.

File
: A file holds one binary quadratic model. The model is an Ising model with
  spin variables in {-1, +1} or a QUBO with binary variables in {0, 1}. It may
  carry a constant energy offset.

Solver
: A solver is an algorithm that runs on a backend. A solver SDK defines its
  solvers as subclasses of {py:class}`~qmz_core.solvers.BaseSolver`.

Backend
: A backend is the hardware that runs a job.

Job
: A job is one run of a solver on a file. Its result is a set of samples with
  their energies in the domain of the model.

```{toctree}
:hidden:

getting-started
```

```{toctree}
:hidden:
:caption: User guide

guide/index
guide/configuration
guide/solvers-and-backends
guide/problems-and-files
guide/jobs
guide/results
```

```{toctree}
:hidden:
:caption: Reference

api/index
```
