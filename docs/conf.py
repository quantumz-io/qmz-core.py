"""Sphinx configuration of the qmz_core documentation."""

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

import re
import sys
import typing as t
from importlib.metadata import version as package_version
from pathlib import Path

from docutils import nodes
from sphinx.ext import intersphinx
from sphinx.ext.autodoc import AttributeDocumenter
from sphinx.util.nodes import make_refnode
from sphinx.util.typing import stringify_annotation
from sphinxcontrib.autodoc_pydantic.directives.autodocumenters import (
    PydanticFieldDocumenter,
)

if t.TYPE_CHECKING:
    from sphinx.addnodes import pending_xref
    from sphinx.application import Sphinx
    from sphinx.environment import BuildEnvironment

sys.path.insert(0, str(Path(__file__).parent / '_ext'))

project = 'QMZ Core'
author = 'QUANTUMZ.IO sp. z o.o.'
copyright = '2025-2026, QUANTUMZ.IO sp. z o.o.'  # noqa: A001
release = package_version('qmz_core')
version = release

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.napoleon',
    'sphinx.ext.intersphinx',
    'sphinx.ext.viewcode',
    'sphinxcontrib.autodoc_pydantic',
    'myst_parser',
    'sphinx_copybutton',
    'sphinx_design',
    'traitlets_options',
]

exclude_patterns = ['_build']
source_suffix = {'.md': 'markdown', '.rst': 'restructuredtext'}

# Docstrings name documented objects in single backticks. Parameters and
# literals are in double backticks.
default_role = 'py:obj'

# Every reference must resolve. The exceptions are types that their projects
# do not publish in an object inventory.
nitpicky = True
nitpick_ignore = [
    ('py:class', 'dimod.views.quadratic.Linear'),
    ('py:class', 'dimod.views.quadratic.Quadratic'),
    ('py:class', 'h5py._hl.files.File'),
    ('py:class', 'httpx.Auth'),
    ('py:class', 'httpx.BaseTransport'),
    ('py:class', 'httpx.Response'),
    ('py:class', 'httpx.URL'),
    ('py:class', 'qmz_core.client.config._loading._ConfigT'),
]

# -- API reference ---------------------------------------------------------

# autodoc-pydantic builds on the class-based documenters.
autodoc_use_legacy_class_based = True
autodoc_member_order = 'bysource'
add_module_names = False
python_use_unqualified_type_names = True
autodoc_typehints = 'description'
autodoc_typehints_description_target = 'documented'
autodoc_preserve_defaults = True
autodoc_default_options = {
    'show-inheritance': True,
    'exclude-members': 'model_config',
}
maximum_signature_line_length = 88

# Without these the aliases are expanded to their full unions in signatures.
autodoc_type_aliases = {
    name: f'qmz_core.types.instance.{name}'
    for name in (
        'BiasesType', 'CouplingsType', 'InstanceLike', 'InstanceTuple', 'VartypeLike',
    )
}



napoleon_google_docstring = True
napoleon_numpy_docstring = False
napoleon_use_rtype = False

autodoc_pydantic_model_show_json = False
autodoc_pydantic_model_show_config_summary = False
autodoc_pydantic_model_show_validator_summary = False
autodoc_pydantic_model_show_validator_members = False
autodoc_pydantic_model_show_field_summary = False
autodoc_pydantic_model_member_order = 'bysource'
autodoc_pydantic_model_hide_paramlist = True
autodoc_pydantic_model_signature_prefix = 'class'
autodoc_pydantic_field_list_validators = False
autodoc_pydantic_field_show_alias = False

intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
    'numpy': ('https://numpy.org/doc/stable', None),
    'pydantic': ('https://docs.pydantic.dev/latest', None),
    'dimod': ('https://docs.dwavequantum.com/en/latest', None),
    'h5py': ('https://docs.h5py.org/en/stable', None),
    'traitlets': ('https://traitlets.readthedocs.io/en/stable', None),
}

# -- Guide pages -----------------------------------------------------------

