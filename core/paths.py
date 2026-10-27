"""Side-effect-free path resolution. Importing this module never creates data.

Source/portable callers pass their historical root to preserve existing layouts.
Installed mode is explicit; provisioning/migration of Python configs is separate.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Mapping


class Layout(str, Enum):
    SOURCE = 'source'
    PORTABLE = 'portable'
    INSTALLED = 'installed'


def _absolute(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError('Path roots must be absolute')
    return path.resolve()


@dataclass(frozen=True)
class AppPaths:
    layout: Layout
    resource_dir: Path
    user_data_dir: Path
    models_dir: Path
    download_cache_dir: Path

    @property
    def logs_dir(self) -> Path:
        return self.user_data_dir / 'logs'

    @property
    def gui_data_dir(self) -> Path:
        return self.user_data_dir / 'web_gui'

    @property
    def history_file(self) -> Path:
        return self.gui_data_dir / 'input_history.jsonl'

    @property
    def history_clear_marker(self) -> Path:
        return self.gui_data_dir / 'input_history_cleared_at.txt'

    @property
    def private_config_file(self) -> Path:
        return self.gui_data_dir / 'private_config.json'

    @property
    def config_backups_dir(self) -> Path:
        return self.gui_data_dir / 'config_backups'

    @property
    def transcription_dir(self) -> Path:
        return self.gui_data_dir / 'outputs'


def resolve_paths(*, mode: str | Layout | None = None,
                  resource_root: Path | None = None,
                  legacy_root: Path | None = None,
                  local_app_data: Path | None = None,
                  model_root: Path | None = None,
                  frozen: bool | None = None,
                  environ: Mapping[str, str] | None = None) -> AppPaths:
    """Resolve paths only; no permission probes, mkdir, migration or fallbacks.

    Frozen defaults to portable, never installed. Historical module-relative roots
    remain authoritative in legacy layouts (including existing internal/ layouts).
    An unwritable installed root is reported by the eventual writer, not silently
    redirected into the installation directory.
    """
    env = os.environ if environ is None else environ
    frozen = bool(getattr(sys, 'frozen', False)) if frozen is None else frozen
    layout = Layout(mode or env.get('CAPSWRITER_LAYOUT') or
                    (Layout.PORTABLE if frozen else Layout.SOURCE))
    resources = _absolute(resource_root if resource_root is not None else
                          Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent)))
    legacy = _absolute(legacy_root) if legacy_root is not None else resources
    if layout == Layout.INSTALLED:
        override = env.get('CAPSWRITER_DATA_DIR')
        if override:
            data = _absolute(override)
        else:
            local = local_app_data if local_app_data is not None else env.get('LOCALAPPDATA')
            if not local:
                raise ValueError('Installed Windows layout requires LOCALAPPDATA or CAPSWRITER_DATA_DIR')
            data = _absolute(local) / 'CapsWriter'
    else:
        data = legacy
    models = _absolute(model_root) if model_root is not None else data / 'models'
    return AppPaths(layout, resources, data, models, data / 'cache' / 'downloads')


def get_paths(*, legacy_root: Path | None = None) -> AppPaths:
    return resolve_paths(legacy_root=legacy_root)
