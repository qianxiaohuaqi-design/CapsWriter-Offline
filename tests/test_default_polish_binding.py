"""Single-profile polish must work without a change event on the model dropdown."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from web_gui import config_manager as config, private_config
from web_gui.config_manager import ConfigManager


class DefaultPolishBinding(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.role = root / 'default.py'
        self.role.write_text(
            "enabled = False\nprovider = 'deepseek'\napi_url = ''\n"
            "api_key = ''\nmodel = 'deepseek-chat'\nprofile_id = ''\n", encoding='utf-8')
        self.private = root / 'private.json'
        self.enterContext(patch.multiple(
            config, BASE_DIR=root, LLM_DEFAULT_PATH=self.role,
            LLM_PROFILES_PATH=root / 'profiles.json',
            CONFIG_BACKUP_DIR=root / 'backups', GUI_SETTINGS_PATH=root / 'settings.json'))
        self.enterContext(patch.object(private_config, 'PRIVATE_CONFIG_PATH', self.private))
        self.profile_id = ConfigManager.upsert_llm_profile(
            {'name': 'personal', 'provider': 'custom', 'api_url': 'http://127.0.0.1:1234/v1',
             'models': ['3b-local'], 'default_model': '3b-local'},
            api_key='dummy-test-only', set_active=True)

    def test_enabling_binds_visible_model_without_duplicating_credentials(self):
        previous = self.private.read_bytes()
        self.assertTrue(ConfigManager.set_llm_enabled(
            True, profile_id=self.profile_id, model='3b-local'))
        result = ConfigManager.get_llm_default_config()
        self.assertTrue(ConfigManager.get_llm_enabled())
        self.assertEqual(result['profile_id'], self.profile_id)
        self.assertEqual(result['model'], '3b-local')
        self.assertEqual(result['provider'], 'custom')
        self.assertEqual(result['api_url'], 'http://127.0.0.1:1234/v1')
        self.assertEqual(self.private.read_bytes(), previous)
        self.assertNotIn('dummy-test-only', self.role.read_text(encoding='utf-8'))

    def test_enabling_without_valid_profile_or_model_leaves_role_unchanged(self):
        initial = self.role.read_bytes()
        empty = ConfigManager.upsert_llm_profile({'name': 'empty', 'provider': 'custom'})
        for p in ['missing', '', empty]:
            with self.subTest(profile=p):
                self.assertFalse(ConfigManager.set_llm_enabled(True, profile_id=p))
                self.assertEqual(self.role.read_bytes(), initial)

    def test_new_profile_does_not_replace_an_existing_binding_or_key(self):
        private_config.set_llm_api_key('custom', 'existing-test-only')
        self.assertTrue(ConfigManager.set_llm_enabled(True, profile_id=self.profile_id))
        before = self.role.read_bytes()
        ConfigManager.upsert_llm_profile({'name': 'second', 'provider': 'custom',
                                          'models': ['another-model']}, set_active=True)
        self.assertEqual(self.role.read_bytes(), before)
        self.assertEqual(private_config.get_llm_api_key('custom'), 'existing-test-only')
        self.assertTrue(ConfigManager.set_llm_enabled(False))
        self.assertFalse(ConfigManager.get_llm_enabled())
        self.assertEqual(ConfigManager.get_llm_default_config()['profile_id'], self.profile_id)

    def test_legacy_enabled_role_can_be_disabled_without_rebinding(self):
        self.role.write_text("enabled=True\nmodel='previous-model'\n", encoding='utf-8')
        self.assertTrue(ConfigManager.get_llm_enabled())
        self.assertTrue(ConfigManager.set_llm_enabled(False))
        self.assertFalse(ConfigManager.get_llm_enabled())
        self.assertNotIn('profile_id', self.role.read_text(encoding='utf-8'))

    def test_write_failure_does_not_report_a_saved_switch(self):
        initial = self.role.read_bytes()
        with patch.object(ConfigManager, 'write_text_with_backup', return_value=False):
            self.assertFalse(ConfigManager.set_llm_enabled(True, profile_id=self.profile_id))
            self.assertFalse(ConfigManager.set_llm_enabled(False))
        self.assertEqual(self.role.read_bytes(), initial)