myst_enable_extensions = ['colon_fence', 'deflist']
myst_heading_anchors = 4

# -- HTML output -----------------------------------------------------------

html_theme = 'furo'
html_title = 'QMZ Core'
html_static_path = ['_static']
html_css_files = ['custom.css']
html_show_sphinx = False

pygments_style = 'tango'
pygments_dark_style = 'one-dark'

html_theme_options = {
    'navigation_with_keys': True,
    'top_of_page_buttons': [],
    'light_css_variables': {
        'color-brand-primary': '#3d3fb8',
        'color-brand-content': '#3d3fb8',
        'color-api-name': '#1f2052',
        'color-api-pre-name': '#5a5f73',
    },
    'dark_css_variables': {
        'color-brand-primary': '#a5a8ff',
        'color-brand-content': '#a5a8ff',
        'color-api-name': '#d7d9ff',
        'color-api-pre-name': '#9aa0b5',
    },
}

copybutton_prompt_text = r'>>> |\.\.\. |\$ '
copybutton_prompt_is_regexp = True


_OBJECT_MODULES = {
    'ApiKey': 'qmz_core.api_keys',
    'File': 'qmz_core.files',
    'Job': 'qmz_core.jobs',
    'Problem': 'qmz_core.problems',
}
_OBJECT_MODULE_PREFIXES = tuple(f'{module}.' for module in _OBJECT_MODULES.values())
_TYPE_VARIABLE_OBJECTS = {f'{name}T': name for name in _OBJECT_MODULES}


def resolve_package_object(
    app: Sphinx,
    env: BuildEnvironment,
    node: pending_xref,
    contnode: nodes.Element,
) -> nodes.reference | None:
    """Link a name such as ``Jobs.wait`` written outside its module.

    A docstring names an object without its module. Sphinx only finds such a
    name inside the module that defines it. This handler links the name when
    exactly one documented object of the package ends with it. An object that
    autodoc also registers under its defining module counts once. A name that
    `Job`, `File`, `Problem` or `ApiKey` shares with its type links the object.
    A type variable such as ``JobT`` is shown and linked as the object that a
    `Qmz` client gives to the resource.
    """
    if node.get('refdomain') != 'py' or node.get('reftype') not in (
        'obj', 'class', 'exc',
    ):
        return None
    target = node['reftarget']
    object_name = _TYPE_VARIABLE_OBJECTS.get(target.rpartition('.')[2])
    if object_name is not None:
        target = object_name
        contnode = nodes.Text(object_name)
    python_domain = env.domains.python_domain
    matches = [
        (name, entry)
        for name, entry in python_domain.objects.items()
        if name.startswith('qmz_core.')
        and name.endswith(f'.{target}')
        and not entry.aliased
    ]
    if len(matches) > 1:
        matches = [
            (name, entry) for name, entry in matches
            if name.startswith(_OBJECT_MODULE_PREFIXES)
        ]
    if len(matches) != 1:
        return None
    name, entry = matches[0]
    return make_refnode(
        app.builder, node['refdoc'], entry.docname, entry.node_id, contnode, name,
    )


_ANNOTATION_TARGETS = {
    'BinaryQuadraticModel': 'dimod.binary.BinaryQuadraticModel',
    'Path': 'pathlib.Path',
    'SampleSet': 'dimod.SampleSet',
    'np.ndarray': 'numpy.ndarray',
}


def resolve_annotation(
    app: Sphinx,
    env: BuildEnvironment,
    node: pending_xref,
    contnode: nodes.Element,
) -> nodes.Element | None:
    """Link a type that an annotation names by its import alias.

    The package imports some types for type checking only. autodoc then shows
    the annotation as written, such as ``t.IO`` or ``SampleSet``. This handler
    looks the full name up in the inventories. A name of the typing module is
    shown as text when no inventory has it, as Sphinx does for ``typing.``.
    """
    if node.get('refdomain') != 'py':
        return None
    written = node['reftarget']
    if written.startswith('t.'):
        target = 'typing.' + written[2:]
    else:
        target = _ANNOTATION_TARGETS.get(written)
    if target is None:
        return None
    node['reftarget'] = target
    resolved = intersphinx.missing_reference(app, env, node, contnode)
    if resolved is None and target.startswith('typing.'):
        return contnode
    return resolved


