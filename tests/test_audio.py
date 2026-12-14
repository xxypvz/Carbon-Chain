"""音效管理测试：资源加载、静音开关、音量与不可用时的静默降级。"""

from __future__ import annotations

from pathlib import Path

import pygame
import pytest
from src.modules.audio import SOUND_FILES, AudioManager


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
