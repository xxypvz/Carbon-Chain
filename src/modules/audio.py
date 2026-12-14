"""音效管理：加载 assets/sounds 下的 CC0 音效，支持静音与音量控制。"""

from __future__ import annotations

from pathlib import Path

import pygame

from .config_store import PROJECT_ROOT

SOUND_FILES: dict[str, str] = {
    "click": "switch_01.ogg",
    "pause": "switch_02.ogg",
    "eat": "plop_01.ogg",
    "eat_special": "plop_02.ogg",
    "truncate": "glass_03.ogg",
    "explode": "explosion.ogg",
    "shield": "bell_02.ogg",
    "win": "bell_03.ogg",
    "catalyst": "spring_03.ogg",
    "lose": "gong_02.ogg",
    "node": "splash_01.ogg",
    "stir": "splash_02.ogg",
}


class AudioManager:
    """封装 pygame.mixer；混音器不可用或文件缺失时静默降级，不影响游戏逻辑。"""

    def __init__(
        self,
        volume: float = 0.6,
        muted: bool = False,
        sound_dir: Path | None = None,
    ) -> None:
        self.volume = max(0.0, min(1.0, float(volume)))
        self.muted = bool(muted)
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.available = False
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self.available = bool(pygame.mixer.get_init())
        except pygame.error:
            self.available = False
        if not self.available:
            return
        base = (
            Path(sound_dir)
            if sound_dir is not None
            else PROJECT_ROOT / "assets" / "sounds"
        )
        for name, filename in SOUND_FILES.items():
            path = base / filename
            if not path.exists():
                continue
            try:
                sound = pygame.mixer.Sound(str(path))
            except pygame.error:
                continue
            sound.set_volume(self.volume)
            self.sounds[name] = sound

    def play(self, name: str) -> None:
        if self.muted or not self.available:
            return
        sound = self.sounds.get(name)
        if sound is not None:
            try:
                sound.play()
            except pygame.error:
                pass

    def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)

    def toggle_muted(self) -> bool:
        self.muted = not self.muted
        return self.muted

    def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(1.0, float(volume)))
        for sound in self.sounds.values():
            sound.set_volume(self.volume)
