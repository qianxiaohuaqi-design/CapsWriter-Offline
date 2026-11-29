"""Initialize the per-user data directory before any frozen application imports."""
import importlib.util
import os
from pathlib import Path
import shutil
import sys
import tempfile

if sys.stdout is None:
    sys.stdout = open(os.devnull, 'w', encoding='utf-8')
if sys.stderr is None:
    sys.stderr = open(os.devnull, 'w', encoding='utf-8')

os.environ['CAPSWRITER_LAYOUT'] = 'installed'
os.environ.setdefault('CAPSWRITER_DATA_DIR', str(Path(os.environ['LOCALAPPDATA']) / 'CapsWriter Offline'))
from core.paths import get_paths

paths = get_paths()
defaults = paths.resource_dir / 'release_defaults'
data = paths.user_data_dir
for directory in ('logs', 'web_gui', 'LLM', 'models'):
    (data / directory).mkdir(parents=True, exist_ok=True)

def seed_default(source, target):
    if target.exists():
        return
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        staged = Path(stream.name)
        try:
            with source.open('rb') as original:
                shutil.copyfileobj(original, stream)
            stream.close()
            # Windows rename fails if another launch already created the target.
            staged.rename(target)
        except FileExistsError:
            pass
        finally:
            stream.close()
            staged.unlink(missing_ok=True)


for name in ('config_client.py', 'config_server.py', 'config_pill.py',
             'hot.txt', 'hot-rule.txt', 'hot-server.txt'):
    seed_default(defaults / name, data / name)

# Default role files are seeded once. A deleted or edited role is a user choice.
if not (data / 'LLM' / '__init__.py').exists():
    for source in sorted((defaults / 'LLM').glob('*.py'), key=lambda path: path.name == '__init__.py'):
        seed_default(source, data / 'LLM' / source.name)

# Blob modules and all child processes must read the same installed settings.
sys.path.insert(0, str(data))
for name in ('config_client', 'config_server', 'config_pill'):
    spec = importlib.util.spec_from_file_location(name, data / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)

os.chdir(data)
