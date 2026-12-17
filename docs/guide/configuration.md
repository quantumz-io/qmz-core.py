# Configuration

Every client holds its own configuration, an instance of `QMZConfig`. The
options come from environment variables, from config files in Python or JSON
and from keyword arguments. Two clients in one process can use different API
URLs or API keys.

:::{note}
The token is the only option without a default. Set it to authenticate on the
QMZ platform.
:::

## Create a client

`Qmz()` without arguments reads the environment. Keyword arguments set
`QMZConfig` options and override the values from the environment or a file.

```python
from qmz_core import Qmz

client = Qmz()
client = Qmz(token="qmz_sk_...", url="https://api.qmz.ai")
client = Qmz("path/to/config.json", token="qmz_sk_...")
```

The first argument is a `QMZConfig` or a source that `load_config` reads. A
source is a path, a dict or a traitlets `Config`. A keyword that is not an
option raises `TypeError`. A keyword together with a `QMZConfig` instance
raises `TypeError` too.

A client holds open connections to the API. Close it with `client.close()` or use
it in a `with` block.

```python
with Qmz() as client:
    print(client.jobs.list(limit=5))
```

### The current client

Solvers use the current client. So do class methods such as `Job.retrieve`
and `Problem.create` and objects created without a client. An object returned
by a client keeps using that client.

- A `with` block on a client makes it the current client and closes it at the
  end.
- `use_client(client)` makes `client` the current client for a block and
  leaves it open.
- Outside every block the default client is used. By default it is a `Qmz()`
  that reads the environment. The SDK creates it on first use and closes it
  when the interpreter exits. Change it with `set_default_client(client)`.

```python
from qmz_core import Job, Qmz, set_default_client, use_client

first = Qmz(token="qmz_sk_first...")
second = Qmz(token="qmz_sk_second...")

set_default_client(first)
job = Job.retrieve(job_id)  # Uses first

with use_client(second):
    job = Job.retrieve(job_id)  # Uses second
```

The current client belongs to the current thread or asyncio task. A worker
thread sees it only when the thread starts with a copy of the context.
`asyncio.to_thread` makes that copy. `get_current_client()` returns the client
that a call would use.

## Environment variables

| Variable | Option |
| --- | --- |
| `QMZ_TOKEN` | `token`, the API key |
| `QMZ_API_URL` | `url`, the base URL of the API |

```shell
export QMZ_TOKEN="qmz_sk_..."
```

The variables are read when a configuration is created. Options from a file
or from keyword arguments are applied on top. A `QMZ_API_URL` that is not a
base URL raises `ValueError`.

## Config files

`load_config` creates a configuration from a Python or JSON file. Each call
returns a new `QMZConfig`.

```python
from qmz_core import Qmz
from qmz_core.client.config import load_config

config = load_config("path/to/config.json")  # Or config.py
client = Qmz(config)
```

A Python config file sets the options on the object that `get_config()`
returns.

```python
c = get_config()
c.QMZConfig.token = "qmz_sk_..."
```

The same configuration in JSON is the following.

```json
{"QMZConfig": {"token": "qmz_sk_..."}}
```

Given a path, `load_config` loads both the `.py` and the `.json` file with
that base name. The JSON file takes precedence when both exist. `load_config`
raises `FileNotFoundError` when neither exists. A file that fails to load
raises its own error.

`load_config` also accepts a `traitlets.config.Config` or a dict of sections.
Without an argument it reads only the environment.

### Generate a config file

`generate_py_config_file` writes a Python config file to start from. The file
holds every option with its default and its description. It never contains a
token read from the environment.

```python
from qmz_core.client.config import generate_py_config_file

generate_py_config_file("qmz_config.py")
```

## Change options at runtime

A client follows later changes to its own configuration. Its next requests
use the new values. Other clients are not affected.

```python
client.config.token = "qmz_sk_..."
client.config.url = "https://staging.example.com"
```

## Options

