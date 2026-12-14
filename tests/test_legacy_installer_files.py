"""Exercise the actual Inno [Files] rules without installing anything."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
ISCC = os.environ.get('ISCC') or shutil.which('ISCC.exe')


@unittest.skipUnless(ISCC, 'Set ISCC to the Inno Setup compiler for this integration test')
class LegacyInstallerFiles(unittest.TestCase):
    def test_japanese_tokenizer_is_shipped_but_user_data_is_excluded(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            bundle, output = base / 'bundle', base / 'output'
            icon = bundle / '_internal/assets/source/capswriter.ico'
            icon.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / 'assets/source/capswriter.ico', icon)
            (bundle / '_internal/LICENSE').write_text('Fixture license', encoding='utf-8')
            output.mkdir()
            required = ['_internal/nagisa/data/nagisa_v001.' + ext
                        for ext in ('dict', 'hp', 'model')]
            excluded = ['data/history.jsonl', 'logs/debug.log', 'models/voice.onnx',
                        'web_gui/private_config.json', '_internal/nagisa/data/unrelated.txt']
            for relative in ['CapsWriter.exe', *required, *excluded]:
                item = bundle / relative
                item.parent.mkdir(parents=True, exist_ok=True)
                item.write_bytes(b'installer fixture')
            result = subprocess.run(
                [ISCC, '/DAppVersion=0.0.0', '/DNumericVersion=0.0.0.0',
                 f'/DBuildSource={bundle}', f'/DOutputDirectory={output}',
                 str(ROOT / 'packaging/legacy_installer.iss')],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
            # The compiler lists every file it compresses. Match ASCII names only
            # so the user's display language and local paths do not matter.
            for relative in required:
                self.assertIn(Path(relative).name.encode('ascii'), result.stdout)
            for relative in excluded:
                self.assertNotIn(Path(relative).name.encode('ascii'), result.stdout)
