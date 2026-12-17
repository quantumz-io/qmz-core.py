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

"""Atomic tests for qmz_core.client._context."""

import contextvars
import threading

import pytest

from qmz_core import Qmz, get_current_client, set_default_client, use_client


def make_client(name: str) -> Qmz:
    return Qmz(token=f'{name}-token', url=f'https://{name}.test')


@pytest.fixture
def first():
    client = make_client('first')
    yield client
    client.close()


@pytest.fixture
def second():
    client = make_client('second')
    yield client
    client.close()


class TestUseClient:
    def test_sets_and_restores_the_client(self, first, second):
        set_default_client(first)
        with use_client(second) as used:
            assert used is second
            assert get_current_client() is second
        assert get_current_client() is first

    def test_blocks_nest(self, first, second):
        with use_client(first):
            with use_client(second):
                assert get_current_client() is second
            assert get_current_client() is first

    def test_other_thread_sees_the_default_client(self, first, second):
        set_default_client(first)
        seen = []
        with use_client(second):
            thread = threading.Thread(target=lambda: seen.append(get_current_client()))
            thread.start()
            thread.join()
        assert seen == [first]

    def test_copied_context_carries_the_client(self, second):
        with use_client(second):
            context = contextvars.copy_context()
        assert context.run(get_current_client) is second


class TestClientAsContext:
    def test_creating_a_client_does_not_select_it(self, first):
        set_default_client(first)
        other = make_client('other')
        assert get_current_client() is first
        other.close()

    def test_with_selects_the_client_and_restores_the_previous(self, first):
        set_default_client(first)
        with make_client('second') as second:
            assert get_current_client() is second
        assert get_current_client() is first
        assert second._http._http.is_closed

    def test_nested_with_blocks_restore_in_order(self):
        with make_client('outer') as outer:
            with make_client('inner') as inner:
                assert get_current_client() is inner
            assert get_current_client() is outer


class TestDefaultClient:
    def test_created_from_the_environment_once(self, monkeypatch):
        monkeypatch.setenv('QMZ_API_URL', 'https://env.test')
        created = get_current_client()
        assert str(created._http.base_url) == 'https://env.test'
        assert get_current_client() is created

    def test_replacing_closes_the_created_client(self, first):
        created = get_current_client()
        set_default_client(first)
        assert created._http._http.is_closed
        assert get_current_client() is first

    def test_replacing_keeps_a_given_client_open(self, first, second):
        set_default_client(first)
        set_default_client(second)
        assert not first._http._http.is_closed
        assert get_current_client() is second

    def test_setting_the_created_client_keeps_it_open(self):
        created = get_current_client()
        set_default_client(created)
        assert not created._http._http.is_closed
        assert get_current_client() is created

    def test_none_creates_a_new_client_on_next_use(self, first):
        set_default_client(first)
        set_default_client(None)
        assert get_current_client() is not first
