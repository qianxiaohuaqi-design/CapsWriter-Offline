"""
LLM overlay preview output mode.

Streams polished text into the modern CapsWriter dictation overlay instead of
opening the legacy Toast window or writing into the active text field.
"""

from config_client import ClientConfig as Config
from core.client.output.text_output import TextOutput
from . import logger
from core.tools.asyncio_to_thread import to_thread


def show_overlay_preview(text: str, *, final: bool = True, preview_config: dict | None = None) -> bool:
    if not text:
        return False
    try:
        from core.ui.modern_overlay.pill_overlay import get_pill_overlay
        return get_pill_overlay().show_preview(text, final=final, preview_config=preview_config)
    except Exception:
        return False


def retain_preview_failure(text: str) -> None:
    if not text:
        return
    from core.client.clipboard import safe_copy

    if safe_copy(text):
        logger.warning('确认浮层不可用，结果已复制到剪贴板，可手动粘贴。')
    else:
        logger.warning('确认浮层和剪贴板不可用，请在输入历史中查看结果。')


async def handle_overlay_preview_mode(handler, text: str, role_config=None, matched_hotwords=None, content=None) -> tuple:
    """Show the LLM result in the modern overlay preview."""
    from .llm_error_handler import handle_llm_error

    if not role_config or content is None:
        role_config, content = handler.detect_role(text)

    if not role_config:
        result_text = TextOutput.strip_punc(text)
        if not show_overlay_preview(result_text):
            retain_preview_failure(result_text)
        return (result_text, 0, 0.0)

    handler.monitor.reset()
    chunks = []
    preview_config = _role_preview_config(role_config)

    def stream_overlay_chunk(chunk: str):
        if not chunk:
            return
        chunks.append(chunk)
        show_overlay_preview(''.join(chunks), final=False, preview_config=preview_config)

    try:
        polished_text, token_count, gen_time = await to_thread(
            handler.process, role_config, content, matched_hotwords, stream_overlay_chunk
        )
    except Exception as e:
        result_text, _, fallback_reason = handle_llm_error(e, content, role_config.name if role_config else "LLM")
        result_text = TextOutput.strip_punc(result_text)
        if not show_overlay_preview(result_text, preview_config=preview_config):
            retain_preview_failure(result_text)
        return (result_text, 0, 0.0, "fallback", fallback_reason)

    final_text = TextOutput.strip_punc(polished_text or ''.join(chunks) or content)
    if not show_overlay_preview(final_text, preview_config=preview_config):
        retain_preview_failure(final_text)
    return (final_text, token_count, gen_time, "success", None)


def _role_preview_config(role_config) -> dict:
    def role_value(name, default):
        value = getattr(role_config, name, None)
        return default if value in (None, '', 0) else value

    return {
        'close_mode': role_value(
            'preview_close_mode',
            getattr(Config, 'llm_role_preview_close_mode', 'auto'),
        ),
        'base_seconds': role_value(
            'preview_base_seconds',
            getattr(Config, 'llm_role_preview_base_seconds', 2),
        ),
        'max_seconds': role_value(
            'preview_max_seconds',
            getattr(Config, 'llm_role_preview_max_seconds', 10),
        ),
    }
