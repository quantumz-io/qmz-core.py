"""Conversion of the ``ssl_context`` option for httpx and websockets."""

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

import os
import ssl


def convert_to_httpx_verify(
    *,
    setting: ssl.SSLContext | str | bool,
) -> ssl.SSLContext | bool:
    """Convert the ``ssl_context`` option into httpx's ``verify`` argument.

    A string is the path of a CA file or directory. It gives a new default
    context that loads the certificates there. Other values pass unchanged.

    Raises:
        FileNotFoundError: ``setting`` is a path that does not exist.

    """
    if isinstance(setting, str):
        if os.path.isdir(setting):  # noqa: PTH112
            return ssl.create_default_context(capath=setting)
        return ssl.create_default_context(cafile=setting)
    return setting


def convert_to_websocket_ssl(
    *,
    verify: ssl.SSLContext | bool,
) -> ssl.SSLContext | None:
    """Convert httpx's ``verify`` argument into the ``ssl`` argument of websockets.

    True gives None so that websockets uses its default context. False gives
    a context that checks neither the host name nor the certificate.
    """
    if isinstance(verify, ssl.SSLContext):
        return verify
    if verify:
        return None
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context