# The resources name the class they return by a type variable such as JobT.
_BARE_OBJECT_NAME = re.compile(r'(?<![.\w])(ApiKey|File|Job|Problem)T?\b')


def qualify_object_names(  # noqa: PLR0913, PLR0917  autodoc passes all of them
    app: Sphinx,
    what: str,  # noqa: ARG001
    name: str,
    obj: object,  # noqa: ARG001
    options: dict,  # noqa: ARG001
    signature: str | None,  # noqa: ARG001
    return_annotation: str | None,  # noqa: ARG001
) -> None:
    """Name the objects in the recorded type hints of a signature.

    A hint that names a type imported only for type checking stays a bare name.
    `File`, `Job`, `Problem` and `ApiKey` exist in ``qmz_core.types`` and as
    objects. Signatures take and return the objects.
    """
    hints = app.env.current_document.autodoc_annotations.get(name, {})
    for key, hint in hints.items():
        hints[key] = _BARE_OBJECT_NAME.sub(
            lambda match: f'{_OBJECT_MODULES[match[1]]}.{match[1]}', hint,
        )


class _UnchangedAnnotations:
    """Mixin that stops autodoc from rewriting the annotations of a class.

    autodoc copies the annotations of every base class into the documented
    class as source text. Those of a base class from another package cannot be
    evaluated in the module of the class, so autodoc would show the source
    text of every attribute annotation.
    """

    def update_annotations(self, parent: object) -> None:
        """Keep the annotations of the class unchanged."""


class ClassAttributeDocumenter(_UnchangedAnnotations, AttributeDocumenter):
    """Document a class attribute with its evaluated type."""


class FieldDocumenter(_UnchangedAnnotations, PydanticFieldDocumenter):
    """Document a model field with its evaluated type."""

    def add_line(self, line: str, source: str, *lineno: int) -> None:
        """Drop the metadata of ``Annotated`` from the type line."""
        type_prefix = '   :type: '
        if line.startswith(type_prefix):
            # pydantic keeps the evaluated type without the Annotated metadata.
            field_type = self.parent.model_fields[self.objpath[-1]].annotation
            line = type_prefix + stringify_annotation(field_type, 'smart')
        super().add_line(line, source, *lineno)


def register_documenters(app: Sphinx) -> None:
    """Replace the attribute and field documenters with the ones above."""
    app.add_autodocumenter(ClassAttributeDocumenter, override=True)
    app.add_autodocumenter(FieldDocumenter, override=True)


def is_private_class(cls: type) -> bool:
    """Return whether ``cls`` lives in a module that a name part marks private."""
    return any(part.startswith('_') for part in cls.__module__.split('.'))


def replace_private_bases(
    _app: Sphinx, _name: str, _obj: object, _options: object, bases: list[type],
) -> None:
    """Show the nearest public ancestors in place of each private base."""
    public: list[type] = []
    pending = list(bases)
    while pending:
        cls = pending.pop(0)
        if is_private_class(cls):
            pending[:0] = [base for base in cls.__bases__ if base is not object]
        elif cls not in public:
            public.append(cls)
    bases[:] = public or [object]


def setup(app: Sphinx) -> None:
    """Register the documenters, the reference handlers and the base filter."""
    # autodoc registers its own documenters when the config is initialized.
    app.connect('builder-inited', register_documenters)
    app.connect('missing-reference', resolve_package_object)
    app.connect('missing-reference', resolve_annotation)
    # After autodoc records the type hints, which it does at the default priority.
    app.connect('autodoc-process-signature', qualify_object_names, priority=600)
    app.connect('autodoc-process-bases', replace_private_bases)
