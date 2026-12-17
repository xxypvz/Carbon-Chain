"""网页版浏览器桥接（tools/build_web.py 注入的 JS 全局对象）的 Python 端封装。

- window.ccInput（web/cc_input.js）：大厅服务器地址/房间码的 DOM 输入桥，在用户
  手势里同步聚焦隐藏输入框（手机才会弹出软键盘），中转输入法提交/退格/回车/粘贴；
- window.ccMarkReady（index.html 内联脚本）：主菜单首帧渲染完成后通知启动页淡出。

桌面或缺少桥接脚本时各函数安全返回空/False，调用方自动回退旧路径。
"""

from __future__ import annotations

import json
from typing import Any


def emscripten_window() -> Any:
    """返回 pygbag 注入的 platform.window；非网页环境返回 None。"""
    try:
        import platform as em_platform  # pygbag 提供的 emscripten platform
    except ImportError:
        return None
    return getattr(em_platform, "window", None)


def _input_shim() -> Any:
    window = emscripten_window()
    return getattr(window, "ccInput", None) if window is not None else None


def input_available() -> bool:
    return _input_shim() is not None


def set_hotzones(zones: list[dict[str, Any]]) -> bool:
    """告知 JS 画布上可点按聚焦的输入框（逻辑坐标除以画布尺寸的 0..1 矩形）。"""
    shim = _input_shim()
    if shim is None:
        return False
    try:
        shim.setHotzones(json.dumps(zones, separators=(",", ":")))
        return True
    except Exception:
        return False


def focus(kind: str, text: str = "", limit: int = 0) -> None:
    """打开浏览器输入条：带入当前文本与长度上限，方便手机端续写/粘贴。"""
    shim = _input_shim()
    if shim is None:
        return
    try:
        shim.focus(str(kind or ""), str(text or ""), int(limit))
    except Exception:
        pass


def copy_text(text: str) -> bool:
    """把文本写进系统剪贴板（web 走 navigator.clipboard，含 execCommand 兜底）。"""
    shim = _input_shim()
    if shim is None:
        return False
    hook = getattr(shim, "copyText", None)
    if hook is None:
        return False
    try:
        return bool(hook(str(text or "")))
    except Exception:
        return False


def blur() -> None:
    shim = _input_shim()
    if shim is None:
        return
    try:
        shim.blur()
    except Exception:
        pass


def clear() -> None:
    """清空 JS 侧热区、队列并失焦（离开大厅/进入对局时调用）。"""
    shim = _input_shim()
    if shim is None:
        return
    try:
        shim.clear()
    except Exception:
        pass


def poll_input() -> list[dict[str, Any]]:
    """取回浏览器端累积的输入事件：focus / blur / text / key。"""
    shim = _input_shim()
    if shim is None:
        return []
    try:
        raw = str(shim.poll() or "")
    except Exception:
        return []
    events: list[dict[str, Any]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict):
            events.append(obj)
    return events


def mark_ready() -> bool:
    """通知启动页：主菜单首帧已渲染，可以淡出。"""
    window = emscripten_window()
    if window is None:
        return False
    hook = getattr(window, "ccMarkReady", None)
    if hook is None:
        return False
    try:
        hook()
        return True
    except Exception:
        return False
