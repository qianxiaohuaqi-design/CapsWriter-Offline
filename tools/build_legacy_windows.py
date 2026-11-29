"""Build a model-free legacy Windows installer using only a committed source tree."""
import argparse
import ast
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "2.6.0"
GGUF_ROOTS = tuple(f"core/server/engines/{name}/inference/bin/" for name in (
    "fun_asr_gguf", "qwen_asr_gguf", "force_aligner_gguf"))
HEX64 = re.compile(r"[0-9a-f]{64}")
PRIVATE_NAMES = {"input_history.jsonl", "input_history_cleared_at.txt", "gui_settings.json",
                 "private_config.json", "llm_profiles.json"}
ENTRY_FILES = {"run_app.py", "start_client.py", "start_server.py", "config_client.py",
               "config_server.py", "config_pill.py", "LICENSE", "readme.md", "legacy-app.spec",
               "packaging/legacy_runtime_hook.py", "packaging/legacy_installer.iss"}

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative(name: str) -> PurePosixPath:
    rel = PurePosixPath(name)
    if not name or "\\" in name or ":" in name or rel.is_absolute() or any(p in ("", ".", "..") for p in name.split("/")):
        raise ValueError("Unsafe relative build path")
    return rel


def assert_no_literal_secrets(root: Path) -> None:
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=path.name)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [target.id.lower() for target in targets if isinstance(target, ast.Name)]
            if not any(name in {"api_key", "access_token", "secret_key", "authorization"} for name in names):
                continue
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value:
                raise ValueError(f"Literal credential found in staged source: {path.relative_to(root)}")


def stage_vendors(manifest_path: Path, destination: Path, *, full: bool = True) -> dict:
    manifest_path = manifest_path.resolve()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if data.get("schema") != "capswriter.reviewed-vendors.v1" or not isinstance(data.get("files"), list):
        raise ValueError("Invalid vendor manifest")
    staged = []
    seen = set()
    for entry in data["files"]:
        target = str(_safe_relative(entry["target"]))
        source = manifest_path.parent / entry["source_file"]
        if source.is_symlink():
            raise ValueError("Vendor source symlinks are not accepted")
        source = source.resolve()
        expected = str(entry.get("sha256", "")).lower()
        component = entry.get("component")
        is_media = component == "ffmpeg" and target.startswith("tools/ffmpeg/bin/") and Path(target).suffix.lower() in {".exe", ".dll"}
        is_gguf = component == "gguf" and target.startswith(GGUF_ROOTS) and Path(target).suffix.lower() == ".dll"
        if not (is_media or is_gguf) or target in seen or entry.get("reviewed") is not True:
            raise ValueError("Unreviewed, duplicate or outside vendor target")
        if not HEX64.fullmatch(expected) or not source.is_file() or source.is_symlink() or sha256(source) != expected:
            raise ValueError("Vendor bytes do not match reviewed SHA-256")
        if not str(entry.get("source_url", "")).startswith("https://") or not entry.get("license_id") or not entry.get("license_files") or not entry.get("version"):
            raise ValueError("Vendor source/version/license evidence missing")
        dest = destination / target
        if dest.exists():
            raise ValueError("Vendor cannot replace an existing staged file")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        for license_file in entry["license_files"]:
            name = str(_safe_relative(license_file["name"]))
            if "/" in name:
                raise ValueError("License name must be a simple filename")
            local = manifest_path.parent / license_file["path"]
            if local.is_symlink():
                raise ValueError("Vendor license symlinks are not accepted")
            local = local.resolve()
            if not local.is_file() or local.is_symlink() or sha256(local) != license_file["sha256"]:
                raise ValueError("Vendor license does not match reviewed bytes")
            folder = destination / "THIRD_PARTY" / component
            folder.mkdir(parents=True, exist_ok=True)
            license_dest = folder / name
            if license_dest.exists() and sha256(license_dest) != license_file["sha256"]:
                raise ValueError("Conflicting license filename")
            shutil.copyfile(local, license_dest)
        seen.add(target)
        staged.append({key: entry[key] for key in ("target", "component", "sha256", "source_url", "license_id", "version")})
    if full:
        required = {"tools/ffmpeg/bin/ffmpeg.exe", "tools/ffmpeg/bin/ffprobe.exe"}
        required.update(prefix + name for prefix in GGUF_ROOTS for name in ("llama.dll", "ggml.dll", "ggml-base.dll"))
        if required - seen:
            raise ValueError("Full build missing reviewed FFmpeg/GGUF runtime files: " + ", ".join(sorted(required - seen)))
    inventory = {"schema": "capswriter.vendor-inventory.v1", "files": staged}
    (destination / "packaging" / "vendor_inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    return inventory


def collect_licenses(destination: Path) -> list[dict]:
    """Inventory the dedicated build venv; include installed LICENSE/NOTICE files."""
    result = []
    (destination / "THIRD_PARTY").mkdir(parents=True, exist_ok=True)
    for distribution in sorted(importlib.metadata.distributions(), key=lambda d: d.metadata.get("Name", "")):
        name = distribution.metadata.get("Name", "unknown")
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        record = {"name": name, "version": distribution.version,
                  "license_expression": distribution.metadata.get("License-Expression", ""), "license_files": []}
        for file in distribution.files or []:
            if not re.match(r"(?i)^(license|copying|notice)(\.|$)", Path(str(file)).name):
                continue
            local = Path(distribution.locate_file(file))
            if not local.is_file() or local.stat().st_size > 2 * 1024 * 1024:
                continue
            # Hash disambiguates licenses with identical basenames from subpackages.
            basename = local.name + "-" + sha256(local)[:10] + ".txt"
            target = destination / "THIRD_PARTY" / "python" / safe / basename
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local, target)
            record["license_files"].append(target.relative_to(destination).as_posix())
        result.append(record)
    (destination / "THIRD_PARTY" / "python-inventory.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def audit_bundle(bundle: Path) -> dict:
    nagisa_runtime = {f"_internal/nagisa/data/nagisa_v001.{suffix}" for suffix in ("dict", "hp", "model")}
    bad = []
    inventory = []
    for path in sorted(bundle.rglob("*")):
        if path.is_symlink():
            bad.append(path.relative_to(bundle).as_posix())
            continue
        if not path.is_file():
            continue
        rel = path.relative_to(bundle)
        parts = set(rel.parts)
        if (rel.as_posix() not in nagisa_runtime and
                (parts & {".git", "logs", "uploads", "outputs", "config_backups", "config_exports", "models", "data"} or
                 path.suffix.lower() in {".onnx", ".gguf", ".model", ".mp3", ".wav", ".m4a", ".log"} or
                 (path.name in PRIVATE_NAMES and "release_defaults" not in parts))):
            bad.append(rel.as_posix())
        inventory.append({"path": rel.as_posix(), "size": path.stat().st_size, "sha256": sha256(path)})
    if bad:
        raise ValueError("Release contains private/runtime/model data: " + ", ".join(bad[:10]))
    assert_no_literal_secrets(bundle)
    return {"schema": "capswriter.bundle-inventory.v1", "files": inventory}



def include_source(name: str) -> bool:
    path = _safe_relative(name)
    if path.as_posix() in ENTRY_FILES:
        return True
    if path.parts[0] in {"core", "web_gui"} and path.suffix in {".py", ".json", ".dict"}:
        return not (set(path.parts) & {"export", "logs", "outputs"}) and path.name not in PRIVATE_NAMES
    return path.parts[0] in {"assets", "docs"} and (
        path.suffix in {".ico", ".png"} or (path.suffix == ".md" and len(path.parts) == 2
                                           and path.name not in {"CHANGELOG.md", "开发指南.md"}))


def rewrite_defaults(path: Path, replacements: dict) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=path.name)
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            if isinstance(target, ast.Name) and target.id in replacements:
                node.value = ast.Constant(replacements[target.id])
    path.write_text(ast.unparse(ast.fix_missing_locations(tree)) + "\n", encoding="utf-8")


