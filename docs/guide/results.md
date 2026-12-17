# Results

A completed job has a result file with the samples and their energies. The
SDK reads it as a `ResultSampleSet`.

## Read the result

`job.result()` or `client.jobs.load_result(job)` returns a `ResultSampleSet`.
It is a subclass of the `SampleSet` of dimod that adds the arrays `sample` and
`energy`.

```python
result = job.result()

print(result.first)     # Lowest-energy sample
print(result.vartype)   # Vartype.SPIN or Vartype.BINARY
print(result.info)      # Solver metadata

for sample, energy in result.data(["sample", "energy"]):
    print(sample, energy)

df = result.to_pandas_dataframe()
```

| Attribute | Content |
| --- | --- |
| `first` | The sample with the lowest energy. |
| `sample` | NumPy array of the states. Each row is a sample and each column a variable. |
| `energy` | NumPy array of the energies of the samples. |
| `vartype` | `dimod.SPIN` for an Ising model and `dimod.BINARY` for a QUBO. |
| `variables` | The labels of the columns. |
| `info` | Dictionary with data on the whole result, such as timing and solver data. |

The [dimod documentation of
`SampleSet`](https://docs.dwavequantum.com/en/latest/ocean/api_ref_dimod/sampleset.html#dimod.SampleSet)
describes the other methods, such as `samples`, `filter`, `lowest` and
`truncate`.

### Domain and energies

The result follows the domain of the submitted model. An Ising model comes
back with -1/+1 states and Ising energies. A QUBO comes back with 0/1 states
and QUBO energies. The energies include the offset of the model. For a
`dimod.BinaryQuadraticModel` they equal `bqm.energies(result.sample)` up
to float32 precision. [Variable domain and
offset](problems-and-files.md#variable-domain-and-offset) describes both
domains.

### Variable labels

The columns follow the variable order of the submitted model. For biases and
couplings this is the order of `dimod.BinaryQuadraticModel(biases, couplings)`
for the same inputs. For a BQM it is `bqm.variables`. The columns are labeled
with the model labels as strings. They are labeled by column index when the
solver writes no labels. Relabel them by position to get the labels of the
model back. A result passed as `init_state` needs the labels of the model.

```python
result = result.relabel_variables(
    dict(zip(result.variables, bqm.variables)), inplace=False,
)
```

### Jobs without a result

`job.has_result` tells whether the job saved a result. A completed job always
has one. A canceled job has one when it was canceled while the solver ran.
That result holds the samples found up to that point. The field
`job.result_available` is `None` when the platform does not report it. Then
only a completed job counts as having a result.

Asking for the result of a job without a result raises `RuntimeError`. The
error message gives the job status and the platform's last status message for
the job.

### Caching

The client downloads the result file once and keeps it in the system's
temporary directory. Later calls for the same job read that copy.

## Download the result file

`job.save_result` saves the HDF5 result file at a path.
`job.download_result` writes it into a binary file object.

```python
job.save_result("result.hdf5")

with open("result.hdf5", "wb") as f:
    job.download_result(f, chunk_size=1024 * 1024)
```

### Result file structure

The `Spectrum` group of the result file holds the samples and their metadata.

| Entry | Content |
| --- | --- |
| Attributes | `type = "Spectrum"` and `var_type = "SPIN"` or `"BINARY"` |
| `energies` | `float32` array of shape `(num_samples,)`. The energy of each sample in the domain of the model, including the offset. |
| `states` | `int8` array of shape `(num_samples, num_variables)`. The states of each sample, -1/+1 for `SPIN` and 0/1 for `BINARY`. |
| `metadata` | Solver metadata as JSON bytes. Its content depends on the solver. Its entries appear in `result.info`. |
| `labels` | Optional strings of shape `(num_variables,)`. The variable labels of the columns of `states`. |

`var_type` is the domain of the submitted model. A file without `var_type`
holds spins. `result.vartype` is read from this attribute.

A solver may write more datasets to the `Spectrum` group, such as the number
of variables and the number of repetitions. Each of them appears in
`result.info` under its dataset name.

```python
import h5py
import numpy as np

with h5py.File("result.hdf5", "r") as data:
    energies = data["Spectrum/energies"][:]
    states = data["Spectrum/states"][:]

best = int(np.argmin(energies))
print("Best energy:", energies[best])
print("State:", states[best])
```
