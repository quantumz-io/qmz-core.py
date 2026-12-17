"""Creation of a `QMZConfig` from a config source, and config file generation."""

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
import os
import typing as t
from pathlib import Path

from traitlets.config import Config

from qmz_core.client.config._config import QMZConfig

ConfigLike = t.Union[Config, dict[str, t.Any], Path, str]
"""A traitlets ``Config``, a dict of sections, or the path of a JSON or Python
config file."""

_ConfigT = t.TypeVar('_ConfigT', bound=QMZConfig)

_logger = logging.getLogger(__name__)


@t.overload
def load_config(source: ConfigLike | None = None) -> QMZConfig: ...


@t.overload
def load_config(
    source: ConfigLike | None = None, *, config_class: type[_ConfigT],
) -> _ConfigT: ...


def load_config(
    source: ConfigLike | None = None,
    *,
    config_class: type[QMZConfig] = QMZConfig,
) -> QMZConfig:
    """Create a config from a source.

    Options the source leaves out take their defaults. `url` and `token` fall
    back to the environment variables of ``config_class``.

    A path loads the ``.py`` and the ``.json`` file with its base name. Its
    extension is ignored. When both files set an option the JSON file wins.
    One of the two files must exist. The error of a file that fails to load
    propagates.

    Args:
        source: A traitlets ``Config``, a dict of sections, or the path of a
            JSON or Python config file. By default only the environment is read.
        config_class: `QMZConfig` or a subclass of it.

    Returns:
        A new instance of ``config_class``.

    Raises:
        TypeError: ``source`` has an unsupported type, or ``config_class`` is
            not a subclass of `QMZConfig`.
        FileNotFoundError: ``source`` is a path and neither the ``.py`` nor the
            ``.json`` file with its base name exists.

    """
    if not (isinstance(config_class, type) and issubclass(config_class, QMZConfig)):
        msg = f'Expected a subclass of QMZConfig, got {config_class!r}.'
        raise TypeError(msg)
    if source is None:
        return config_class()
    if isinstance(source, Config):
        return config_class(config=source)
    if isinstance(source, dict):
        # Config() turns nested dicts into Config sections. traitlets cannot
        # copy the sections of a plain dict.
        return config_class(config=Config(source))
    if isinstance(source, (Path, str)):
        # The traitlets loaders expand the user and the variables the same way.
        path = Path(os.path.expandvars(Path(source).expanduser()))
        base, _ext = os.path.splitext(path.name)  # noqa: PTH122
        candidates = [path.parent / (base + ext) for ext in ('.py', '.json')]
        if not any(candidate.is_file() for candidate in candidates):
            msg = (f'No config file for {source}. Neither {candidates[0]} nor '
                   f'{candidates[1]} exists.')
            raise FileNotFoundError(msg)
        config = config_class()
        config.load_config_file(path.name, path=str(path.parent))
        return config
    msg = (f'Unsupported config type {type(source).__name__}. Expected a '
           'traitlets Config, a dict, a Path or a str.')
    raise TypeError(msg)


def generate_py_config_file(
    filename: str | Path,
    *,
    config_class: type[QMZConfig] = QMZConfig,
) -> None:
    """Write a Python config file that holds the default of every option.

    A token or URL set in the environment is not written.

    Args:
        filename: Path of the file to write. An existing file is overwritten.
        config_class: The config class whose options are written.

    """
    section = config_class.__name__
    lines = [f'# Configuration file for {config_class.name}.']
    lines.append('')
    lines.append('c = get_config()  #' + 'noqa')
    lines.append('')
    for _, trait in sorted(config_class.class_traits(config=True).items()):
        assignment = f'c.{section}.{trait.name} = {trait.default_value!r}'
        lines.append(assignment)

        if help_lines := config_class.class_get_trait_help(trait).splitlines():
            lines[-1] += f'  # {help_lines[0]}'
            spaces = ' ' * len(assignment)
            lines.extend(
                f'{spaces}  # {line}' for line in help_lines[1:] if line.strip()
            )
            lines.append('')

    with Path(filename).open('w') as f:
        f.write('\n'.join(lines))
    _logger.info('Generated config file: %s', filename)
