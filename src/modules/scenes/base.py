"""场景基类：定义 on_enter / handle_event / update / render 接口。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pygame

if TYPE_CHECKING:
    from ..app import App


class Scene:
    """所有游戏场景的基类；app 提供 settings / profile / tr / audio 等共享对象。"""

    # 场景正在接收文字输入时置 True：App 据此让出 B/L/M 等单键全局快捷键
    text_input_active = False

    def __init__(self, app: App) -> None:
        self.app = app

    def on_enter(self, **kwargs: Any) -> None:
        """切入该场景时调用；可接收来自 app.switch 的参数。"""

    def handle_event(self, event: pygame.event.Event) -> None:
        """处理单个 pygame 事件。"""

    def update(self, dt: float) -> None:
        """推进场景动画/逻辑，dt 为秒。"""

    def render(self, surface: pygame.Surface) -> None:
        """把场景绘制到 surface（背景已由 App 先行绘制）。"""