| Option | Default | Meaning |
| --- | --- | --- |
| `url` | `QMZ_API_URL` or `https://api.qmz.ai` | Base URL of the API. |
| `token` | `QMZ_TOKEN` | API key. It is sent to `url` only. |
| `allow_insecure_transport` | `False` | Send the credential without TLS to a host other than this machine. |
| `api_key_expiry_warning_days` | 14 | Days before the API key expires when the client starts to warn. |
| `ssl_context` | `True` | TLS certificate verification. The values are listed below. |
| `max_single_upload_size` | 64 MiB | Files larger than this, in bytes, are uploaded in parts. |
| `multipart_upload_chunk_size` | 32 MiB | Size in bytes of each part of a large file. At least 16 MiB. |
| `multipart_upload_thread_count` | number of CPUs, or 4 when unknown | Threads that upload the parts of a large file. |

### TLS verification

`ssl_context` applies to every connection to the API.

| Value | Effect |
| --- | --- |
| `True` | Verify certificates with the default CA bundle. |
| `False` | Do not verify certificates. |
| `ssl.SSLContext` | Verify with this context. Use it to trust a custom CA. |
| Path to a CA bundle or a directory of CA certificates | Verify with these certificates. This form emits a `DeprecationWarning`. |

```python
import ssl
from qmz_core import Qmz

context = ssl.create_default_context(cafile="/etc/ssl/certs/company-ca.pem")
client = Qmz(ssl_context=context)
```

## Authentication

The token is an API key that starts with `qmz_sk_`. The SDK sends it only to
the scheme, host and port of the configured `url`. Without TLS the key is sent
only to this machine. Set `allow_insecure_transport` to send it without TLS to
another host on a trusted network.

A truncated or mistyped `qmz_sk_` key raises `ValueError` because its
checksum does not match. A legacy key is a UUID without the `qmz_sk_` prefix.
The API accepts legacy keys until a date that it announces. The SDK warns
about a legacy key.

### Key expiry and rotation

By default a key expires 90 days after its creation. The SDK warns once per
key when the key is about to expire or is a legacy key. It issues an
`ApiKeyExpiryWarning` and logs the same message at WARNING level under the
`qmz_core` logger. By default the warning starts 14 days before the key
expires. Change the number of days with the option
`api_key_expiry_warning_days`.

```python
key = client.api_keys.retrieve_current()
print(key.status, key.expires_at)

new_key = client.api_keys.rotate_current()
```

`rotate_current` returns the new key and sets it as the client's token. The
new key has the name, scopes and lifetime of the replaced one. The API shows
the key in this response only. Store it where the program reads its key
from. By default the replaced key expires after 24 hours. Change it with the
argument `overlap_seconds`. A key can be rotated once.

`client.api_keys.revoke_current()` revokes the key at once together with
every key rotated from it. Use it when the key may have leaked. Rotation does
not help then because the replaced key stays valid during the overlap.

Create keys and list the keys of the account in the web app.

### Access tokens

An application that acts for a user through OAuth 2.0 sends that user's access
token instead of an API key.

```python
from qmz_core import use_access_token

with use_access_token(access_token):
    job = client.jobs.retrieve(job_id)
```

Inside the block the SDK authenticates every request to the API with the
token. The token applies only to the current thread or task. There it
replaces the configured API key of every client. A server that acts for
several users can therefore share one client. Requests to other hosts never
carry the token. The application obtains and refreshes it.

## Customize the configuration in an SDK

An SDK built on this package can read its own environment variables. It
subclasses `QMZConfig` and sets the subclass as the `config_class` of a client
subclass.

```python
from qmz_core import Qmz
from qmz_core.client.config import QMZConfig


class MyQMZConfig(QMZConfig):
    name = "my-api-sdk"
    url_env_vars = (*QMZConfig.url_env_vars, "MY_API_URL")
    token_env_vars = (*QMZConfig.token_env_vars, "MY_TOKEN")


class MyClient(Qmz):
    config_class = MyQMZConfig
```

| Class attribute | Meaning |
| --- | --- |
| `name` | Name written in generated config files. Its upper-case form with underscores is the prefix read by `load_config_environ`. |
| `url_env_vars` | Environment variables that set `url`. The first non-empty one is used. |
| `token_env_vars` | Environment variables that set `token`. The first non-empty one is used. |

`MyClient()` reads `MY_TOKEN` when `QMZ_TOKEN` is empty. The SDK's solvers use
`MyClient` inside `with MyClient():` and after `set_default_client(MyClient())`.
Config files may use the `QMZConfig` section or the `MyQMZConfig` section.
`load_config(source, config_class=MyQMZConfig)` and
`generate_py_config_file(filename, config_class=MyQMZConfig)` work with the
subclass directly.
