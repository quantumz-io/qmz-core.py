# Jobs

A job is one run of a solver on a file. The examples use a client created with
`client = Qmz()` and a solver created with `solver = MySolver()`. The solver
submits through the current client. [The current
client](configuration.md#the-current-client) describes it.

## Submit a job

`solver.sample` blocks until the job ends. `solver.submit` returns a `Job`
without waiting.

```python
file = client.files.upload("problem.txt")
job = solver.submit(file)

job_id = job.id  # Save it to retrieve the job later
```

The returned `Job` works like a future. It keeps the client that submitted it
and reaches the API through that client.

| Member | Effect |
| --- | --- |
| `job.is_finished` | Whether the job had ended when it was last updated. |
| `job.wait(timeout)` | Block until the job ends and update the job in place. |
| `job.result(timeout)` | Wait and return the `ResultSampleSet`. Later calls return the same object. |
| `job.cancel()` | Request that the job be canceled. |
| `job.refresh()` | Read the job again from the API and update it in place. |

Every job that `client.jobs` returns keeps its client in the same way.

## Retrieve a job

`client.jobs.retrieve` gets a job by its ID, also from another process.

```python
from qmz_core import Job

job = client.jobs.retrieve(job_id)
job = Job.retrieve(job_id)  # The same, with the current client
result = job.result()
```

A `Job` built from data with `Job.model_validate` has no client. Its methods
use the current client.

## List jobs

`client.jobs.list` returns the jobs of the user, newest first.

```python
from qmz_core.types import CreationPeriod, JobStatus

jobs = client.jobs.list(
    status=JobStatus.PENDING,
    created_at=CreationPeriod.TODAY,
    limit=50,
)
```

| Argument | Values |
| --- | --- |
| `status` | A `JobStatus` member. `CREATED`, `PENDING`, `RUNNING`, `PAUSED`, `CANCELED`, `COMPLETED` or `FAILED`. |
| `created_at` | A `CreationPeriod` member. `TODAY`, `YESTERDAY`, `LAST_WEEK`, `LAST_MONTH`, `LAST_3_MONTHS`, `LAST_YEAR` or `ALL`. |
| `limit` | Maximum number of jobs. By default 1000. |

## Wait for a job

`job.wait` blocks until the job completes, fails or is canceled.

```python
job.wait(timeout=300)
print(job.status)
print(job.statistics)
```

- `job.wait` raises `TimeoutError` if the job does not end within `timeout`
  seconds. Omit `timeout` to wait indefinitely.
- `job.wait` updates the job in place with the `status`, `statistics`,
  `timeline` and `status_message` of its last update.
  `client.jobs.wait(job)` returns an updated copy instead and leaves the given
  object unchanged.
- A dropped connection to the API is reopened. `wait` raises `ConnectionError`
  after `reconnect_timeout` seconds without a connection. By default this is
  300 seconds. The job may still be running then.
- A job that ends canceled emits a `JobCanceledWarning` with its status
  message.

## Stream job updates

`job.stream_updates()` yields the status updates of the job. The generator stops when the job ends. It raises `TimeoutError` if
the job does not end within `timeout` seconds. The job object itself is not
updated.

```python
for update in job.stream_updates(timeout=600):
    print(update.status, update.status_message)
    print(update.statistics)

job.refresh()  # Read the final state of the job
print(job.timeline)
```

## Get job logs

`job.list_logs` returns the log entries of the job. Filter them by `category`,
by `time_period` and by a substring `msg` of the message.

```python
from qmz_core.types import LogCategory, LogPeriod

logs = job.list_logs(
    category=LogCategory.ERROR,
    time_period=LogPeriod.LAST_24_HOURS,
)

for entry in logs:
    print(f"[{entry.timestamp}] {entry.category}: {entry.message}")
```

`LogCategory` has the members `DEBUG`, `INFO`, `NOTICE`, `WARNING`, `ERROR`,
`CRITICAL` and `PROGRESS`.

## Cancel a job

`job.cancel()` requests that the job be canceled. `client.jobs.cancel(job_id)`
does the same from an ID. The call returns as soon as the request is
recorded. The job then ends and reports its final status through the usual
updates. Its status is `CANCELED` unless the solver had already completed.

```python
job = solver.submit(file)
job.cancel()
job.wait()
print(job.status)  # JobStatus.CANCELED

if job.has_result:
    print(job.result().first)
```

A job canceled while the solver ran keeps the samples found up to that point.
Then `job.has_result` is `True` and `job.result()` returns them.

Canceling a job that already ended raises `ConflictError`. The API answers
such a request with status 409.
