"""Verify that the desktop starts without waiting for the ASR listener."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from web_gui import process_manager


class LegacyStartupTests(unittest.TestCase):
    def test_desktop_opens_before_waiting_for_a_cold_asr_service(self):
        self.assertEqual(self.run_launcher(model_available=True), ['desktop', 'server', 'client'])

    def test_installed_app_without_model_only_starts_desktop(self):
        self.assertEqual(self.run_launcher(model_available=False), ['desktop'])

    def run_launcher(self, *, model_available):
        source = Path(__file__).resolve().parents[1] / 'run_app.py'
        spec = importlib.util.spec_from_file_location('capswriter_legacy_launcher_test', source)
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        order = []
        tray = Mock()
        tray.start_tray_in_background.side_effect = lambda **kwargs: launcher.SHOULD_EXIT.set()

        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(launcher, 'LOG_DIR', Path(temporary)), \
             patch.object(launcher, 'CONTROL_PID_FILE', Path(temporary) / 'launcher.pid'), \
             patch.object(sys, 'argv', [str(source)]), \
             patch.object(process_manager, 'read_alive_control_pid', return_value=None), \
             patch.object(process_manager, 'read_alive_pid', return_value=None), \
             patch.object(process_manager, 'is_port_open', return_value=False), \
             patch.object(process_manager, 'launch_server', side_effect=lambda: order.append('server') or (True, 'server')), \
             patch.object(process_manager, 'launch_client', side_effect=lambda: order.append('client') or (True, 'client')), \
             patch.object(launcher, '_installed_model_available', return_value=model_available), \
             patch.object(launcher, '_launch_gui', side_effect=lambda: order.append('desktop')), \
             patch.object(launcher.time, 'sleep', side_effect=lambda _: order.append('asr wait')), \
             patch.dict(sys.modules, {'web_gui.control_tray': tray}):
            launcher.main()

        return [step for step in order if step != 'asr wait']


if __name__ == '__main__':
    unittest.main()
