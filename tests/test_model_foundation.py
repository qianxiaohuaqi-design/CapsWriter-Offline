"""M1-A: isolated filesystem checks; no models loaded or services started."""
import ast
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.models.catalog import CATALOG, ENGINE_MODELS, ModelFile, ModelSpec, engine_spec
from core.models.status import (InstallState, RuntimeState, engine_install_statuses,
                                inspect_engine, inspect_model, required_engine_files)
from core.paths import Layout, resolve_paths


ROOT = Path(__file__).resolve().parents[1]


class PathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='capswriter-m1a-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / '中文 路径'

    def test_source_preserves_legacy_paths_without_creating(self):
        p = resolve_paths(mode='source', resource_root=self.root, environ={})
        self.assertEqual(p.user_data_dir, self.root)
        self.assertEqual(p.models_dir, self.root / 'models')
        self.assertEqual(p.private_config_file, self.root / 'web_gui/private_config.json')
        self.assertFalse(self.root.exists())

    def test_frozen_defaults_to_portable_and_preserves_internal_root(self):
        internal = self.root / 'internal'
        p = resolve_paths(resource_root=internal, frozen=True, environ={})
        self.assertEqual(p.layout, Layout.PORTABLE)
        self.assertEqual(p.models_dir, internal / 'models')
        self.assertEqual(p.resource_dir, internal)

    def test_portable_honors_original_external_config_root(self):
        p = resolve_paths(mode='portable', resource_root=self.root / 'internal',
                          legacy_root=self.root, environ={})
        self.assertEqual(p.models_dir, self.root / 'models')
        self.assertEqual(p.history_file, self.root / 'web_gui/input_history.jsonl')

    def test_installed_layout_separates_all_writable_paths(self):
        p = resolve_paths(mode='installed', resource_root=self.root / 'Program Files',
                          local_app_data=self.root / '用户数据', environ={})
        data = self.root / '用户数据/CapsWriter'
        self.assertEqual(p.user_data_dir, data)
        for writable in (p.models_dir, p.download_cache_dir, p.logs_dir,
                         p.history_file, p.private_config_file, p.config_backups_dir, p.transcription_dir):
            self.assertTrue(writable.is_relative_to(data))
            self.assertFalse(writable.is_relative_to(p.resource_dir))
        self.assertFalse(self.root.exists())

    def test_installed_environment_is_explicit_and_does_not_change_source(self):
        env = {'CAPSWRITER_LAYOUT': 'installed', 'CAPSWRITER_DATA_DIR': str(self.root / '数据')}
        self.assertEqual(resolve_paths(resource_root=self.root, environ=env).user_data_dir, self.root / '数据')
        self.assertEqual(resolve_paths(mode='source', resource_root=self.root, environ=env).user_data_dir, self.root)

    def test_model_override_does_not_move_data(self):
        p = resolve_paths(mode='source', resource_root=self.root, model_root=self.root / '共享模型', environ={})
        self.assertEqual(p.models_dir, self.root / '共享模型')
        self.assertEqual(p.user_data_dir, self.root)

    def test_rejects_missing_installed_profile_relative_roots_and_unknown_modes(self):
        for kwargs in ({'mode': 'installed'}, {'resource_root': Path('relative')},
                       {'mode': 'installed', 'local_app_data': Path('relative')}, {'mode': 'automatic'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                resolve_paths(environ={}, **kwargs)

    def test_unwritable_install_location_is_never_probed_or_created(self):
        with patch.object(Path, 'mkdir', side_effect=PermissionError('denied')) as mkdir:
            p = resolve_paths(mode='installed', resource_root=self.root / '只读程序',
                              local_app_data=self.root / '用户', environ={})
        mkdir.assert_not_called()
        self.assertEqual(p.logs_dir, self.root / '用户/CapsWriter/logs')

    def test_real_config_and_storage_consumers_resolve_installed_profile(self):
        data = self.root / '隔离配置'
        env = {**os.environ, 'CAPSWRITER_LAYOUT': 'installed', 'CAPSWRITER_DATA_DIR': str(data)}
        program = '''from pathlib import Path
import os
from config_server import ModelPaths
from web_gui import config_manager, private_config, process_manager, transcription_history
root = Path(os.environ['CAPSWRITER_DATA_DIR'])
assert ModelPaths.model_dir == root / 'models'
assert config_manager.CONFIG_SERVER_PATH == root / 'config_server.py'
assert private_config.PRIVATE_CONFIG_PATH == root / 'web_gui/private_config.json'
assert process_manager.LOG_DIR == root / 'logs'
assert transcription_history.OUTPUT_DIR == root / 'web_gui/outputs'
assert not root.exists()
'''
        result = subprocess.run([sys.executable, '-B', '-c', program], cwd=ROOT,
                                env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(data.exists())


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='capswriter-model-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / '中文模型'
        self.content = b'isolated-model-fixture'
        digest = hashlib.sha256(self.content).hexdigest()
        self.spec = ModelSpec('fixture', 'fixture', 'fixture', '模型/版本',
                              (ModelFile('模型/版本/a.onnx', 'a', digest),
                               ModelFile('模型/版本/b.model', 'b', digest)))

    def deploy(self, spec=None):
        spec = spec or self.spec
        for f in spec.files:
            p = self.root / f.relative_path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(self.content)

    def test_empty_root_is_not_installed_and_not_created(self):
        self.assertEqual(inspect_model(self.spec, self.root).state, InstallState.NOT_INSTALLED)
        self.assertFalse(self.root.exists())

    def test_partial_files(self):
        self.deploy()
        (self.root / self.spec.files[1].relative_path).unlink()
        s = inspect_model(self.spec, self.root)
        self.assertEqual(s.state, InstallState.PARTIAL)
        self.assertEqual(len(s.missing), 1)
        self.assertFalse(s.legacy_usable)

    def test_complete_known_fingerprints_still_require_actual_hashing(self):
        self.deploy()
        s = inspect_model(self.spec, self.root)
        self.assertEqual(s.state, InstallState.PENDING)
        self.assertTrue(s.legacy_usable)
        self.assertFalse(s.integrity_verified)

    def test_actual_hashes_verify_all_files(self):
        self.deploy()
        self.assertEqual(inspect_model(self.spec, self.root, verify_hashes=True).state, InstallState.VERIFIED)

    def test_unknown_file_hashes_remain_pending_even_with_archive_hash(self):
        spec = replace(self.spec, files=tuple(replace(f, sha256=None) for f in self.spec.files),
                       archive_sha256=hashlib.sha256(self.content).hexdigest())
        self.deploy(spec)
        self.assertEqual(inspect_model(spec, self.root, verify_hashes=True).state, InstallState.PENDING)

    def test_one_unknown_file_prevents_verified_status(self):
        self.deploy()
        spec = replace(self.spec, files=(self.spec.files[0], replace(self.spec.files[1], sha256=None)))
        self.assertEqual(inspect_model(spec, self.root, verify_hashes=True).state, InstallState.PENDING)

    def test_tampering_detected_by_hash(self):
        self.deploy()
        (self.root / self.spec.files[0].relative_path).write_bytes(b'tampered')
        self.assertEqual(inspect_model(self.spec, self.root, verify_hashes=True).state, InstallState.INVALID)

    def test_empty_file_is_invalid(self):
        self.deploy()
        (self.root / self.spec.files[0].relative_path).write_bytes(b'')
        self.assertEqual(inspect_model(self.spec, self.root).state, InstallState.INVALID)

    def test_directory_in_place_of_model_file_is_invalid(self):
        path = self.root / self.spec.files[0].relative_path
        path.mkdir(parents=True)
        self.assertEqual(inspect_model(self.spec, self.root).state, InstallState.INVALID)

    def test_expected_size_mismatch(self):
        self.deploy()
        spec = replace(self.spec, files=tuple(replace(f, size_bytes=1) for f in self.spec.files))
        self.assertEqual(inspect_model(spec, self.root).state, InstallState.INVALID)

    def test_permission_error_is_reported_not_treated_as_missing(self):
        self.deploy()
        with patch.object(Path, 'open', side_effect=PermissionError('denied')):
            s = inspect_model(self.spec, self.root, verify_hashes=True)
        self.assertEqual(s.state, InstallState.INVALID)
        self.assertTrue(all(p.startswith('unreadable:') for p in s.problems))

    def test_unreadable_root_is_a_status_not_an_uncaught_error(self):
        with patch.object(Path, 'resolve', side_effect=PermissionError('denied')):
            result = inspect_model(self.spec, self.root)
        self.assertEqual(result.state, InstallState.INVALID)
        self.assertEqual(result.problems, ('unreadable_model_root',))

    def test_inspection_never_writes_even_when_writes_are_denied(self):
        self.deploy()
        with patch.object(Path, 'mkdir', side_effect=PermissionError), patch.object(Path, 'write_bytes', side_effect=PermissionError):
            self.assertTrue(inspect_model(self.spec, self.root, verify_hashes=True).integrity_verified)

    def test_incompatible_layout_and_software(self):
        self.deploy()
        specs = (replace(self.spec, layout_version=2),
                 replace(self.spec, compatible_software_versions=('future-version',)))
        for spec in specs:
            with self.subTest(spec=spec):
                self.assertEqual(inspect_model(spec, self.root, software_version='2.6').state, InstallState.INVALID)

    def test_rejects_traversal_absolute_and_windows_escape_metadata(self):
        for name in ('../escape', '/absolute', 'C:/escape', '模型/../escape', '模型\\escape'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                ModelFile(name, 'a')

    def test_metadata_files_must_belong_to_declared_directory(self):
        with self.assertRaises(ValueError):
            replace(self.spec, directory='other')

    def test_path_resolution_cannot_escape_model_root(self):
        self.deploy()
        original = Path.resolve
        outside = self.root.parent / 'outside'
        target = self.root / self.spec.files[0].relative_path
        def resolve(path, *args, **kwargs):
            return outside if path == target else original(path, *args, **kwargs)
        with patch.object(Path, 'resolve', resolve):
            self.assertEqual(inspect_model(self.spec, self.root).state, InstallState.INVALID)

    def test_qwen_variant_identity_does_not_guess_legacy_weight(self):
        q4 = CATALOG['qwen3-asr-1.7b-q4_k']
        q5 = CATALOG['qwen3-asr-1.7b-q5_k']
        self.assertNotEqual(q4.model_id, q5.model_id)
        self.assertNotEqual(q4.variant, q5.variant)
        for spec in (q4, q5, engine_spec('qwen_asr')):
            self.deploy(spec)
            s = inspect_model(spec, self.root, verify_hashes=True)
            self.assertEqual(s.state, InstallState.PENDING)
            self.assertFalse(s.variant_identified)

    def test_catalog_does_not_invent_versions_licenses_or_extracted_hashes(self):
        for spec in CATALOG.values():
            self.assertIsNone(spec.version)
            self.assertIsNone(spec.license_id)
            self.assertTrue(all(f.sha256 is None for f in spec.files))
        self.assertEqual(len(ENGINE_MODELS), 4)
        self.assertNotEqual(RuntimeState.READY.value, InstallState.VERIFIED.value)


def extracted_functions(relative, names, namespace):
    """Test exact production adapters without importing GUI/worker startup hooks."""
    tree = ast.parse((ROOT / relative).read_text(encoding='utf-8-sig'))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(nodes) == len(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), relative, 'exec'), namespace)
    return namespace


class AdapterTests(unittest.TestCase):
    def test_existing_real_model_paths_readonly(self):
        from config_server import ModelPaths
        for engine in ('sensevoice', 'qwen_asr'):
            status = inspect_engine(engine, ModelPaths)
            if status.state == InstallState.NOT_INSTALLED:
                self.skipTest('Optional local legacy weights are not installed')
            self.assertEqual(status.state, InstallState.PENDING)
            self.assertFalse(status.integrity_verified)
            expected = [Path(getattr(ModelPaths, f.config_attribute)) for f in engine_spec(engine).files]
            self.assertEqual(required_engine_files(ModelPaths)[engine], expected)

    def test_gui_and_server_share_status_for_all_file_states(self):
        with tempfile.TemporaryDirectory(prefix='capswriter-adapter-') as tmp:
            root = Path(tmp)
            config = SimpleNamespace(model_dir=root)
            for engine in ENGINE_MODELS:
                for f in engine_spec(engine).files:
                    setattr(config, f.config_attribute, root / f.relative_path)
            gui = extracted_functions('web_gui/app.py', {'model_required_files', 'model_install_status'},
                                      {'ModelPaths': config, 'Path': Path, 'ConfigManager': Mock(get_sensevoice_model_directory=lambda: '')})
            console, logger, pause = Mock(), Mock(), Mock()
            server = extracted_functions('core/server/worker/check_model.py', {'check_model'},
                {'Config': SimpleNamespace(model_type='sensevoice'), 'ModelPaths': config,
                 'ModelDownloadLinks': SimpleNamespace(models_page='fixture'), 'inspect_engine': inspect_engine,
                 'console': console, 'logger': logger, '_pause_before_exit': pause, 'sys': __import__('sys')})
            files = gui['model_required_files']()['sensevoice']
            # Empty, partial, complete legacy, then corrupt: both callers agree.
            for state in ('empty', 'partial', 'complete', 'corrupt'):
                if state != 'empty':
                    files[0].parent.mkdir(parents=True, exist_ok=True)
                    files[0].write_bytes(b'a' if state != 'corrupt' else b'')
                if state in ('complete', 'corrupt'):
                    for p in files[1:]: p.write_bytes(b'a')
                result = gui['model_install_status']()['sensevoice']
                expected = inspect_engine('sensevoice', config)
                self.assertEqual(result['installed'], expected.legacy_usable)
                self.assertEqual(result['state'], expected.state.value)
                self.assertFalse(result['integrity_verified'])
                if expected.legacy_usable:
                    server['check_model']()
                    logger.warning.assert_called()
                else:
                    with self.assertRaises(SystemExit) as error: server['check_model']()
                    self.assertEqual(error.exception.code, 1)


class LocalSenseVoiceDirectoryTests(unittest.TestCase):
    def test_existing_folder_saves_and_selects_without_moving_files(self):
        from unittest.mock import patch
        from web_gui import config_manager as gui

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            models = root / '模型目录 with spaces'
            models.mkdir()
            config = root / 'config_server.py'
            source = Path(__file__).resolve().parents[1] / 'config_server.py'
            config.write_text(source.read_text(encoding='utf-8').replace(
                "model_type = 'sensevoice'", "model_type = 'qwen_asr'"), encoding='utf-8')
            files = ('SenseVoice-Encoder.fp16.onnx', 'SenseVoice-CTC.fp16.onnx', 'tokenizer.bpe.model')
            for name in files:
                (models / name).write_bytes(name.encode('ascii'))

            with patch.object(gui, 'CONFIG_SERVER_PATH', config), \
                 patch.object(gui.ConfigManager, 'get_auto_config_backup_enabled', return_value=False):
                before = config.read_bytes()
                with self.assertRaises(ValueError):
                    gui.ConfigManager.set_sensevoice_model_directory(str(root))
                self.assertEqual(config.read_bytes(), before)
                gui.ConfigManager.set_sensevoice_model_directory(str(models))
                self.assertEqual(gui.ConfigManager.get_sensevoice_model_directory(), str(models))
                self.assertEqual(gui.ConfigManager.get_server_var('model_type', ''), 'sensevoice')
                config_after_save = config.read_bytes()
                gui.ConfigManager.set_sensevoice_model_directory(f'"{models}"')
                self.assertEqual(config.read_bytes(), config_after_save)


            runtime = {'__file__': str(config)}
            exec(compile(config.read_text(encoding='utf-8'), str(config), 'exec'), runtime)
            self.assertEqual(Path(runtime['SenseVoiceArgs'].encoder_path), models / files[0])
            self.assertEqual(Path(runtime['SenseVoiceArgs'].decoder_path), models / files[1])
            self.assertEqual(Path(runtime['SenseVoiceArgs'].tokenizer_path), models / files[2])
            self.assertEqual({p.name: p.read_bytes() for p in models.iterdir()},
                             {name: name.encode('ascii') for name in files})


if __name__ == '__main__':
    unittest.main()
