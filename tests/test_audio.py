"""音效管理测试：资源加载、静音开关、音量与不可用时的静默降级。"""

from __future__ import annotations

from pathlib import Path

import pygame
import pytest
from src.modules.audio import MUSIC_FILES, SOUND_FILES, AudioManager


@pytest.fixture(scope="module", autouse=True)
def _pygame_session():
    pygame.init()
    yield
    pygame.quit()


def test_all_configured_sounds_exist_in_assets() -> None:
    sound_dir = Path(__file__).resolve().parents[1] / "assets" / "sounds"
    for filename in SOUND_FILES.values():
        assert (sound_dir / filename).is_file(), filename


def test_audio_manager_loads_bundled_sounds() -> None:
    manager = AudioManager(volume=0.5)
    assert manager.available is True
    assert len(manager.sounds) == len(SOUND_FILES)
    manager.play("click")
    manager.play("not-a-sound")
    manager.set_muted(True)
    assert manager.muted is True
    manager.play("click")
    assert manager.toggle_muted() is False
    manager.set_volume(3.0)
    assert manager.volume == 1.0
    manager.set_volume(-1.0)
    assert manager.volume == 0.0


def test_audio_manager_degrades_when_sound_dir_missing(tmp_path: Path) -> None:
    manager = AudioManager(volume=0.6, sound_dir=tmp_path / "missing")
    assert manager.sounds == {}
    manager.play("click")


def test_audio_manager_silent_when_mixer_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise pygame.error("no audio device")

    monkeypatch.setattr(pygame.mixer, "get_init", lambda: None)
    monkeypatch.setattr(pygame.mixer, "init", boom)
    manager = AudioManager(volume=0.6)
    assert manager.available is False
    manager.play("click")
    manager.set_muted(False)
    assert manager.toggle_muted() is True
    manager.set_volume(0.3)
    assert manager.volume == 0.3
    # 混音器不可用时音乐相关接口同样静默降级
    manager.play_music("menu")
    assert manager.music_track == "menu"
    assert manager._music_playing is False
    manager.set_music_duck(0.55)
    manager.set_music_volume(0.2)
    assert manager.toggle_music_on() is False
    assert manager.toggle_music_on() is True
    manager.stop_music()
    assert manager.music_track is None


# ------------------------------------------------------------------ 背景音乐


def test_all_configured_music_exists_in_assets() -> None:
    music_dir = Path(__file__).resolve().parents[1] / "assets" / "music"
    assert set(MUSIC_FILES) == {"menu", "calm", "intense"}
    for filename in MUSIC_FILES.values():
        path = music_dir / filename
        assert path.is_file(), filename
        assert path.stat().st_size > 1024, filename
    assert (music_dir / "CREDITS.md").is_file()


def test_music_defaults_and_track_switching() -> None:
    manager = AudioManager()
    try:
        assert manager.music_volume == pytest.approx(0.35)
        assert manager.music_on is True
        assert manager.music_track is None
        assert manager._music_playing is False
        # 未知曲目忽略
        manager.play_music("unknown")
        assert manager.music_track is None
        # 首次播放
        manager.play_music("menu")
        assert manager.music_track == "menu"
        assert manager._music_playing is True
        assert manager.music_duck == pytest.approx(1.0)
        # 同一曲目不重启
        manager._music_playing = False
        manager.play_music("menu")
        assert manager._music_playing is True
        manager._music_playing = False
        manager.music_on = False
        manager.play_music("menu")
        assert manager._music_playing is False
        manager.music_on = True
        # 换曲
        manager.play_music("calm")
        assert manager.music_track == "calm"
        assert manager._music_playing is True
        manager.play_music("intense")
        assert manager.music_track == "intense"
        assert manager._music_playing is True
    finally:
        manager.stop_music()
    assert manager.music_track is None
    assert manager._music_playing is False


def test_music_toggle_restores_and_ducking_does_not_affect_sfx() -> None:
    manager = AudioManager(volume=0.5, music_volume=0.4)
    try:
        manager.play_music("menu")
        assert manager.music_track == "menu" and manager._music_playing is True
        assert manager.toggle_music_on() is False
        assert manager.music_track == "menu"
        assert manager._music_playing is False
        # 关闭期间切换场景只记录目标曲目
        manager.play_music("calm")
        assert manager.music_track == "calm"
        assert manager._music_playing is False
        # 重新开启恢复当前曲目
        assert manager.toggle_music_on() is True
        assert manager._music_playing is True
        # 正常减小音量/压低系数不报错，且不影响音效音量
        manager.set_music_volume(0.8)
        assert manager.music_volume == pytest.approx(0.8)
        manager.set_music_volume(5.0)
        assert manager.music_volume == 1.0
        manager.set_music_volume(-1.0)
        assert manager.music_volume == 0.0
        manager.set_music_duck(0.55)
        assert manager.music_duck == pytest.approx(0.55)
        manager.set_music_duck(2.0)
        assert manager.music_duck == 1.0
        manager.set_music_volume(0.4)
        assert manager.volume == pytest.approx(0.5)
        # 静音会压低音乐，取消静音后恢复
        manager.set_muted(True)
        manager.set_muted(False)
        assert manager.music_on is True and manager._music_playing is True
        # 重复设置同一开关状态保持幂等
        manager.set_music_on(True)
        assert manager._music_playing is True
        manager.set_music_on(False)
        manager.set_music_on(False)
        assert manager.music_on is False
    finally:
        manager.stop_music()


def test_audio_manager_degrades_when_music_dir_missing(tmp_path: Path) -> None:
    manager = AudioManager(volume=0.6, music_dir=tmp_path / "missing")
    try:
        assert manager.available is True
        manager.play_music("menu")
        assert manager.music_track == "menu"
        assert manager._music_playing is False
        manager.play_music("calm")
        assert manager.music_track == "calm"
        assert manager._music_playing is False
        manager.set_music_on(False)
        manager.set_music_on(True)
        assert manager._music_playing is False
        manager.set_music_duck(0.55)
        manager.stop_music()
        assert manager.music_track is None
    finally:
        manager.stop_music()


def test_audio_manager_defer_load_pumps_preload_and_loads_on_demand() -> None:
    manager = AudioManager(volume=0.5, defer_load=True)
    assert manager.available is True
    # 构造阶段只记录路径，不做同步解码
    assert manager.sounds == {}
    assert manager.preload_done is False
    assert len(manager._pending) == len(SOUND_FILES)

    # 每次 pump 最多加载 max_count 个
    assert manager.pump_preload(2) is False
    assert len(manager.sounds) == 2
    assert len(manager._pending) == len(SOUND_FILES) - 2

    # 按需播放尚未预加载的音效：立即加载并移出待加载队列
    target = manager._pending[0]
    manager.play(target)
    assert target in manager.sounds
    assert target not in manager._pending
    assert len(manager.sounds) == 3

    # 已加载的音效直接播放，不重复解码
    manager.play("click")
    assert manager.pump_preload(100) is True
    assert manager.preload_done is True
    assert len(manager.sounds) == len(SOUND_FILES)
    assert manager._pending == []
    assert manager.pump_preload() is True


def test_audio_manager_defer_load_with_missing_dir_is_immediately_ready(
    tmp_path: Path,
) -> None:
    manager = AudioManager(volume=0.6, sound_dir=tmp_path / "missing", defer_load=True)
    assert manager.available is True
    assert manager.preload_done is True
    assert manager.pump_preload() is True
    manager.play("click")
