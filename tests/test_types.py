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

"""Atomic tests for qmz_core.types and the response parsing of the resources."""

import enum
import typing as t

import httpx
import pytest
from pydantic import Field, ValidationError

from qmz_core.client.api.resources._base import APIResource
from qmz_core.files import File
from qmz_core.types._base import IdentifiedModel


class Widget(IdentifiedModel):
    display_name: str = ''
    count: int = 0
    color: t.Optional[str] = None


class Shade(enum.Enum):
    DARK = 'dark'


class Swatch(IdentifiedModel):
    shade: Shade


def _make_response(payload: t.Any) -> httpx.Response:
    return httpx.Response(
        200,
        json=payload,
        request=httpx.Request('GET', 'https://api.test/widgets'),
    )


class TestValidation:
    def test_populates_by_camel_alias(self):
        widget = Widget.model_validate({'id': 'w1', 'displayName': 'spam'})
        assert widget.display_name == 'spam'

    def test_populates_by_field_name(self):
        widget = Widget.model_validate({'id': 'w1', 'display_name': 'spam'})
        assert widget.display_name == 'spam'

    def test_extra_keys_are_ignored(self):
        widget = Widget.model_validate({'id': 'w1', 'unknownKey': 1})
        assert widget.id == 'w1'

    def test_id_is_required(self):
        with pytest.raises(ValidationError):
            Widget.model_validate({'display_name': 'no id'})

    def test_id_is_frozen(self):
        widget = Widget(id='w1')
        with pytest.raises(ValidationError):
            widget.id = 'w2'

    def test_id_with_a_default_in_a_subclass_is_frozen(self):
        class Fixed(IdentifiedModel):
            id: str = 'fixed'
            count: int = 0

        fixed = Fixed()
        fixed.count = 1
        with pytest.raises(ValidationError, match='frozen'):
            fixed.id = 'other'
        assert (fixed.id, fixed.count) == ('fixed', 1)

    def test_id_is_frozen_whatever_its_declaration(self):
        class Unfrozen(IdentifiedModel):
            id: 'Later' = Field(default='unfrozen', frozen=False)
            note: str = ''

        Later = str  # model_rebuild finds it in this frame.
        # True: the class was incomplete until Later existed.
        assert Unfrozen.model_rebuild() is True
        unfrozen = Unfrozen()
        with pytest.raises(ValidationError) as on_set:
            unfrozen.id = 'other'
        with pytest.raises(ValidationError) as on_delete:
            del unfrozen.id
        assert unfrozen.id == 'unfrozen'
        for error, value in ((on_set.value, 'other'), (on_delete.value, None)):
            assert error.title == 'Unfrozen'
            assert error.errors(include_url=False) == [{
                'type': 'frozen_field',
                'loc': ('id',),
                'msg': 'Field is frozen',
                'input': value,
            }]
        del unfrozen.note
        assert 'note' not in unfrozen.__dict__

    def test_enum_field_holds_the_value(self):
        assert Swatch.model_validate({'id': 's1', 'shade': 'dark'}).shade == 'dark'


class TestListParsing:
    @pytest.fixture
    def resource(self, client):
        return APIResource(client)

    def test_parse_list(self, resource):
        response = _make_response([{'id': 'w1'}, {'id': 'w2'}])
        widgets = resource._parse_list(response, Widget)
        assert [w.id for w in widgets] == ['w1', 'w2']

    def test_parse_page(self, resource):
        response = _make_response({'data': [{'id': 'w1'}], 'total': 1})
        widgets = resource._parse_page(response, Widget)
        assert [w.id for w in widgets] == ['w1']

    def test_parse_page_without_data_raises(self, resource):
        with pytest.raises(ValidationError):
            resource._parse_page(_make_response({'items': []}), Widget)


class TestFile:
    @pytest.mark.parametrize(('problem_id', 'expected'), [(None, True), ('p1', False)])
    def test_is_temporary(self, problem_id, expected):
        file = File(
            id='f1', name='m.h5', size=1, uploaded_bytes=1, status='completed',
            created_at='2026-12-15T10:00:00Z', problem_id=problem_id,
        )
        assert file.is_temporary is expected
