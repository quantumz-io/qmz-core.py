"""Origins of URLs."""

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

import typing as t

import httpx

LOOPBACK_HOSTS = frozenset({'localhost', '127.0.0.1', '::1'})
"""Hosts that name this machine."""

_DEFAULT_PORTS = {'http': 80, 'https': 443}


def get_origin(url: httpx.URL | str) -> tuple[str, str, t.Optional[int]]:
    """Return the scheme, host and effective port of ``url``.

    The port is None when ``url`` gives none and its scheme is neither http
    nor https.
    """
    url = httpx.URL(url)
    return (url.scheme, url.host, url.port or _DEFAULT_PORTS.get(url.scheme))
