"""离线合成《碳链》三首原创循环 BGM（纯标准库，22.05kHz 单声道 16-bit WAV）。

每首 24 秒无缝循环。

用法：
    .venv/Scripts/python.exe tools/synth_music.py [输出目录]

输出：
    menu_theme.wav    主菜单 / 调配 / 实验室手册 / 结算（舒缓大调）
    game_calm.wav     游戏常态（轻律动小调）
    game_intense.wav  游戏高能（无尽高阶 / 火 / 高活 / 高毒，强节奏）

无缝循环做法：整首曲子渲染到长度为 24 秒的浮点缓冲，所有音符与打击乐按模长回绕叠加，
且每个音符都带从 0 起、回 0 止的包络，因此首尾样本连续，循环播放无爆音。
"""

from __future__ import annotations

import math
import random
import sys
import wave
from array import array
from pathlib import Path

SAMPLE_RATE = 22050
LOOP_SECONDS = 24.0
N_SAMPLES = int(round(SAMPLE_RATE * LOOP_SECONDS))

# 音色谐波组合（相对幅度）
PAD_HARMONICS = ((1, 1.0), (2, 0.22), (3, 0.07))
BASS_SOFT_HARMONICS = ((1, 1.0), (2, 0.18))
BASS_DRIVE_HARMONICS = ((1, 1.0), (2, 0.45), (3, 0.28), (4, 0.12))
BELL_HARMONICS = ((1, 1.0), (2, 0.45), (3, 0.14), (4, 0.06))
PLUCK_HARMONICS = ((1, 1.0), (2, 0.28), (3, 0.1))
ARP_HARMONICS = ((1, 1.0), (2, 0.3), (3, 0.18))
LEAD_HARMONICS = ((1, 1.0), (2, 0.32), (3, 0.2))


