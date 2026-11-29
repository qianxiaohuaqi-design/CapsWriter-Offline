"""Read-only installation inspection; no markers written and no engine loaded."""
from __future__ import annotations

import hashlib
import stat
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Mapping

from .catalog import ENGINE_MODELS, ModelSpec, engine_spec


class InstallState(str, Enum):
    NOT_INSTALLED = 'not_installed'
    PARTIAL = 'partial'
    PENDING = 'pending_verification'
    VERIFIED = 'verified'
    INVALID = 'corrupt_or_incompatible'


class RuntimeState(str, Enum):
    STOPPED = 'stopped'
    LOADING = 'loading'
    READY = 'ready'
    FAILED = 'failed'


@dataclass(frozen=True)
class InstallationStatus:
    model_id: str
    state: InstallState
    missing: tuple[Path, ...] = ()
    problems: tuple[str, ...] = ()
    variant_identified: bool = False

    @property
    def integrity_verified(self) -> bool:
        return self.state == InstallState.VERIFIED

    @property
    def legacy_usable(self) -> bool:
        """Compatibility policy only; not a promise of engine load success."""
        return self.state in (InstallState.PENDING, InstallState.VERIFIED)


def inspect_model(spec: ModelSpec, models_root: Path, *, verify_hashes: bool = False,
                  software_version: str | None = None,
                  file_paths: Mapping[str, Path] | None = None) -> InstallationStatus:
    """VERIFY requires hashing every file against catalog fingerprints.

    Archive hashes cannot validate extracted files. Legacy complete files remain
    pending. Explicit Qwen variants are not identified from a shared filename.
    Custom Python per-file paths are supported via file_paths, without relocation.
    """
    try:
        root = Path(models_root).resolve()
    except OSError:
        return InstallationStatus(spec.model_id, InstallState.INVALID, problems=('unreadable_model_root',))
    missing, problems = [], []
    present, matched = 0, 0
    if spec.layout_version not in spec.compatible_layout_versions:
        problems.append('incompatible_layout')
    if (spec.compatible_software_versions is not None and
            software_version not in spec.compatible_software_versions):
        problems.append('software_compatibility_unknown' if software_version is None else 'incompatible_software')
    for required in spec.files:
        explicit = file_paths is not None and required.relative_path in file_paths
        path = Path(file_paths[required.relative_path]) if explicit else root / required.relative_path
        try:
            # Explicit legacy paths are user configuration; catalog paths cannot
            # escape through a junction/symlink. Never recurse through model dirs.
            if not explicit and not path.resolve().is_relative_to(root):
                problems.append(f'outside_model_root:{required.relative_path}')
                continue
            info = path.stat()
            present += 1
            if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
                problems.append(f'invalid_file:{required.relative_path}')
                continue
            if required.size_bytes is not None and info.st_size != required.size_bytes:
                problems.append(f'size_mismatch:{required.relative_path}')
                continue
            with path.open('rb') as stream:
                if verify_hashes:
                    if required.sha256 is not None:
                        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                        if digest != required.sha256:
                            problems.append(f'hash_mismatch:{required.relative_path}')
                            continue
                        # Detect ordinary concurrent replacements/modifications.
                        after = path.stat()
                        if (after.st_size, after.st_mtime_ns, after.st_ino) != (info.st_size, info.st_mtime_ns, info.st_ino):
                            problems.append(f'changed_during_verification:{required.relative_path}')
                            continue
                        matched += 1
                    else:
                        stream.read(1)
                else:
                    stream.read(1)
        except FileNotFoundError:
            missing.append(path)
        except OSError:
            problems.append(f'unreadable:{required.relative_path}')
    if problems:
        state = InstallState.INVALID
    elif missing:
        state = InstallState.PARTIAL if present else InstallState.NOT_INSTALLED
    elif matched == len(spec.files):
        state = InstallState.VERIFIED
    else:
        state = InstallState.PENDING
    identified = bool(spec.variant) and (not spec.requires_variant_verification or state == InstallState.VERIFIED)
    return InstallationStatus(spec.model_id, state, tuple(missing), tuple(problems), identified)


def inspect_model_folder(engine_id: str, folder: Path) -> InstallationStatus:
    """Check a selected folder using the catalog's files below the model directory."""
    spec = engine_spec(engine_id)
    paths = {file.relative_path: folder / Path(file.relative_path).relative_to(spec.directory)
             for file in spec.files}
    return inspect_model(spec, folder, file_paths=paths)


def required_engine_files(model_paths) -> dict[str, list[Path]]:
    return {engine: [Path(getattr(model_paths, f.config_attribute)) for f in engine_spec(engine).files]
            for engine in ENGINE_MODELS}


def inspect_engine(engine_id: str, model_paths, *, verify_hashes: bool = False) -> InstallationStatus:
    spec = engine_spec(engine_id)
    paths = {f.relative_path: Path(getattr(model_paths, f.config_attribute)) for f in spec.files}
    return inspect_model(spec, Path(model_paths.model_dir), verify_hashes=verify_hashes, file_paths=paths)


def engine_install_statuses(model_paths, *, folders: Mapping[str, Path] | None = None) -> dict[str, dict]:
    """Compatibility adapter for the existing GUI. installed means legacy usable.

    Consumers must use integrity_verified for integrity claims. Runtime state is
    intentionally absent: neither files nor a listening port prove readiness.
    """
    result = {}
    for engine in ENGINE_MODELS:
        folder = (folders or {}).get(engine)
        status = inspect_model_folder(engine, folder) if folder else inspect_engine(engine, model_paths)
        result[engine] = {'installed': status.legacy_usable, 'missing': list(status.missing),
                          'state': status.state.value, 'integrity_verified': status.integrity_verified,
                          'problems': list(status.problems)}
    return result
