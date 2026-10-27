# coding: utf-8
"""Legacy startup gate backed by the shared read-only installation inspector."""
import sys

from config_server import ServerConfig as Config, ModelPaths, ModelDownloadLinks
from core.models.status import inspect_engine
from core.server.state import console
from . import logger


def _pause_before_exit(prompt: str = '按回车退出') -> None:
    try:
        input(prompt)
    except (RuntimeError, EOFError, OSError):
        logger.error('当前运行环境没有可用控制台输入，跳过退出等待。')


def check_model() -> None:
    """Allow complete legacy files with a warning, never claim verified integrity.

    Keeps the existing exit/pause policy. No service lifecycle changes in M1-A.
    """
    try:
        status = inspect_engine(Config.model_type, ModelPaths)
    except KeyError:
        logger.error(f'不支持的模型类型：{Config.model_type}')
        _pause_before_exit()
        sys.exit(1)
    if not status.legacy_usable:
        message = (f'模型不可用：{Config.model_type}，状态：{status.state.value}\n'
                   f'缺失文件：{", ".join(str(p) for p in status.missing)}\n'
                   f'检查问题：{", ".join(status.problems)}\n'
                   f'模型目录：{ModelPaths.model_dir}\n'
                   f'模型发布页面：{ModelDownloadLinks.models_page}')
        logger.error(message)
        console.print(message, style='bright_red')
        _pause_before_exit()
        sys.exit(1)
    if not status.integrity_verified:
        logger.warning('模型文件已部署；完整性待验证，按旧模型兼容策略继续加载。')
    console.print(f'模型部署检查通过 ({Config.model_type})，完整性状态：{status.state.value}')
