"""网页版浏览器桥接（tools/build_web.py 注入的 JS 全局对象）的 Python 端封装。

- window.ccInput（web/cc_input_v2.js）：大厅服务器地址/房间码的 DOM 输入桥，在用户
  手势里同步聚焦隐藏输入框（手机才会弹出软键盘），中转输入法提交/退格/回车/粘贴；
- window.ccMarkReady（index.html 内联脚本）：主菜单首帧渲染完成后通知启动页淡出。

桌面或缺少桥接脚本时各函数安全返回空/False，调用方自动回退旧路径。
"""

from __future__ import annotations

import json
from typing import Any


def _attr(obj: Any, name: str) -> Any:
    try:
        return getattr(obj, name, None)
    except Exception:
        return None


def _js_scopes() -> list[Any]:
    """JS 全局作用域：优先 pygbag 的 js（globalThis），回退 platform.window。"""
    scopes: list[Any] = []
    try:
        import js as js_global  # pygbag: sys.modules["js"] = window.globalThis
    except Exception:
        js_global = None
    if js_global is not None:
        scopes.append(js_global)
    window = emscripten_window()
    if window is not None:
        scopes.append(window)
    return scopes


def _bridge(name: str) -> Any:
    for scope in _js_scopes():
        hook = _attr(scope, name)
        if hook is not None:
            return hook
    return None


def emscripten_window() -> Any:
    """返回 pygbag 注入的 platform.window；非网页环境返回 None。"""
    try:
        import platform as em_platform  # pygbag 提供的 emscripten platform
    except ImportError:
        return None
    return _attr(em_platform, "window")


def _input_shim() -> Any:
    return _bridge("ccInput")


def net_shim() -> Any:
    """返回 web/cc_net.js 暴露的 window.ccNet（网页版 WebSocket 桥）。"""
    return _bridge("ccNet")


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
    hook = _bridge("ccMarkReady")
    if hook is None:
        return False
    try:
        hook()
        return True
    except Exception:
        return False


def _js_int(scope: Any, name: str) -> int | None:
    """读一个 JS 数值（属性或零参函数），读不到返回 None。"""
    value = _attr(scope, name)
    if value is None:
        return None
    if callable(value):
        try:
            value = value()
        except Exception:
            return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def viewport_size() -> tuple[int, int] | None:
    """浏览器可视区尺寸（CSS 像素）；非网页/拿不到时返回 None。"""
    for scope in _js_scopes():
        for width_name, height_name in (
            ("ccViewportWidth", "ccViewportHeight"),
            ("innerWidth", "innerHeight"),
        ):
            width = _js_int(scope, width_name)
            height = _js_int(scope, height_name)
            if width and height and width > 0 and height > 0:
                return width, height
    return None


def set_logical_size(width: int, height: int) -> bool:
    """把逻辑画布尺寸告诉页面，页面据此给 canvas 做等比缩放铺满屏幕。"""
    for scope in _js_scopes():
        hook = _attr(scope, "ccSetLogical")
        if hook is None:
            continue
        try:
            hook(int(width), int(height))
            return True
        except Exception:
            return False
    return False


def canvas_size() -> tuple[int, int] | None:
    """画布实际像素尺寸（canvas.width/height）；未就绪或非网页返回 None。

    SDL 在网页上会把 canvas 设成窗口像素尺寸，它才是鼠标坐标真正对齐的基准；
    启动早期 canvas 还是 1×1 占位，此时返回 None 让调用方继续等。
    """
    for scope in _js_scopes():
        width = _js_int(scope, "ccCanvasWidth")
        height = _js_int(scope, "ccCanvasHeight")
        if width and height and width >= 64 and height >= 64:
            return width, height
    return None


def storage_get(name: str) -> str:
    """从浏览器 localStorage 取回存档文本；非网页/无桥接返回空串。"""
    hook = _storage_shim()
    if hook is None:
        return ""
    try:
        raw = hook.get(str(name or ""))
        return "" if raw is None else str(raw)
    except Exception:
        return ""


def storage_set(name: str, text: str) -> bool:
    """把存档文本写进浏览器 localStorage，刷新页面后仍在。"""
    hook = _storage_shim()
    if hook is None:
        return False
    try:
        hook.set(str(name or ""), str(text or ""))
        return True
    except Exception:
        return False


def _storage_shim() -> Any:
    return _bridge("ccStore")
