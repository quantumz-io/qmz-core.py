"""Endpoints of the files that exist."""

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

import logging
import typing as t

import httpx

from qmz_core.client.api.resources._base import APIResource, ResourceClient
from qmz_core.errors import QmzError
from qmz_core.types.file import File

_logger = logging.getLogger(__name__)

FileT = t.TypeVar('FileT', bound=File)


def get_file_path(file: File) -> str:
    """Return the API path of ``file``, under its problem when it has one."""
    if file.problem_id is None:
        return f'files/{file.id}'
    return f'problems/{file.problem_id}/files/{file.id}'


def get_collection_path(problem_id: str | None) -> str:
    """Return the API path of the temporary files, or of the files of a problem."""
    if problem_id is None:
        return 'files'
    return f'problems/{problem_id}/files'


def _check_upload_ack(ack: bytes, sent: int) -> None:
    """Raise ConnectionError unless ``ack`` confirms ``sent`` bytes.

    The API answers each chunk with its length as three little-endian bytes.
    """
    if int.from_bytes(ack, 'little') != sent:
        msg = (f'The API acknowledged {ack!r} for a chunk of {sent} bytes. '
               'The upload is canceled.')
        raise ConnectionError(msg)


class FileRecords(APIResource, t.Generic[FileT]):
    """Endpoints that read, register, fill, download and delete files.

    `Files` adds the uploads. Every method raises `APIStatusError` when the API
    refuses a request.
    """

    def __init__(self, client: ResourceClient, file_class: type[FileT]) -> None:
        """Create the resource of ``client`` that returns ``file_class``."""
        super().__init__(client)
        self._file_class = file_class

    def retrieve(self, file_id: str) -> FileT:
        """Get a file by its id."""
        response = self._http.get(f'files/{file_id}')
        return self._parse(response, self._file_class)

    def list(
        self,
        name: str | None = None,
        limit: int = 1000,
        *,
        exact: bool = False,
        problem_id: str | None = None,
    ) -> list[FileT]:
        """Get files of the user, newest first.

        Args:
            name: Keep only the files whose name contains this text. None keeps
                every file.
            limit: Maximum number of files to return.
            exact: Keep only the files whose name equals ``name``.
            problem_id: List the files of this problem. None lists every file
                of the user.

        Returns:
            The matching files.

        """
        params: dict[str, int | str] = {
            '_limit': limit,
            '_sort': 'created_at',
            '_order': 'desc',
        }
        if name and exact:
            params['name'] = name
        elif name:
            params['q'] = name
        response = self._http.get(get_collection_path(problem_id), params=params)
        return self._parse_page(response, self._file_class)

    def find(self, name: str, *, problem_id: str | None = None) -> FileT | None:
        """Get a file by its exact name.

        Args:
            name: Name of the file.
            problem_id: Problem to search in. Without it only temporary files are
                searched.

        Returns:
            The file, or None when no file has this name.

        """
        params: dict[str, t.Any] = {'name': name, '_limit': 1}
        if problem_id is None:
            params['no_problem'] = True
        response = self._http.get(get_collection_path(problem_id), params=params)
        files = self._parse_page(response, self._file_class)
        return files[0] if files else None

    def create(
        self,
        name: str,
        size: int,
        *,
        problem_id: str | None = None,
        force: bool = False,
    ) -> FileT:
        """Register a new file without content.

        The file has no content until `upload_content` sends it.

        Args:
            name: Name of the file. It must end with a supported extension such as
                ``.h5``, ``.txt`` or ``.csv``.
            size: Size of the content in bytes.
            problem_id: Problem that the file belongs to. Without it the file is
                temporary.
            force: Replace a completed file with the same name. A file whose upload
                failed, was canceled or was removed is always replaced. A file that
                is still uploading is never replaced.

        Returns:
            The new file.

        Raises:
            ConflictError: A file with this name is still uploading. Without
                ``force`` a completed file with this name also conflicts.

        """
        response = self._http.post(
            f'{get_collection_path(problem_id)}/upload-request',
            json={'file_name': name, 'size': size, 'force': force},
        )
        return self._parse(response, self._file_class)

    def upload_content(
        self,
        file: File,
        content: t.IO[bytes],
        *,
        chunk_size: int = 1024 * 1024,
        upload_callback: t.Callable[[int], None] | None = None,
    ) -> FileT:
        """Upload the content of a file that `create` registered.

        The file is retrieved again after the upload. A failure cancels the
        upload through the API before it is raised.

        Args:
            file: The registered file.
            content: Binary file object to read from.
            chunk_size: Size in bytes of each sent chunk.
            upload_callback: Called with the number of bytes of each sent chunk.

        Returns:
            The file after the upload.

        Raises:
            ConnectionError: The API received a number of bytes that differs
                from the sent chunk.

        """
        path = f'{get_file_path(file)}/upload/ws'
        try:
            with self._http.open_websocket(path) as ws:
                while data := content.read(chunk_size):
                    ws.send(data)
                    _check_upload_ack(ws.recv(decode=False), len(data))
                    if upload_callback is not None:
                        upload_callback(len(data))
                ws.send(b'')
        except BaseException:
            self._cancel_after_error(file)
            raise
        return self.retrieve(file.id)

    def download(
        self, file: File, destination: t.IO[bytes], chunk_size: int = 1024 * 1024,
    ) -> None:
        """Download the content of a file.

        The content is written to ``destination``.

        Args:
            file: The file.
            destination: Binary file object to write to.
            chunk_size: Size in bytes of the chunks written to ``destination``.

        """
        if file.problem_id is None:
            url_response = self._http.get(f'files/{file.id}/download')
        else:
            url_response = self._http.get(get_file_path(file))
        url = self._parse_string(url_response)
        with self._storage.stream(url) as response:
            for chunk in response.iter_bytes(chunk_size):
                destination.write(chunk)

    def cancel_upload(self, file_id: str) -> None:
        """Cancel the upload of a file."""
        self._http.delete(f'files/{file_id}/cancel')

    def delete(self, file_id: str) -> None:
        """Delete a file and its content."""
        self._http.delete(f'files/{file_id}')

    def _find_completed(self, name: str, problem_id: str | None) -> FileT | None:
        """Return the file named ``name`` if its upload completed."""
        file = self.find(name, problem_id=problem_id)
        if file is None or file.status != 'completed':
            return None
        return file

    def _cancel_after_error(self, file: File) -> None:
        """Cancel the upload of ``file`` after an upload error.

        An API or HTTP error of the cancel request is logged as a warning and not
        raised. The caller then receives the original upload error. Any other
        error of the cancel propagates.
        """
        try:
            self.cancel_upload(file.id)
        except (QmzError, httpx.HTTPError):
            _logger.warning(
                'Failed to cancel upload for file %s after an upload error.',
                file.id,
                exc_info=True,
            )
