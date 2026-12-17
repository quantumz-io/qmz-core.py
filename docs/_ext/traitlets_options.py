"""Sphinx directive that documents the options of a traitlets class.

``.. traitlets-options:: package.module.Class`` writes one attribute entry
per configurable trait. An entry shows the default of the trait and its
``help`` text.
"""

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

import importlib
import typing as t

from docutils import nodes
from docutils.parsers.rst import directives
from docutils.statemachine import StringList
from sphinx.util.docutils import SphinxDirective

if t.TYPE_CHECKING:
    from sphinx.application import Sphinx


def _split_names(argument: str | None) -> set[str]:
    return {name.strip() for name in (argument or '').split(',') if name.strip()}


class TraitletsOptions(SphinxDirective):
    """Document every configurable trait of a traitlets class."""

    required_arguments = 1
    option_spec: t.ClassVar[dict] = {
        # Options whose default depends on the machine that builds the docs.
        'hide-default': directives.unchanged,
    }

    def run(self) -> list[nodes.Node]:
        """Return one attribute entry per configurable trait of the class."""
        module_name, _, class_name = self.arguments[0].rpartition('.')
        config_class = getattr(importlib.import_module(module_name), class_name)
        hidden_defaults = _split_names(self.options.get('hide-default'))

        lines = StringList()
        source = f'<traitlets-options {self.arguments[0]}>'
        for name, trait in sorted(config_class.class_traits(config=True).items()):
            entry = [f'.. py:attribute:: {name}']
            if name not in hidden_defaults:
                entry.append(f'   :value: {trait.default_value!r}')
            entry += ['', f'   {trait.help}', '']
            for line in entry:
                lines.append(line, source)
        container = nodes.container()
        self.state.nested_parse(lines, self.content_offset, container)
        return container.children


def setup(app: Sphinx) -> dict[str, t.Any]:
    """Register the directive."""
    app.add_directive('traitlets-options', TraitletsOptions)
    return {'parallel_read_safe': True, 'parallel_write_safe': True}
