"""Upload of a local file to the pre-signed storage URLs of a new file."""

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
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

from pydantic import TypeAdapter
from typing_extensions import TypedDict

from qmz_core.client.api.resources.files._records import (
    FileRecords,
    FileT,
    get_collection_path,
    get_file_path,
)
from qmz_core.errors import ConflictError
from qmz_core.types._base import QmzModel
from qmz_core.types.file import File  # noqa: TC001  pydantic needs it at runtime

if t.TYPE_CHECKING:
    from pathlib import Path

    from qmz_core.client.api.resources._base import ResourceClient


STORAGE_PUT_TIMEOUT = 3600
"""Seconds allowed for the upload of one part to storage."""


def is_azure_blob_url(url: str) -> bool:
    """Whether ``url`` points to Azure Blob Storage."""
    return (urlparse(url).netloc or '').endswith('.blob.core.windows.net')


class UploadPart(TypedDict):
    """Pre-signed URL of one part of a multipart upload."""

    part_number: int
    upload_url: str
    expires_at: datetime


class SingleUploadPlan(QmzModel):
    """Plan that sends a file in one request to a pre-signed URL."""

    file: File
    upload_url: str
    expires_at: datetime


class MultipartUploadPlan(QmzModel):
    """Plan that sends a file in parts to pre-signed URLs."""

    file: File
    chunks: list[UploadPart]


UploadPlan = t.Union[SingleUploadPlan, MultipartUploadPlan]

upload_plan_adapter: TypeAdapter[UploadPlan] = TypeAdapter(UploadPlan)


def _check_not_expired(expires_at: datetime, what: str) -> None:
    if datetime.now(timezone.utc) > expires_at:
        msg = (
            f'{what} has expired. Please request a new upload URL and retry '
            'the upload.'
        )
        raise ValueError(msg)


def send_single(
    client: ResourceClient,
    plan: SingleUploadPlan,
    path: Path,
    callback: t.Callable[[int], None],
) -> dict[str, t.Any]:
    """Send the content of ``path`` to the URL of ``plan``.

    The URL is checked for expiry first. ``callback`` then receives the number
    of bytes sent.

    Returns:
        The body of the request that completes the upload.

    Raises:
        ValueError: The upload URL has expired.

    """
    _check_not_expired(plan.expires_at, 'Upload URL')
    headers = {}
    if is_azure_blob_url(plan.upload_url):
        # Azure's Put Blob operation requires the blob type header.
        headers['x-ms-blob-type'] = 'BlockBlob'
    data = path.read_bytes()
    client._storage.put(  # noqa: SLF001
        plan.upload_url, data, headers=headers, timeout=STORAGE_PUT_TIMEOUT,
    )
    callback(len(data))
    return {}


def send_multipart(
    client: ResourceClient,
    plan: MultipartUploadPlan,
    path: Path,
    callback: t.Callable[[int], None],
) -> dict[str, t.Any]:
    """Send the parts of ``path`` to the URLs of ``plan`` in parallel.

    The part size and the number of threads come from the config of
    ``client``. Each part URL is checked for expiry before its part is sent.
    ``callback`` receives the number of bytes of each sent part in part order
    and in the calling thread.

    Returns:
        The body of the request that completes the upload.

    Raises:
        ValueError: The upload URL of a part has expired.

    """
    chunk_size = client.config.multipart_upload_chunk_size

    def send_part(upload_part: UploadPart) -> tuple[dict[str, t.Any], int]:
        part_number = upload_part['part_number']
        _check_not_expired(
            upload_part['expires_at'], f'Upload URL for part {part_number}',
        )
        offset = (part_number - 1) * chunk_size
        length = min(chunk_size, plan.file.size - offset)
        with path.open('rb') as f:
            f.seek(offset)
            data = f.read(length)
        response = client._storage.put(  # noqa: SLF001
            upload_part['upload_url'], data, timeout=STORAGE_PUT_TIMEOUT,
        )
        completed_part: dict[str, t.Any] = {'part_number': part_number}
        # Azure answers a block upload without an ETag. The API requires it for
        # S3 and refuses the completion when it is missing.
        etag = response.headers.get('ETag')
        if etag is not None:
            completed_part['etag'] = etag
        return completed_part, len(data)

    completed_parts = []
    with ThreadPoolExecutor(client.config.multipart_upload_thread_count) as executor:
        for completed_part, sent in executor.map(send_part, plan.chunks):
            callback(sent)
            completed_parts.append(completed_part)
    return {'parts': completed_parts}


def _ignore_progress(_: int) -> None:
    pass


class DirectFileUploads(FileRecords[FileT]):
    """Uploads that send the content to storage URLs given by the API."""

    def _request_upload_plan(
        self,
        name: str,
        size: int,
        *,
        problem_id: str | None,
        force: bool,
    ) -> UploadPlan:
        """Register a new file for a direct upload to storage.

        A file larger than `QMZConfig.max_single_upload_size` is uploaded in parts of
        `QMZConfig.multipart_upload_chunk_size` bytes.

        Raises:
            ConflictError: A file with this name is still uploading. Without
                ``force`` a completed file with this name also conflicts. The
                message says how to resolve it.

        """
        config = self._client.config
        if size <= config.max_single_upload_size:
            num_parts = 0
        else:
            num_parts = size // config.multipart_upload_chunk_size + bool(
                size % config.multipart_upload_chunk_size,
            )
        try:
            response = self._http.post(
                f'{get_collection_path(problem_id)}/direct',
                json={
                    'file_name': name,
                    'size': size,
                    'num_chunks': num_parts,
                    'force': force,
                },
            )
        except ConflictError as err:
            problem_arg = '' if problem_id is None else f', problem_id={problem_id!r}'
            cancel_hint = (
                'cancel that upload with '
                f'client.files.find({name!r}{problem_arg}).cancel_upload()'
            )
            if force:
                msg = (
                    f"File '{name}' is still uploading on the server. Wait for "
                    f"that upload to finish, {cancel_hint}, or use another name."
                )
            else:
                msg = (
                    f"File '{name}' already exists on the server or is still "
                    "uploading. Pass force=True to replace a completed file, "
                    f"or {cancel_hint}."
                )
            raise ConflictError(msg, response=err.response) from err
        return self._validate(upload_plan_adapter, response)

    def _upload_direct(
        self,
        plan: UploadPlan,
        path: Path,
        upload_callback: t.Callable[[int], None] | None,
    ) -> FileT:
        """Send ``path`` to storage as ``plan`` says and complete the upload.

        ``upload_callback`` receives the number of bytes of each sent part. A
        failure cancels the upload through the API before it is raised.
        """
        upload_callback = upload_callback or _ignore_progress
        try:
            if isinstance(plan, MultipartUploadPlan):
                body = send_multipart(self._client, plan, path, upload_callback)
            else:
                body = send_single(self._client, plan, path, upload_callback)
            response = self._http.post(
                f'{get_file_path(plan.file)}/direct/complete', json=body,
            )
            return self._parse(response, self._file_class)
        except BaseException:
            self._cancel_after_error(plan.file)
            raise
