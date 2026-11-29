"""Confirmation output keeps the result out of the active application on failure."""
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from core.client.llm import llm_handler, llm_output_overlay
from core.client.output import result_processor
from core.ui.modern_overlay import pill_overlay


class ConfirmationTests(unittest.IsolatedAsyncioTestCase):
    async def test_ai_without_matching_role_does_not_type_when_preview_is_unavailable(self):
        handler = SimpleNamespace(monitor=Mock(), detect_role=lambda text: (None, text),
                                  app=SimpleNamespace(state=Mock()))
        with patch.object(llm_handler, 'get_live_client_config', return_value='overlay_preview'), \
             patch.object(llm_output_overlay, 'show_overlay_preview', return_value=False), \
             patch('core.client.llm.llm_output_typing.output_text', new_callable=AsyncMock) as type_text, \
             patch('core.client.clipboard.safe_copy', return_value=True) as copy, \
             patch.object(llm_handler, 'broadcast_output_udp'):
            result = await llm_handler.LLMHandler.process_and_output(handler, '测试结果', paste=True)
        type_text.assert_not_awaited()
        copy.assert_called_once_with('测试结果')
        self.assertEqual(result.result, '测试结果')

    async def test_global_confirmation_overrides_a_roles_explicit_typing(self):
        role = SimpleNamespace(output_mode='typing', display_name='默认')
        handler = SimpleNamespace(monitor=Mock(), detect_role=lambda text: (role, text),
                                  app=SimpleNamespace(state=Mock()))
        with patch.object(llm_handler, 'get_live_client_config', return_value='overlay_preview'), \
             patch.object(llm_output_overlay, 'handle_overlay_preview_mode', new_callable=AsyncMock,
                          return_value=('处理后的文字', 3, 0.1)) as preview, \
             patch('core.client.llm.llm_output_typing.handle_typing_mode', new_callable=AsyncMock,
                   return_value=('直接写入', 3, 0.1)) as typing, \
             patch.object(llm_handler, 'broadcast_output_udp'):
            result = await llm_handler.LLMHandler.process_and_output(handler, '测试结果', paste=True)
        typing.assert_not_awaited()
        preview.assert_awaited_once_with(handler, '测试结果', role, None, '测试结果')
        self.assertEqual(result.result, '处理后的文字')

    async def test_direct_output_ignores_legacy_role_and_section_preview_modes(self):
        for previous_mode in ('overlay_preview', 'toast', 'inherit'):
            with self.subTest(previous_mode=previous_mode):
                role = SimpleNamespace(output_mode=previous_mode, display_name='测试角色')
                handler = SimpleNamespace(monitor=Mock(), detect_role=lambda text: (role, text),
                                          app=SimpleNamespace(state=Mock()))
                preferences = {'output_destination': 'typing', 'llm_role_output_destination': 'overlay_preview'}
                with patch.object(llm_handler, 'get_live_client_config',
                                  side_effect=lambda key, default: preferences.get(key, default)) as read, \
                     patch.object(llm_output_overlay, 'handle_overlay_preview_mode', new_callable=AsyncMock,
                                  return_value=('旧浮层结果', 3, 0.1)) as preview, \
                     patch('core.client.llm.llm_output_typing.handle_typing_mode', new_callable=AsyncMock,
                           return_value=('润色结果', 3, 0.1)) as typing, \
                     patch.object(llm_handler, 'broadcast_output_udp'):
                    result = await llm_handler.LLMHandler.process_and_output(handler, '测试结果', paste=True)
                preview.assert_not_awaited()
                typing.assert_awaited_once_with(handler, '测试结果', True, None, role, '测试结果')
                self.assertEqual(result.result, '润色结果')
                self.assertEqual(read.call_count, 1)

    async def test_dictation_with_failed_preview_neither_types_nor_sends_auto_enter(self):
        handler = SimpleNamespace(state=Mock(), hotword=Mock(), output=SimpleNamespace(output=AsyncMock()),
                                  _show_overlay_preview=Mock(return_value=False), _log_modifier_key_state=Mock())
        corrector = handler.hotword.get_phoneme_corrector.return_value
        corrector.correct.return_value = SimpleNamespace(text='测试结果', matches=[], similars=[])
        handler.hotword.get_rule_corrector.return_value.substitute.side_effect = lambda text: text
        message = SimpleNamespace(text='测试结果', time_complete=2, time_submit=1, time_start=1, is_final=True)
        c = result_processor.Config
        with patch.object(c, 'llm_enabled', False), patch.object(c, 'hot', False), \
             patch.object(c, 'enter_apps', [('test.exe', 0)]), \
             patch.object(result_processor, 'get_active_window_info', return_value={'process_name': 'test.exe'}), \
             patch.object(result_processor, 'get_live_client_config',
                          side_effect=lambda key, _: 'overlay_preview' if key == 'output_destination' else False), \
             patch.object(result_processor, 'broadcast_output_udp'), \
             patch.object(result_processor, 'append_input_history') as history, \
             patch.object(result_processor, '_auto_enter', new_callable=AsyncMock) as enter, \
             patch('core.client.clipboard.safe_copy', return_value=True) as copy:
            await result_processor.ResultProcessor._handle_message(handler, message)
        handler.output.output.assert_not_awaited()
        enter.assert_not_called()
        copy.assert_called_once_with('测试结果')
        self.assertEqual(history.call_args.args[0], '测试结果')

    def test_async_preview_error_preserves_result_for_manual_paste(self):
        window = SimpleNamespace(root=Mock(), thread=Mock(), _get_foreground_hwnd=lambda: 5,
                                 _do_show_preview=Mock(side_effect=RuntimeError('window unavailable')))
        with patch('core.client.clipboard.safe_copy', return_value=True) as copy:
            self.assertTrue(pill_overlay.FloatingPillWindow.show_preview(window, '测试结果'))
            window.root.after.call_args.args[1]()
        copy.assert_called_once_with('测试结果')

    def test_final_confirmation_independent_of_recording_indicator(self):
        ui = SimpleNamespace(root=Mock(), thread=Mock(), _get_foreground_hwnd=lambda: 5,
                             _do_show_preview=Mock(), update_text=Mock())
        with patch.object(pill_overlay, 'is_pill_enabled', return_value=False):
            scheduled = pill_overlay.FloatingPillWindow.show_preview(ui, '测试结果')
        self.assertTrue(scheduled)
        ui.root.after.call_args.args[1]()
        ui._do_show_preview.assert_called_once_with('测试结果', 5)


if __name__ == '__main__':
    unittest.main()
