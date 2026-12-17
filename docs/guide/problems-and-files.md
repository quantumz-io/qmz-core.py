# Problems & Files

A problem groups related files. A file holds one binary quadratic model. The
examples use a client created with `client = Qmz()`.

## Manage problems

`client.problems` creates, lists and retrieves problems.

```python
from qmz_core import Qmz

client = Qmz()

problem = client.problems.create("my_experiment")
print(problem.id, problem.name)

for p in client.problems.list(name="my_experiment", limit=5):  # Name contains
    print(p.id, p.name)

problem = client.problems.retrieve(problem.id)
```

List the files of a problem from the client or from the problem.

```python
files = client.files.list(name="big_test", limit=5, problem_id=problem.id)
files = problem.list_files(name="big_test", limit=5)  # The same
```

A `Problem` also has `find_file(name)`, `upload_file(model, ...)` and
`refresh()`. `Problem.create(name)`, `Problem.retrieve(problem_id)` and
`Problem.list()` use the current client. [The current
client](configuration.md#the-current-client) describes that client.

A file uploaded with a `problem_id` stays on the QMZ platform until it is
deleted. A file uploaded without one is temporary and belongs to no problem.
Its `problem_id` is `None` and `file.is_temporary` is `True`. The QMZ platform
deletes temporary files after a retention period.

## Upload a file

`client.files.upload` accepts a file path, biases and couplings, a dimod model
or an existing `File`. The methods `upload`, `upload_path`, `upload_io`,
`upload_bqm`, `upload_ising` and `upload_qubo` take `name`, `problem_id` and
`force`. The class methods of `File`, such as `File.upload`, take the problem
itself as `problem=problem` in place of `problem_id`.

:::{note}
An upload returns the completed file with the same name in the same problem
and sends nothing. Set `force=True` to replace that file.
[Overwrite a file](#overwrite-a-file) describes the rules.
:::

### From a local file

The file holds the model in one of the [file formats](#file-formats). Only
the self-describing HDF5 layout carries a variable domain and an offset.

```python
file = client.files.upload(
    "path/to/local_data.h5",  # Also .mat, .mtx, .dat, .csv or plain text
    name="my_data.h5",        # By default the file's basename
    problem_id=problem.id,    # Without it the file is temporary
)
```

`client.files.upload_path(path, ...)` does the same for a path.

### From biases and couplings

Pass the biases and the couplings as a tuple or as a dictionary. The SDK
writes the model to a temporary HDF5 file and uploads that file.

```python
biases = [1, 0, -2]
couplings = [
    [0,  1,  0],
    [1,  0, -1],
    [0, -1,  0],
]
file = client.files.upload((biases, couplings))
file = client.files.upload({"biases": biases, "couplings": couplings})
```

Dictionaries suit sparse models.

```python
biases = {0: 1.0, 2: -2.0}               # Variable index to bias
couplings = {(0, 1): 1.0, (2, 1): -1.0}  # Pair of variable indices to coupling
file = client.files.upload((biases, couplings), name="sparse_ising.h5")
```

| Input | Accepted types |
| --- | --- |
| `biases` | A list of floats, a 1D NumPy array or a dictionary from variable index to float |
| `couplings` | A list of lists of floats, a 2D NumPy array or a dictionary from a pair of variable indices to float |

By default the model is an Ising model. [Choose the
domain](#choose-the-domain) shows how to upload a QUBO. `solver.sample` also
accepts the keyword form `biases=..., couplings=...`. `client.files.upload`
does not. [Submit a model](solvers-and-backends.md#submit-a-model) describes
the forms that a solver takes.

### From a dimod model

A `dimod.BinaryQuadraticModel` is uploaded in its own domain with its offset.
[dimod models](#dimod-models) gives the details.

```python
file = client.files.upload(bqm)
file = client.files.upload_bqm(bqm)  # The same
```

### From a binary stream

`client.files.upload_io` uploads the content of a seekable binary stream.

```python
import io

buffer = io.BytesIO(b"...")  # HDF5 or CSV data
file = client.files.upload_io(
    buffer,
    name="uploaded_data.h5",  # A name without an extension gets ".h5"
    problem_id=problem.id,
)
```

### From an existing file

A `File` that was created or retrieved before is returned as it is. Nothing is
uploaded.

```python
existing = client.files.find("my_data.h5")
file = client.files.upload(existing)  # file is existing
```

`client.files.find(name, problem_id=...)` returns the file with exactly that
name or `None`. Without `problem_id` it searches the temporary files.
`client.files.retrieve(file_id)` gets a file by its ID.

### Track upload progress

Every upload method takes an `upload_callback`. It receives the number of
bytes of each uploaded part and can drive a progress bar.

```python
import os

from tqdm import tqdm

path = "path/to/local_data.h5"
with tqdm(total=os.path.getsize(path), unit="B", unit_scale=True) as bar:
    client.files.upload(path, upload_callback=bar.update)
```

## Variable domain and offset

Every model has a variable domain. The argument that sets it is named
`vartype` as in dimod.

- `"SPIN"` gives an Ising model with spins `s_i` in {-1, +1}.

  ```text
  E(s) = sum_i h_i s_i + sum_{i<j} J_ij s_i s_j + offset
  ```

- `"BINARY"` gives a QUBO with bits `x_i` in {0, 1}.

  ```text
  E(x) = sum_i q_i x_i + sum_{i<j} Q_ij x_i x_j + offset
  ```

The `biases` hold `h` or `q` and the `couplings` hold `J` or `Q`. The solver
works in the domain that the file declares and returns the result in that
domain. A `SPIN` model gives spin states and Ising energies. A `BINARY` model
gives 0/1 states and QUBO energies. [Read the result](results.md#read-the-result)
describes the result.

### Choose the domain

By default the tuple and dictionary forms are `SPIN`. Pass `vartype="BINARY"`
to upload the same arrays as a QUBO. The dictionary form can also carry a
`"vartype"` key. `vartype` accepts the strings `"SPIN"` and `"BINARY"` or the
constants `dimod.SPIN` and `dimod.BINARY`.

```python
import numpy as np

q = np.array([1.0, 1.0, 1.0])
Q = np.array([
    [0, -2, 0],
    [-2, 0, -2],
    [0, -2, 0],
])

file = client.files.upload((q, Q), vartype="BINARY")
file = client.files.upload({"biases": q, "couplings": Q, "vartype": "BINARY"})
file = client.files.upload({"biases": q, "couplings": Q}, vartype="BINARY")
```

A dictionary with a `"vartype"` key and a `vartype` argument must agree. A
conflict raises `ValueError`.

The methods `upload_ising` and `upload_qubo` fix the domain by their name and
take the offset as an argument.

```python
file = client.files.upload_ising(h, J, offset=0.5)  # SPIN
file = client.files.upload_qubo(q, Q, offset=0.5)   # BINARY
```

`vartype` and `init_state` apply to in-memory data only. The content of a
`File` object or of a file path fixes the domain. Passing `vartype` or
`init_state` with either raises `ValueError`.

### Diagonal couplings

A coupling on the diagonal is written as `(i, i)` or `(i,)` in a dictionary or
as `couplings[i, i]` in a matrix. The SDK folds it into the model as dimod
does.

- In a QUBO it is a linear term because `x_i * x_i == x_i`. It is added to the
  bias of `i`. A full QUBO matrix can therefore be passed as `couplings` with
  empty `biases`.
- In an Ising model it is a constant because `s_i * s_i == 1`. It is added to
  the offset.

```python
# The diagonal of Q is the linear part. This is the model of the example above.
Q_full = np.array([
    [1, -2, 0],
    [-2, 1, -2],
    [0, -2, 1],
])
file = client.files.upload_qubo([], Q_full)
```

Off-diagonal couplings must be symmetric. Different values for `(i, j)` and
`(j, i)` raise `ValueError`.

### The offset

The offset is a constant added to every energy. It is stored in the file. The
solver adds it to the energies that it reports. The result energies therefore
follow the energy function of the model.

| Input | Offset |
| --- | --- |
| Tuple, dictionary or keyword arguments | Zero plus any folded Ising diagonal |
| `client.files.upload_ising(...)` or `client.files.upload_qubo(...)` | The `offset` argument |
| `dimod.BinaryQuadraticModel` | `bqm.offset` |
| HDF5 file in the self-describing layout | The `offset` dataset |
| Any other file format | No offset |

Plain arrays get a non-zero offset through `client.files.upload_ising`,
`client.files.upload_qubo` or a `BinaryQuadraticModel`.

### dimod models

A `dimod.BinaryQuadraticModel` is uploaded in its own domain with its offset.
The SDK stores the biases and couplings in the precision of the model. A
float64 model is stored as float64 and a float32 model as float32. Pass
`vartype` to convert the model before the upload.

```python
import dimod

bqm = dimod.BinaryQuadraticModel.from_qubo(
    {(0, 0): 1.0, (1, 1): 1.0, (2, 2): 1.0, (0, 1): -2.0, (1, 2): -2.0},
    offset=0.5,
)

file = client.files.upload(bqm)                  # Keeps bqm.vartype (BINARY)
file = client.files.upload(bqm, vartype="SPIN")  # Uploads bqm.change_vartype("SPIN")
```

Converting the domain changes the biases, the couplings and the offset
together. The energy of every configuration stays the same.

### Initial states

An initial state passed through `init_state` is a `dimod.SampleSet`. Its
`vartype` must match the domain of the model. A mismatch raises `ValueError`.
Convert it first with `init_state.change_vartype("BINARY")` or
`init_state.change_vartype("SPIN")`.

```python
import dimod

init_state = dimod.SampleSet.from_samples(
    [[1, 1, 1], [0, 0, 0]], vartype="BINARY", energy=[-1.0, 0.0],
)
file = client.files.upload_qubo(q, Q, init_state=init_state)
```

The `SampleSet` needs one column per model variable. A different number of
columns raises `TypeError`. Its columns are matched to the model variables by
label. Their order does not matter. A model variable with no column of the
same label raises `ValueError`. A result from an earlier job is labeled with
strings. Relabel it before reuse as [Read the result](results.md#read-the-result)
shows.

## Overwrite a file

The methods `upload`, `upload_path`, `upload_io`, `upload_bqm`,
`upload_ising` and `upload_qubo` look for a file by name before they upload. By default a file uploaded from a path takes that file's name. A file
uploaded from in-memory data takes a hash of its content as its name.

- Without `force=True` a completed file with the same name in the same problem
  is returned. Nothing is uploaded then.
- With `force=True` a completed file with the same name is replaced. A file
  with the same name whose upload failed or was canceled is always replaced.
- A file with the same name whose upload is still in progress blocks the
  upload, also with `force=True`. The QMZ platform answers with status 409 and
  the SDK raises `ConflictError`. Wait for that upload to finish, cancel it
  with `client.files.find(name, problem_id=problem_id).cancel_upload()` or use
  another name.

```python
file = client.files.upload(
    "path/to/updated_data.csv",
    name="my_data.csv",
    force=True,  # Replace "my_data.csv" if it exists
)
```

## Upload in two steps

`client.files.create` registers a file without content.
`client.files.upload_content` then uploads the content.

```python
file = client.files.create(
    "big_ising.h5",
    size=300000,
    problem_id=problem.id,
)
with open("big_ising.h5", "rb") as f:
    file = client.files.upload_content(file, f)
```

`upload_content` cancels the upload on the QMZ platform before it raises an
error. `file.cancel_upload()` or `client.files.cancel_upload(file_id)` cancels
an upload explicitly.

## Download and delete a file

`file.download` writes the content of the file into a binary file object.

```python
for f in client.files.list(name="my_data.csv", limit=5):
    print(f.id, f.name, f.status, f.problem_id)

with open("local_copy.h5", "wb") as out:
    file.download(out)  # Or client.files.download(file, out)
```

`file.delete()` or `client.files.delete(file_id)` removes a file and its
content.

## File formats

The QMZ platform reads the following formats from a local file.

### HDF5

An HDF5 file holds the model in its `Ising` group. The QMZ platform reads two
layouts of that group.

#### Minimal layout

The group holds a `couplings` dataset for a dense matrix or a `J_coo` group
for a sparse matrix in coordinate format. The `J_coo` group holds the
datasets `I`, `J` and `V`. An optional `biases` dataset holds the linear
terms. Without `biases` the biases are read from the entries where `J = I`.
This works for symmetric and for triangular matrices. A group in this layout
is always read as an Ising model with spins in {-1, +1} and zero offset.

```python
import h5py
import numpy as np

# Dense matrix
with h5py.File("example_dense.h5", "w") as f:
    group = f.create_group("Ising")
    group.create_dataset("couplings", data=np.array([[0, 0.5, 0.25], [0.5, 0, 0.75], [0.25, 0.75, 0]]))
    group.create_dataset("biases", data=np.array([0.1, 0.2, 0.3]))

# Sparse matrix
with h5py.File("example_sparse.h5", "w") as f:
    group = f.create_group("Ising/J_coo")
    group.create_dataset("I", data=np.array([1, 2, 3]))
    group.create_dataset("J", data=np.array([2, 3, 1]))
    group.create_dataset("V", data=np.array([0.5, 0.75, 0.25]))
    group.parent.create_dataset("biases", data=np.array([0.1, 0.2, 0.3]))  # In the Ising group
```

#### Self-describing layout

The SDK writes this layout for every in-memory model. It is the only format
on this page that declares the variable domain and carries an offset. The
`Ising` group name is kept for both domains and is only a label.

| Entry | Content |
| --- | --- |
| Attributes | `type = "BinaryQuadraticModel"`, `var_type = "SPIN"` or `"BINARY"`, and `sparsity = "dense"` or `"sparse"` |
| `L` | Scalar. The number of variables. |
| `biases` | Vector of length `L` with the linear terms. |
| `couplings` | For `sparsity = "dense"` an `L x L` dataset. For `sparsity = "sparse"` a group with the attribute `type = "SparseMatrixCSC"` and the datasets `I`, `J`, `V` and `dims = [L, L]`. Indices are 1-based. Every entry is stored in both triangles. Entries are sorted by column and then by row. |
| `offset` | Optional scalar dataset with the constant energy term. An absent dataset means zero. The solver ignores an `offset` attribute. |
| `labels` | Optional vector of variable names. |

The couplings must be symmetric with a zero diagonal. Linear terms belong in
`biases`, including the diagonal of a QUBO matrix.

```python
import h5py
import numpy as np

# E(x) = x0 + x1 + x2 - 2 x0 x1 - 2 x1 x2 + 0.5, with x in {0, 1}
with h5py.File("example_qubo.h5", "w") as f:
    group = f.create_group("Ising")
    group.attrs["type"] = "BinaryQuadraticModel"
    group.attrs["var_type"] = "BINARY"
    group.attrs["sparsity"] = "dense"
    group.create_dataset("L", data=3)
    group.create_dataset("biases", data=np.array([1.0, 1.0, 1.0]))
    group.create_dataset("couplings", data=np.array([[0, -2, 0], [-2, 0, -2], [0, -2, 0]], dtype=float))
    group.create_dataset("offset", data=0.5)
```

`client.files.upload_ising(...)` and `client.files.upload_qubo(...)` write this
layout from arrays.

### MAT

A MATLAB MAT file holds the Ising model with the same names as the minimal
HDF5 layout. A dense matrix is named `couplings`. A sparse matrix is given by
the coordinate vectors `I`, `J` and `V`. An optional `biases` vector holds the
linear terms.

```matlab
% Dense matrix
couplings = [0 0.5 0.25; 0.5 0 0.75; 0.25 0.75 0];
biases = [0.1; 0.2; 0.3];
save('example_dense.mat', 'couplings', 'biases');

% Sparse matrix in coordinate format
I = [1; 2; 3];
J = [2; 3; 1];
V = [0.5; 0.75; 0.25];
save('example_sparse.mat', 'I', 'J', 'V', 'biases');
```

### MTX

An MTX file holds the matrix of the model in the Matrix Market coordinate
format. A file may start with a header line that names the Matrix Market
format and with comment lines that start with `%`. The first other line gives
the matrix dimensions and the number of non-zero entries separated by spaces.
Each following line gives one non-zero entry by its row, column and value.
The value is optional. By default it is `1`.

```text
%%MatrixMarket matrix coordinate real general
% rows cols non-zero-elements
% i j val
3 3 4
1 2 0.5
2 3 1.5
1 1
3 2 0.75
```

### DAT

The DAT text format encodes the dense matrices of a Traveling Salesman Problem
(TSP) instance. The first line holds a single integer that gives the dimension
of two square matrices. The flow matrix and then the distance matrix follow.

```text
2
1 2
3 4
5 6
7 8
```

### CSV and plain text

A CSV file or another plain text file holds the matrix of an Ising model in
sparse coordinate format. The `I`, `J` and `V` vectors are three columns
separated by spaces. The `#` character starts a comment. The biases are read
from the entries where `J = I`.

```text
# node1 node2 weight
1 2 0.5
2 3 0.75
3 1 0.25
```
