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

"""Atomic tests for qmz_core.client.api.resources.problems."""

from __future__ import annotations

import json

import pytest

from qmz_core import NotFoundError, Problem


def make_problem_json(problem_id: str = 'p1', name: str = 'prob') -> dict:
    return {
        'id': problem_id,
        'name': name,
        'createdAt': '2026-01-01T00:00:00Z',
        'updatedAt': '2026-01-01T00:00:00Z',
    }


class TestProblems:
    def test_create_posts_the_name_and_returns_a_problem(self, client, mock_api):
        mock_api.add('POST', '/problems', json=make_problem_json())
        problem = client.problems.create('prob')
        assert isinstance(problem, Problem)
        assert problem.name == 'prob'
        assert json.loads(
            mock_api.find_requests('POST', '/problems')[0].content,
        ) == {'name': 'prob'}

    def test_list_sends_name_as_q_with_a_default_limit(self, client, mock_api):
        mock_api.add('GET', '/problems', json={'data': [make_problem_json()]})
        problems = client.problems.list(name='pro')
        assert problems[0].id == 'p1'
        params = mock_api.find_requests('GET', '/problems')[0].url.params
        assert params['q'] == 'pro'
        assert params['_limit'] == '1000'

    def test_list_without_name_sends_no_query(self, client, mock_api):
        mock_api.add('GET', '/problems', json={'data': []})
        assert client.problems.list(limit=5) == []
        params = mock_api.find_requests('GET', '/problems')[0].url.params
        assert 'q' not in params
        assert params['_limit'] == '5'

    def test_retrieve_returns_the_problem(self, client, mock_api):
        mock_api.add('GET', '/problems/p1', json=make_problem_json())
        assert client.problems.retrieve('p1').id == 'p1'

    def test_retrieve_missing_raises_not_found(self, client, mock_api):
        mock_api.add(
            'GET', '/problems/p9', status_code=404,
            json={'message': 'no such problem'},
        )
        with pytest.raises(NotFoundError, match='no such problem'):
            client.problems.retrieve('p9')