def midi_to_freq(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


class LoopMixer:
    """24 秒循环缓冲混音器：所有写入按模长回绕。"""

    def __init__(self) -> None:
        self.buf = [0.0] * N_SAMPLES

    def add_note(
        self,
        start: float,
        dur: float,
        freq: float,
        amp: float,
        harmonics: tuple[tuple[float, float], ...] = ((1, 1.0),),
        attack: float = 0.01,
        release: float = 0.08,
        decay: float = 0.0,
    ) -> None:
        total = max(1, int(round(dur * SAMPLE_RATE)))
        a_n = max(1, min(total, int(round(attack * SAMPLE_RATE))))
        r_n = max(1, min(total, int(round(release * SAMPLE_RATE))))
        d_mul = math.exp(-decay / SAMPLE_RATE) if decay > 0.0 else 1.0
        d_gain = 1.0
        phase = 0.0
        d_phase = math.tau * freq / SAMPLE_RATE
        idx = int(round(start * SAMPLE_RATE)) % N_SAMPLES
        buf = self.buf
        sin = math.sin
        for i in range(total):
            if i < a_n:
                env = i / a_n
            elif i >= total - r_n:
                env = (total - i) / r_n
            else:
                env = 1.0
            if decay > 0.0:
                env *= d_gain
                d_gain *= d_mul
            sample = 0.0
            for mult, hamp in harmonics:
                sample += hamp * sin(phase * mult)
            buf[idx] += amp * env * sample
            phase += d_phase
            if phase > math.tau:
                phase -= math.tau
            idx += 1
            if idx >= N_SAMPLES:
                idx -= N_SAMPLES

    def add_kick(self, start: float, amp: float = 0.32, dur: float = 0.22) -> None:
        total = max(1, int(round(dur * SAMPLE_RATE)))
        idx = int(round(start * SAMPLE_RATE)) % N_SAMPLES
        phase = 0.0
        buf = self.buf
        for i in range(total):
            t = i / SAMPLE_RATE
            freq = 46.0 + 70.0 * math.exp(-t * 28.0)
            phase += math.tau * freq / SAMPLE_RATE
            env = math.exp(-t * 11.0) * min(1.0, i / 60.0)
            buf[idx] += amp * env * math.sin(phase)
            idx += 1
            if idx >= N_SAMPLES:
                idx -= N_SAMPLES

    def add_noise(
        self,
        start: float,
        dur: float,
        amp: float,
        decay: float,
        seed: int,
        tone_freq: float = 0.0,
        tone_amp: float = 0.0,
    ) -> None:
        rng = random.Random(seed)
        total = max(1, int(round(dur * SAMPLE_RATE)))
        a_n = max(1, int(round(0.002 * SAMPLE_RATE)))
        idx = int(round(start * SAMPLE_RATE)) % N_SAMPLES
        buf = self.buf
        phase = 0.0
        for i in range(total):
            t = i / SAMPLE_RATE
            env = math.exp(-t * decay)
            if i < a_n:
                env *= i / a_n
            value = rng.uniform(-1.0, 1.0)
            if tone_freq > 0.0:
                phase += math.tau * tone_freq / SAMPLE_RATE
                value = value * (1.0 - tone_amp) + tone_amp * math.sin(phase)
            buf[idx] += amp * env * value
            idx += 1
            if idx >= N_SAMPLES:
                idx -= N_SAMPLES

    def normalize(self, peak: float = 0.86) -> None:
        top = max(abs(v) for v in self.buf) or 1.0
        scale = peak / top
        self.buf = [v * scale for v in self.buf]

    def write_wav(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        pcm = array("h")
        for value in self.buf:
            if value > 1.0:
                value = 1.0
            elif value < -1.0:
                value = -1.0
            pcm.append(int(value * 32767.0))
        if sys.byteorder != "little":
            pcm.byteswap()
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(SAMPLE_RATE)
            handle.writeframes(pcm.tobytes())


# ---------------------------------------------------------------------- 编曲


def build_menu_theme() -> LoopMixer:
    """80 BPM，8 小节 D 大调：柔和长音垫底 + 低音 + 钟琴五声音阶旋律。"""
    mix = LoopMixer()
    beat = 0.75
    bar = beat * 4
    # 每小节：(垫底和弦 midi 列表, 低音根音 midi)
    chords = [
        ((50, 57, 66), 38),  # D
        ((47, 54, 62), 35),  # Bm
        ((43, 50, 59), 31),  # G
        ((45, 52, 61), 33),  # A
        ((50, 57, 66), 38),  # D
        ((47, 54, 62), 35),  # Bm
        ((43, 50, 59), 31),  # G
        ((45, 52, 61), 33),  # A
    ]
    for index, (tones, bass_midi) in enumerate(chords):
        t0 = index * bar
        for tone in tones:
            mix.add_note(
                t0,
                bar + 0.5,
                midi_to_freq(tone),
                0.085,
                PAD_HARMONICS,
                attack=0.55,
                release=0.9,
            )
        mix.add_note(
            t0,
            beat * 1.9,
            midi_to_freq(bass_midi),
            0.17,
            BASS_SOFT_HARMONICS,
            attack=0.03,
            release=0.25,
            decay=0.7,
        )
        mix.add_note(
            t0 + beat * 2,
            beat * 1.8,
            midi_to_freq(bass_midi),
            0.13,
            BASS_SOFT_HARMONICS,
            attack=0.04,
            release=0.3,
            decay=0.8,
        )
    # 五声音阶（D E F# A B）钟琴旋律，按 (小节, 拍, midi, 时值秒)
    melody = [
        (0, 0.0, 74, 1.6),
        (0, 1.5, 78, 1.2),
        (0, 2.5, 81, 1.4),
        (1, 0.5, 78, 1.4),
        (1, 2.0, 74, 1.8),
        (2, 0.0, 76, 1.3),
        (2, 1.5, 74, 1.1),
        (2, 2.5, 71, 1.4),
        (3, 0.5, 73, 1.5),
        (3, 2.0, 69, 1.9),
        (4, 0.0, 74, 1.4),
        (4, 1.0, 78, 1.2),
        (4, 2.0, 83, 1.2),
        (4, 3.0, 81, 1.3),
        (5, 0.5, 78, 1.5),
        (5, 2.0, 76, 1.6),
        (6, 0.0, 74, 1.3),
        (6, 1.5, 71, 1.2),
        (6, 2.5, 69, 1.2),
        (7, 0.0, 73, 1.8),
        (7, 2.0, 69, 2.0),
    ]
    for bar_idx, beat_pos, midi, dur in melody:
        mix.add_note(
            bar_idx * bar + beat_pos * beat,
            dur,
            midi_to_freq(midi),
            0.115,
            BELL_HARMONICS,
            attack=0.004,
            release=0.35,
            decay=2.4,
        )
    # 末尾轻柔高八度回声点缀
    for bar_idx, beat_pos, midi, dur in melody[:10]:
        if dur >= 1.4:
            mix.add_note(
                bar_idx * bar + beat_pos * beat + 0.06,
                dur * 0.8,
                midi_to_freq(midi + 12),
                0.035,
                PLUCK_HARMONICS,
                attack=0.01,
                release=0.3,
                decay=3.0,
            )
    return mix


def build_game_calm() -> LoopMixer:
    """100 BPM，10 小节 a 小调：脉冲低音 + 八分琶音 + 柔垫底 + 轻打点。"""
    mix = LoopMixer()
    beat = 0.6
    bar = beat * 4
    progression = [
        ((57, 60, 64), 45),  # Am
        ((53, 57, 60), 41),  # F
        ((48, 52, 55), 36),  # C
        ((55, 59, 62), 43),  # G
        ((57, 60, 64), 45),  # Am
        ((53, 57, 60), 41),  # F
        ((48, 52, 55), 36),  # C
        ((55, 59, 62), 43),  # G
        ((57, 60, 64), 45),  # Am
        ((53, 57, 60), 41),  # F
    ]
    for index, (tones, bass_midi) in enumerate(progression):
        t0 = index * bar
        for tone in tones:
            mix.add_note(
                t0,
                bar + 0.3,
                midi_to_freq(tone - 12),
                0.055,
                PAD_HARMONICS,
                attack=0.4,
                release=0.6,
            )
        # 低音脉冲：每拍一次，第三拍弱化
        for b in range(4):
            amp = 0.16 if b in (0, 2) else 0.11
            mix.add_note(
                t0 + b * beat,
                beat * 0.85,
                midi_to_freq(bass_midi + (12 if b == 2 else 0)),
                amp,
                BASS_SOFT_HARMONICS,
                attack=0.012,
                release=0.12,
                decay=3.2,
            )
        # 八分琶音：上-中-上-高 循环
        arp = [tones[0] + 12, tones[1] + 12, tones[2] + 12, tones[1] + 12]
        for step in range(8):
            pos = step * beat * 0.5
            midi = arp[step % 4] + (12 if step in (3, 7) else 0)
            amp = 0.075 if step % 2 == 0 else 0.05
            mix.add_note(
                t0 + pos,
                beat * 0.48,
                midi_to_freq(midi),
                amp,
                PLUCK_HARMONICS,
                attack=0.006,
                release=0.1,
                decay=4.5,
            )
        # 轻打点：2/4 拍小军鼓刷点 + 反拍沙锤
        mix.add_noise(t0 + beat, 0.09, 0.035, 42.0, 1000 + index, 190.0, 0.25)
        mix.add_noise(t0 + beat * 3, 0.09, 0.035, 42.0, 2000 + index, 190.0, 0.25)
        for half in (0.5, 1.5, 2.5, 3.5):
            mix.add_noise(t0 + half * beat, 0.045, 0.018, 85.0, 3000 + index)
    return mix


def build_game_intense() -> LoopMixer:
    """140 BPM，14 小节 d 小调：驱动八分低音 + 十六分琶音 + 底鼓/军鼓/沙锤。"""
    mix = LoopMixer()
    beat = 60.0 / 140.0
    bar = beat * 4
    progression = [
        ((50, 53, 57), 38),  # Dm
        ((50, 53, 57), 38),  # Dm
        ((46, 50, 53), 34),  # Bb
        ((48, 52, 55), 36),  # C
        ((50, 53, 57), 38),  # Dm
        ((50, 53, 57), 38),  # Dm
        ((46, 50, 53), 34),  # Bb
        ((48, 52, 55), 36),  # C
        ((50, 53, 57), 38),  # Dm
        ((41, 45, 48), 29),  # F
        ((46, 50, 53), 34),  # Bb
        ((48, 52, 55), 36),  # C
        ((50, 53, 57), 38),  # Dm
        ((45, 49, 52), 33),  # A
    ]
    for index, (tones, bass_midi) in enumerate(progression):
        t0 = index * bar
        # 垫底短和弦，增加厚度
        for tone in tones:
            mix.add_note(
                t0,
                bar,
                midi_to_freq(tone),
                0.05,
                PAD_HARMONICS,
                attack=0.06,
                release=0.25,
            )
        # 驱动八分低音：根音-八度交替
        for step in range(8):
            pos = step * beat * 0.5
            midi = bass_midi + (12 if step % 2 == 1 else 0)
            amp = 0.15 if step % 4 == 0 else 0.115
            mix.add_note(
                t0 + pos,
                beat * 0.46,
                midi_to_freq(midi),
                amp,
                BASS_DRIVE_HARMONICS,
                attack=0.004,
                release=0.05,
                decay=5.0,
            )
        # 十六分琶音：高八度三和弦上下行
        arp = [
            tones[0] + 24,
            tones[1] + 24,
            tones[2] + 24,
            tones[1] + 24,
            tones[0] + 24,
            tones[1] + 24,
            tones[2] + 24,
            tones[1] + 24,
            tones[2] + 24,
            tones[1] + 24,
            tones[0] + 24,
            tones[1] + 24,
            tones[2] + 24,
            tones[1] + 24,
            tones[2] + 12,
            tones[0] + 24,
        ]
        for step in range(16):
            pos = step * beat * 0.25
            amp = 0.062 if step % 4 == 0 else 0.042
            mix.add_note(
                t0 + pos,
                beat * 0.24,
                midi_to_freq(arp[step]),
                amp,
                ARP_HARMONICS,
                attack=0.003,
                release=0.04,
                decay=7.0,
            )
        # 打击乐：底鼓 1/3 拍 + 切分，军鼓 2/4 拍，十六分沙锤
        mix.add_kick(t0, 0.34)
        mix.add_kick(t0 + beat * 2, 0.30)
        if index % 2 == 1:
            mix.add_kick(t0 + beat * 2.5, 0.20)
            mix.add_kick(t0 + beat * 3.5, 0.18)
        mix.add_noise(t0 + beat, 0.12, 0.075, 26.0, 5000 + index, 185.0, 0.35)
        mix.add_noise(t0 + beat * 3, 0.12, 0.075, 26.0, 6000 + index, 185.0, 0.35)
        for step in range(16):
            if step % 2 == 0:
                continue
            mix.add_noise(
                t0 + step * beat * 0.25, 0.035, 0.025, 90.0, 7000 + index * 16 + step
            )
    return mix


TRACKS = {
    "menu_theme.wav": (build_menu_theme, 0.86),
    "game_calm.wav": (build_game_calm, 0.84),
    "game_intense.wav": (build_game_intense, 0.88),
}


def main(argv: list[str]) -> int:
    out_dir = (
        Path(argv[1])
        if len(argv) > 1
        else Path(__file__).resolve().parent.parent / "assets" / "music"
    )
    for filename, (builder, peak) in TRACKS.items():
        mix = builder()
        mix.normalize(peak)
        path = out_dir / filename
        mix.write_wav(path)
        size_kb = path.stat().st_size / 1024.0
        print(f"wrote {path} ({size_kb:.1f} KiB, {LOOP_SECONDS:.1f}s loop)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