def stage_commit(commit: str, destination: Path) -> None:
    source_bytes = subprocess.run(
        ["git", "archive", "--format=zip", commit], cwd=ROOT, check=True, capture_output=True).stdout
    destination.mkdir(parents=True)
    defaults = destination / "release_defaults"
    with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            name = entry.filename
            if include_source(name):
                target = destination / name
            elif name.startswith("LLM/") and len(PurePosixPath(name).parts) == 2 and name.endswith(".py"):
                target = defaults / name
            else:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(entry))
    for name in ("config_client.py", "config_server.py", "config_pill.py"):
        shutil.copyfile(destination / name, defaults / name)
    rewrite_defaults(defaults / "config_client.py", {"llm_enabled": False})
    rewrite_defaults(defaults / "config_server.py", {"addr": "127.0.0.1", "model_type": "sensevoice",
                                                        "onnx_provider": "CPU", "sensevoice_dir_override": ""})
    for path in (defaults / "LLM").glob("*.py"):
        rewrite_defaults(path, {"enabled": False, "api_key": "", "api_url": "", "profile_id": ""})
    for name in ("hot.txt", "hot-rule.txt", "hot-server.txt"):
        (defaults / name).write_text("# CapsWriter\n", encoding="utf-8")
    assert_no_literal_secrets(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--vendor-manifest", required=True, type=Path)
    parser.add_argument("--iscc", required=True, type=Path)
    args = parser.parse_args()
    sha = subprocess.check_output(["git", "rev-parse", "--verify", args.commit + "^{commit}"],
                                  cwd=ROOT, text=True).strip()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    stage = output / "stage"
    stage_commit(sha, stage)
    stage_vendors(args.vendor_manifest, stage)
    collect_licenses(stage)
    dist = output / "dist"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
                    "--distpath", str(dist), "--workpath", str(output / "work"), "legacy-app.spec"],
                   cwd=stage, check=True)
    bundle = dist / "CapsWriter"
    inventory = audit_bundle(bundle)
    (output / "bundle-inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    artifacts = output / "artifacts"
    artifacts.mkdir()
    subprocess.run([str(args.iscc.resolve()), f"/DAppVersion={VERSION}", f"/DNumericVersion={VERSION}.0",
                    f"/DBuildSource={bundle}", f"/DOutputDirectory={artifacts}", "legacy_installer.iss"],
                   cwd=stage / "packaging", check=True)
    installer = next(artifacts.glob("*-Setup.exe"))
    digest = sha256(installer)
    (artifacts / "SHA256SUMS.txt").write_text(f"{digest}  {installer.name}\n", encoding="ascii")
    (artifacts / "release-manifest.json").write_text(json.dumps({
        "version": VERSION, "code_sha": sha, "architecture": "x64", "status": "candidate",
        "filename": installer.name, "size_bytes": installer.stat().st_size, "sha256": digest,
        "contains_asr_models": False, "signature": "unsigned"
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Installer: {installer}", flush=True)


if __name__ == "__main__":
    main()
