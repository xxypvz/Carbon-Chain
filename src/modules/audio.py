"""音效与背景音乐管理：加载 assets/sounds 音效与 assets/music 循环曲目。

- 音效走 pygame.mixer.Sound；背景音乐走 pygame.mixer.music 单通道；
- 混音器不可用、曲目缺失或加载失败时静默降级，不影响游戏逻辑；
- 音乐音量独立于音效音量：music_volume（默认 0.35）× music_duck（场景压低系数）；
- 开关：music_on 为 False 时停止播放但记住当前曲目，重新开启时恢复。
"""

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

MUSIC_FILES: dict[str, str] = {
    "menu": "menu_theme.wav",
    "calm": "game_calm.wav",
    "intense": "game_intense.wav",
}


class AudioManager:
    """封装 pygame.mixer；混音器不可用或文件缺失时静默降级，不影响游戏逻辑。"""

    def __init__(
        self,
        volume: float = 0.6,
        muted: bool = False,
        sound_dir: Path | None = None,
        music_volume: float = 0.35,
        music_on: bool = True,
        music_dir: Path | None = None,
        defer_load: bool = False,
    ) -> None:
        self.volume = max(0.0, min(1.0, float(volume)))
        self.muted = bool(muted)
        self.music_volume = max(0.0, min(1.0, float(music_volume)))
        self.music_on = bool(music_on)
        self.music_track: str | None = None
        self.music_duck: float = 1.0
        self._music_playing = False
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.available = False
        self.preload_done = True
        self._sound_paths: dict[str, Path] = {}
        self._pending: list[str] = []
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
        self.music_dir = (
            Path(music_dir)
            if music_dir is not None
            else PROJECT_ROOT / "assets" / "music"
        )
        for name, filename in SOUND_FILES.items():
            path = base / filename
            if path.exists():
                self._sound_paths[name] = path
        if defer_load:
            # 网页版首帧前不做同步解码，交给 pump_preload 分帧加载
            self._pending = list(self._sound_paths)
            self.preload_done = not self._pending
            return
        for name in self._sound_paths:
            self._load_sound(name)

    def _load_sound(self, name: str) -> pygame.mixer.Sound | None:
        if name in self.sounds:
            return self.sounds[name]
        path = self._sound_paths.get(name)
        if path is None:
            return None
        try:
            sound = pygame.mixer.Sound(str(path))
        except pygame.error:
            return None
        sound.set_volume(self.volume)
        self.sounds[name] = sound
        return sound

    def pump_preload(self, max_count: int = 2) -> bool:
        """网页版分帧预加载剩余音效；返回是否全部加载完成。"""
        if not self.available or self.preload_done:
            self.preload_done = True
            return True
        loaded = 0
        while self._pending and loaded < max_count:
            name = self._pending.pop(0)
            self._load_sound(name)
            loaded += 1
        if not self._pending:
            self.preload_done = True
        return self.preload_done

    # ------------------------------------------------------------------ 音效

    def play(self, name: str) -> None:
        if self.muted or not self.available:
            return
        sound = self.sounds.get(name)
        if sound is None:
            if name in self._pending:
                try:
                    self._pending.remove(name)
                except ValueError:
                    pass
                sound = self._load_sound(name)
        if sound is not None:
            try:
                sound.play()
            except pygame.error:
                pass

    def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)
        if not self.muted and self.music_on and self.music_track is not None:
            if self.available and not self._music_playing:
                self._start_music(self.music_track, 200)
        self._apply_music_volume()

    def toggle_muted(self) -> bool:
        self.set_muted(not self.muted)
        return self.muted

    def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(1.0, float(volume)))
        for sound in self.sounds.values():
            sound.set_volume(self.volume)

    # ------------------------------------------------------------------ 音乐

    def play_music(self, track: str, fade_ms: int = 300) -> None:
        """切换到指定曲目（同一曲目不重启）；音乐关闭时只记录目标曲目。"""
        if track not in MUSIC_FILES:
            return
        if track == self.music_track:
            self._apply_music_volume()
            if self.music_on and self.available and not self._music_playing:
                self._start_music(track, fade_ms)
            return
        self.music_track = track
        if not self.music_on or not self.available:
            self._music_playing = False
            return
        self._start_music(track, fade_ms)

    def _start_music(self, track: str, fade_ms: int) -> None:
        if not self.available or track not in MUSIC_FILES:
            return
        path = self.music_dir / MUSIC_FILES[track]
        if not path.exists():
            # 网页包会把背景音乐转成体积更小的 ogg，桌面版仍用 wav
            for suffix in (".ogg", ".mp3", ".wav"):
                candidate = path.with_suffix(suffix)
                if candidate.exists():
                    path = candidate
                    break
        if not path.exists():
            self._music_playing = False
            return
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play(loops=-1, fade_ms=fade_ms)
        except pygame.error:
            self._music_playing = False
            return
        self._music_playing = True
        self._apply_music_volume()

    def stop_music(self) -> None:
        """停止播放并清空当前曲目（退出时调用）。"""
        self.music_track = None
        self._music_playing = False
        if not self.available:
            return
        try:
            pygame.mixer.music.stop()
        except pygame.error:
            pass

    def set_music_on(self, on: bool) -> None:
        on = bool(on)
        if on == self.music_on:
            self._apply_music_volume()
            return
        self.music_on = on
        if not on:
            self._music_playing = False
            if self.available:
                try:
                    pygame.mixer.music.stop()
                except pygame.error:
                    pass
        elif (
            self.music_track is not None and self.available and not self._music_playing
        ):
            self._start_music(self.music_track, 200)
        else:
            self._apply_music_volume()

    def toggle_music_on(self) -> bool:
        self.set_music_on(not self.music_on)
        return self.music_on

    def set_music_volume(self, volume: float) -> None:
        self.music_volume = max(0.0, min(1.0, float(volume)))
        self._apply_music_volume()

    def set_music_duck(self, duck: float) -> None:
        """设置场景压低系数（如结算场景 0.55），只影响音乐不影响音效。"""
        self.music_duck = max(0.0, min(1.0, float(duck)))
        self._apply_music_volume()

    def _apply_music_volume(self) -> None:
        if not self.available:
            return
        if not self.music_on or self.music_track is None or self.muted:
            level = 0.0
        else:
            level = self.music_volume * self.music_duck
        try:
            pygame.mixer.music.set_volume(max(0.0, min(1.0, level)))
        except pygame.error:
            pass
