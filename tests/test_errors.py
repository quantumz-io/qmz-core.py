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

"""Atomic tests for the errors and for the mapping of a status to an error."""

import httpx
import pytest

from qmz_core.client.api._http.status_errors import (
    build_status_error,
    raise_for_status,
)
from qmz_core.errors import (
    APIStatusError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    QmzError,
    RateLimitError,
    UnprocessableEntityError,
)


def _make_response(status_code: int, **kwargs) -> httpx.Response:
    return httpx.Response(
        status_code,
        request=httpx.Request('GET', 'https://api.test/x'),
        **kwargs,
    )


class TestStatusError:
    @pytest.mark.parametrize(
        ('status', 'error_class'),
        [
            (400, BadRequestError),
            (401, AuthenticationError),
            (403, PermissionDeniedError),
            (404, NotFoundError),
            (409, ConflictError),
            (422, UnprocessableEntityError),
            (429, RateLimitError),
            (500, InternalServerError),
            (502, InternalServerError),
            (503, InternalServerError),
        ],
    )
    def test_status_selects_the_class(self, status, error_class):
        error = build_status_error(_make_response(status, json={'message': 'm'}))
        assert type(error) is error_class
        assert isinstance(error, APIStatusError)
        assert isinstance(error, QmzError)

    @pytest.mark.parametrize('status', [302, 405, 418])
    def test_other_status_is_the_base_class(self, status):
        error = build_status_error(_make_response(status, text='x'))
        assert type(error) is APIStatusError

    def test_json_message_is_the_message(self):
        body = {'message': 'quota exceeded', 'code': 7}
        error = build_status_error(_make_response(400, json=body))
        assert error.message == 'quota exceeded'
        assert error.status_code == 400

    def test_json_without_message_is_shown_whole(self):
        error = build_status_error(_make_response(400, json={'detail': 'bad'}))
        assert error.message == '{"detail":"bad"}'

    def test_non_string_message_is_shown_whole(self):
        error = build_status_error(_make_response(400, json={'message': ['a', 'b']}))
        assert 'a' in error.message
        assert error.message.startswith('{')

    def test_text_body_is_the_message(self):
        error = build_status_error(_make_response(500, content=b'upstream exploded'))
        assert error.message == 'upstream exploded'

    def test_empty_body_uses_the_reason_phrase(self):
        assert build_status_error(_make_response(404)).message == 'Not Found'

    def test_given_message_replaces_the_body(self):
        response = _make_response(409, json={'message': 'body'})
        error = build_status_error(response, message='explained')
        assert error.message == 'explained'
        assert type(error) is ConflictError

    def test_error_text_names_status_method_and_url(self):
        error = build_status_error(_make_response(404, json={'message': 'gone'}))
        assert str(error) == '404 for GET https://api.test/x: gone'

    def test_error_text_drops_the_query(self):
        response = httpx.Response(
            403, content=b'denied',
            request=httpx.Request('PUT', 'https://blob.test/up?sig=secret'),
        )
        error = build_status_error(response)
        assert 'secret' not in str(error)
        assert str(error) == '403 for PUT https://blob.test/up: denied'

    def test_error_keeps_the_response(self):
        response = _make_response(400, json={'message': 'm'})
        assert build_status_error(response).response is response

    def test_streamed_body_is_read(self):
        response = httpx.Response(
            500,
            stream=httpx.ByteStream(b'streamed failure'),
            request=httpx.Request('GET', 'https://api.test/x'),
        )
        assert build_status_error(response).message == 'streamed failure'


class TestRaiseForStatus:
    @pytest.mark.parametrize('status', [200, 201, 204])
    def test_success_returns_the_response(self, status):
        response = _make_response(status)
        assert raise_for_status(response) is response

    def test_unfollowed_redirect_raises(self):
        with pytest.raises(APIStatusError) as failure:
            raise_for_status(_make_response(302, headers={'Location': 'https://elsewhere.test'}))
        assert failure.value.status_code == 302

    def test_error_raises_the_matching_class(self):
        with pytest.raises(NotFoundError, match='gone'):
            raise_for_status(_make_response(404, json={'message': 'gone'}))
