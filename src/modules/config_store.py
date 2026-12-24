"""JSON 配置、用户偏好与最高分存档的读写。

所有可调参数、用户偏好（语言、静音、皮肤、背景配方）与最高分都以 JSON
保存在当前玩家的用户数据目录：
- Windows：%APPDATA%\\CarbonChain\\
- macOS：~/Library/Application Support/CarbonChain/
- Linux：$XDG_DATA_HOME/carbon-chain/（默认 ~/.local/share/carbon-chain/）
- 环境变量 CARBON_CHAIN_DATA_DIR 可覆盖以上位置。

旧版本把存档放在项目根目录 data/ 下（已加入 .gitignore）；首次启动且未设置
环境变量时，会把旧档复制到用户目录并保留原文件。默认值内置于本模块，文件
缺失或损坏时自动回退默认值并重建。
"""

from __future__ import annotations

import copy
import json
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LEGACY_DATA_DIR = PROJECT_ROOT / "data"
DATA_ENV_VAR = "CARBON_CHAIN_DATA_DIR"
LEGACY_FILES: tuple[str, ...] = (
    "settings.json",
    "profile.json",
    "highscore.json",
    "achievements.json",
)


def is_web_runtime(platform: str | None = None) -> bool:
    """网页版（pygbag / Emscripten）里没有可持久化的用户目录。"""
    system = sys.platform if platform is None else platform
    return system == "emscripten" or system == "pyodide"


def user_data_dir(
    env: dict[str, str] | None = None,
    platform: str | None = None,
    home: Path | str | None = None,
) -> Path:
    """按平台规则解析当前玩家的数据目录；CARBON_CHAIN_DATA_DIR 优先。"""
    environ = os.environ if env is None else env
    override = str(environ.get(DATA_ENV_VAR, "") or "").strip()
    if override:
        return Path(override).expanduser()
    if is_web_runtime(platform):
        return Path(tempfile.gettempdir()) / "carbon-chain"
    home_dir = Path(home) if home is not None else Path.home()
    system = sys.platform if platform is None else platform
    if system.startswith("win"):
        appdata = str(environ.get("APPDATA", "") or "").strip()
        base = Path(appdata) if appdata else home_dir / "AppData" / "Roaming"
        return base / "CarbonChain"
    if system == "darwin":
        return home_dir / "Library" / "Application Support" / "CarbonChain"
    xdg = str(environ.get("XDG_DATA_HOME", "") or "").strip()
    base = Path(xdg) if xdg else home_dir / ".local" / "share"
    return base / "carbon-chain"


DEFAULT_DATA_DIR = user_data_dir()


def migrate_legacy_data(
    target_dir: Path | str,
    legacy_dir: Path | str = LEGACY_DATA_DIR,
    names: tuple[str, ...] = LEGACY_FILES,
) -> list[str]:
    """把仓库 data/ 旧档复制到用户目录（只复制目标缺失的文件），返回复制的文件名。"""
    target = Path(target_dir)
    legacy = Path(legacy_dir)
    copied: list[str] = []
    try:
        if target.resolve() == legacy.resolve():
            return copied
    except OSError:
        pass
    if not legacy.is_dir():
        return copied
    target.mkdir(parents=True, exist_ok=True)
    for name in names:
        source = legacy / name
        dest = target / name
        if source.is_file() and not dest.exists():
            shutil.copy2(source, dest)
            copied.append(name)
    return copied


def prepare_user_data_dir(
    env: dict[str, str] | None = None,
    platform: str | None = None,
    home: Path | str | None = None,
    legacy_dir: Path | str = LEGACY_DATA_DIR,
) -> Path:
    """首次启动准备用户数据目录：创建目录；未用环境变量覆盖时把仓库旧档复制过来。

    网页版（Emscripten）与只读文件系统下改用临时目录并跳过旧档迁移。
    """
    environ = os.environ if env is None else env
    system = sys.platform if platform is None else platform
    target = user_data_dir(environ, platform, home)
    web = is_web_runtime(system)
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        target = Path(tempfile.gettempdir()) / "carbon-chain"
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    override = str(environ.get(DATA_ENV_VAR, "") or "").strip()
    if not override and not web:
        try:
            migrate_legacy_data(target, legacy_dir)
        except OSError:
            pass
    return target


DEFAULT_SETTINGS: dict[str, Any] = {
    "display": {
        "width": 1280,
        "height": 800,
        "fps": 60,
        "cell": 32,
        # 第六轮：世界 72×46 格，可视窗口 36×22 格（跟随镜头只平移可视区）
        "cols": 72,
        "rows": 46,
        "view_cols": 36,
        "view_rows": 22,
        "hud_height": 64,
        "field_x": 64,
        "field_y": 80,
    },
    # 难度预设：按难度覆盖 gameplay / opponent / hazards / fh 的对应字段，
    # 未列出的字段沿用顶层数值；这里的 normal 与顶层默认值保持一致。
    "difficulties": {
        "easy": {
            "gameplay": {
                "base_speed": 5.2,
                "speed_step": 1.0,
                "speed_step_every": 6,
                "max_speed": 12.0,
            },
            "opponent": {
                "count": 5,
                "move_interval": 0.22,
                "ai_level": 1,
                "turn_inertia": 2,
            },
            "hazards": {
                "max_active": 3,
                "initial": 2,
                "spawn_delay": 3.0,
                "spawn_interval": 5.0,
                "weights": {
                    "alkali": 10,
                    "mg": 8,
                    "p4": 5,
                    "na2o2": 8,
                    "ng": 2,
                    "mn2o7": 2,
                    "cro3": 2,
                    "he": 3,
                    "dryice": 3,
                    "br2": 2,
                    "fuel": 3,
                    "toxic": 2,
                },
            },
            "fh": {
                "max_pairs": 2,
                "initial_pairs": 1,
                "respawn_delay": 4.0,
                "spawn_weights": {
                    "hf": 10,
                    "hcl": 12,
                    "hbr": 10,
                    "hi": 8,
                    "cl2": 14,
                },
            },
            "medium": {"obstacle_count": 8, "gate_count": 1},
        },
        "normal": {
            "gameplay": {
                "base_speed": 6.0,
                "speed_step": 1.0,
                "speed_step_every": 5,
                "max_speed": 14.0,
            },
            "opponent": {
                "count": 7,
                "move_interval": 0.15,
                "ai_level": 2,
                "turn_inertia": 2,
            },
            "hazards": {
                "max_active": 4,
                "initial": 3,
                "spawn_delay": 2.5,
                "spawn_interval": 4.0,
                "weights": {
                    "alkali": 10,
                    "mg": 8,
                    "p4": 6,
                    "na2o2": 6,
                    "ng": 5,
                    "mn2o7": 4,
                    "cro3": 4,
                    "he": 5,
                    "dryice": 4,
                    "br2": 3,
                    "fuel": 4,
                    "toxic": 3,
                },
            },
            "fh": {
                "max_pairs": 3,
                "initial_pairs": 2,
                "respawn_delay": 3.0,
                "spawn_weights": {
                    "hf": 10,
                    "hcl": 12,
                    "hbr": 10,
                    "hi": 8,
                    "cl2": 8,
                },
            },
            "medium": {"obstacle_count": 12, "gate_count": 1},
        },
        "hard": {
            "gameplay": {
                "base_speed": 7.0,
                "speed_step": 1.0,
                "speed_step_every": 4,
                "max_speed": 15.0,
            },
            "opponent": {
                "count": 10,
                "move_interval": 0.11,
                "ai_level": 3,
                "turn_inertia": 2,
            },
            "hazards": {
                "max_active": 5,
                "initial": 4,
                "spawn_delay": 2.0,
                "spawn_interval": 3.0,
                "weights": {
                    "alkali": 12,
                    "mg": 8,
                    "p4": 8,
                    "na2o2": 6,
                    "ng": 8,
                    "mn2o7": 6,
                    "cro3": 6,
                    "he": 8,
                    "dryice": 5,
                    "br2": 4,
                    "fuel": 5,
                    "toxic": 4,
                },
            },
            "fh": {
                "max_pairs": 4,
                "initial_pairs": 3,
                "respawn_delay": 2.0,
                "spawn_weights": {
                    "hf": 14,
                    "hcl": 16,
                    "hbr": 14,
                    "hi": 10,
                    "cl2": 8,
                },
            },
            "medium": {"obstacle_count": 16, "gate_count": 2},
        },
    },
    "gameplay": {
        "initial_length": 4,
        "min_initial_length": 3,
        "max_initial_length": 8,
        "lose_length": 2,
        "base_speed": 6.0,
        "speed_step": 1.0,
        "speed_step_every": 5,
        "max_speed": 14.0,
        "win_score": 30,
        "win_length": 25,
        "blast_scale": 1.0,
        "truncate_tier1_min_frac": 0.3,
        "truncate_tier1_max_frac": 0.5,
        "truncate_tier2_frac": 0.5,
        "consume_duration": 5.0,
        "consume_interval": 0.5,
        "consume_segments_per_tick": 1,
    },
    "fh": {
        "max_pairs": 2,
        "initial_pairs": 1,
        "approach_speed": 0.4,
        "min_distance": 6.0,
        "max_distance": 9.0,
        "respawn_delay": 4.0,
        "explosion_fx_time": 0.5,
        "spawn_weights": {
            "hf": 10,
            "hcl": 12,
            "hbr": 10,
            "hi": 8,
            "cl2": 8,
        },
        "kinds": {
            "hf": {
                "a": "F",
                "b": "H",
                "fuse_time": 0.60,
                "mode": "explosion",
                "blast_radius": 3.0,
                "tier": 2,
            },
            "hcl": {
                "a": "H",
                "b": "Cl",
                "fuse_time": 0.45,
                "mode": "explosion",
                "blast_radius": 2.2,
                "tier": 1,
            },
            "hbr": {
                "a": "H",
                "b": "Br",
                "fuse_time": 0.40,
                "mode": "explosion",
                "blast_radius": 2.0,
                "tier": 1,
                "tier1_min_frac": 0.35,
                "tier1_max_frac": 0.5,
            },
            "hi": {
                "a": "H",
                "b": "I",
                "fuse_time": 0.30,
                "mode": "explosion",
                "blast_radius": 1.6,
                "tier": 1,
                "tier1_min_frac": 0.4,
                "tier1_max_frac": 0.5,
            },
            "cl2": {
                "a": "MnO2",
                "b": "HCl",
                "fuse_time": 0.70,
                "mode": "gas",
                "gas": "cl2",
                "cloud_radius": 3.5,
                "cloud_ttl": 3.0,
            },
        },
    },
    "opponent": {
        "count": 4,
        "length": 7,
        "length_jitter": 1,
        "max_length": 14,
        "move_interval": 0.15,
        "ai_level": 2,
        "turn_inertia": 2,
        "grow_interval": 7.0,
        "respawn_delay": 4.0,
        "hit_cooldown": 1.5,
        "spawn_distance": 8,
        "cleave_score": 1,
        # 对手蛇解体后掉落的离子掉落物（安全离子与易爆强离子）
        "drop": {
            "safe_score": 1,
            "safe_grow": 1,
            "volatile_score": 2,
            "volatile_grow": 1,
            "volatile_fuse": 1.8,
            "volatile_radius": 1.3,
            "volatile_tier": 1,
            "volatile_temp": 4.0,
            "volatile_smoke_radius": 1.6,
            "volatile_smoke_ttl": 1.4,
            "volatile_fire_radius": 1.1,
            "volatile_fire_ttl": 1.4,
        },
    },
    "hazards": {
        "max_active": 4,
        "initial": 2,
        "spawn_delay": 2.5,
        "spawn_interval": 4.0,
        "weights": {
            "alkali": 10,
            "mg": 8,
            "p4": 6,
            "na2o2": 6,
            "ng": 5,
            "mn2o7": 4,
            "cro3": 4,
            "he": 5,
            "dryice": 4,
            "br2": 3,
            "fuel": 4,
            "toxic": 3,
        },
        "alkali": {
            "warning": 0.9,
            "radius": 2.0,
            "tier": 1,
            "temp": 12.0,
            "fire_radius": 1.8,
            "fire_ttl": 2.0,
        },
        "p4": {
            "fuse": 3.0,
            "ignite_temp": 40.0,
            "smoke_radius": 2.5,
            "smoke_ttl": 2.5,
            "fire_radius": 1.5,
            "fire_ttl": 1.5,
        },
        "mg": {
            "warning": 0.8,
            "flash_ttl": 0.9,
            "radius": 1.5,
            "temp": 8.0,
            "tail_loss": 1,
        },
        "na2o2": {"warning": 1.0, "cloud_radius": 2.5, "cloud_ttl": 2.0},
        "ng": {
            "trigger_dist": 4,
            "fuse": 0.35,
            "radius": 2.4,
            "tier": 1,
            "temp": 6.0,
        },
        "mn2o7": {"radius": 1.8, "tier": 1, "consume": 5.0},
        "cro3": {"tier": 2, "pressure": 15.0},
        # 高能结合：爆炸 + 升温；催化期间触发会生成阻碍前进的杂质
        "he": {
            "warning": 1.2,
            "radius": 2.0,
            "tier": 1,
            "temp": 10.0,
            "impurity_count": 3,
            "impurity_ttl": 6.0,
            "impurity_radius": 0.95,
            "impurity_spread": 2.4,
            "impurity_slow": 0.7,
            "smoke_radius": 1.8,
            "smoke_ttl": 1.5,
        },
        # 三态相变：干冰（固态 CO₂）、液溴池、燃气泄漏云、有毒气体云
        "dryice": {
            "life": 18.0,
            "cloud_radius": 2.0,
            "cloud_ttl": 2.5,
            "extinguish_radius": 2.5,
            "melt_temp": 60.0,
        },
        "br2": {
            "warning": 1.0,
            "pool_start_radius": 0.8,
            "pool_radius": 1.8,
            "pool_spread_time": 1.5,
            "pool_ttl": 8.0,
            "corrode_interval": 0.5,
            "tail_loss": 1,
            "toxicity_per_sec": 8.0,
            "vapor_radius": 2.2,
            "vapor_ttl": 2.8,
            "vapor_temp": 50.0,
            "drift": 0.25,
        },
        "fuel": {
            "warning": 1.0,
            "cloud_radius": 2.2,
            "cloud_ttl": 4.0,
            "drift": 0.25,
            "ignite_delay": 0.3,
            "blast_factor": 0.9,
            "tier": 1,
            "temp": 6.0,
            "fire_radius": 1.6,
            "fire_ttl": 1.8,
        },
        "toxic": {
            "warning": 1.0,
            "cloud_radius": 2.2,
            "cloud_ttl": 3.2,
            "drift": 0.25,
        },
        "fire": {"heat_per_sec": 6.0, "tick_interval": 0.5, "tail_loss": 1},
        "cloud": {"cl2_consume": 5.0, "o2_slow": 0.75},
    },
    # 组合反应：时间窗（window 秒内先后吃下）+ 链尾相邻（两个新尾节）双触发
    "reactions": {
        "window": 4.0,
        "max_recent": 24,
        "kinds": {
            "kcl": {
                "pairs": [["K", "Cl"]],
                "score": 5,
                "shield": True,
                "shield_bonus": 3,
                "conc": 20.0,
            },
            "nacl": {
                "pairs": [["Na", "Cl"]],
                "score": 3,
                "shield": True,
                "shield_bonus": 2,
                "conc": 12.0,
            },
            "neutralize": {
                "pairs": [["COOH", "NH2"], ["SO3H", "NH2"], ["PO3H2", "NH2"]],
                "score": 2,
                "temp": 4.0,
                "pressure": -10.0,
                "conc": 10.0,
                "boil_temp": 60.0,
                "boil_temp_extra": 6.0,
                "boil_tail_loss": 1,
            },
            "methanol": {
                "pairs": [["CH3", "OH"]],
                "score": 3,
                "toxicity": 20.0,
            },
            "ethanol": {
                "pairs": [["C2H5", "OH"]],
                "score": 3,
                "flammable": 6.0,
            },
            "nitrobenzene": {
                "pairs": [["C6H5", "NO2"]],
                "score": 4,
                "toxicity": 25.0,
            },
            "redox": {
                "pairs": [["CHO", "MnO4"], ["C2H3", "MnO4"], ["SH", "MnO4"]],
                "score": 4,
                "toxicity": -10.0,
            },
        },
    },
    "toxicity": {
        "max": 100.0,
        "start": 0.0,
        "decay_per_sec": 1.0,
        "mild_threshold": 40.0,
        "mild_slow": 0.85,
        "severe_threshold": 70.0,
        "severe_interval": 2.0,
        "severe_tail_loss": 1,
        "cloud_per_sec": 8.0,
        "cloud_slow": 0.85,
        "buf_relief": 30.0,
        "group_deltas": {"CN": 12.0, "SH": 10.0, "NO2": 8.0, "C6H5": 10.0},
        "toxic_gases": ["cl2", "so2", "h2s", "co", "br2"],
    },
    "delayed": {
        "peroxide": {
            "fuse": 3.0,
            "radius": 2.0,
            "temp": 4.0,
            "smoke_radius": 1.6,
            "smoke_ttl": 1.4,
        },
        "azide": {
            "fuse": 2.2,
            "radius": 2.4,
            "temp": 6.0,
            "smoke_radius": 2.0,
            "smoke_ttl": 1.6,
        },
        "chain_delay": 0.3,
        "chain_score": 2,
    },
    "flammable": {
        "speed_mult": 1.1,
        "burn_duration": 5.0,
        "burn_interval": 1.0,
        "burn_tail_loss": 1,
        "o2_burn_factor": 0.5,
    },
    "phase": {
        "conc_max": 100.0,
        "conc_start": 0.0,
        "decay_per_sec": 0.4,
        "limit_base": 30.0,
        "limit_per_temp": 0.7,
        "crystal_interval": 3.0,
        "crystal_max": 4,
        "crystal_score": 3,
        "crystal_grow": 1,
        "crystal_conc": 8.0,
        "dissolve_margin": 8.0,
        "drop_conc": 5.0,
        "co2_slow": 0.8,
    },
    "node": {
        "initial": 1,
        "cool_amount": 30.0,
        "protect_time": 3.0,
        "cooldown": 20.0,
    },
    "temperature": {
        "min": 0.0,
        "max": 100.0,
        "comfort_min": 20.0,
        "comfort_max": 60.0,
        "start": 25.0,
        "rise_per_sec": 0.5,
    },
    "pressure": {
        "min": 0.0,
        "max": 100.0,
        "gain_per_sec": 8.0,
        "decay_per_sec": 4.0,
        "slow_threshold": 50.0,
        "slow_factor": 0.8,
        "drain_per_sec": 1.0,
    },
    "steric": {
        "crowd_threshold": 2,
        "forced_straight": 2,
        "tension_max": 3,
        "tension_tail_loss": 1,
    },
    "catalyst": {
        "duration": 6.0,
        "score_multiplier": 2,
        "speed_multiplier": 1.25,
    },
    "shield": {"max_charges": 1},
    "spawn": {
        "food_target": 8,
        "strong_target": 4,
        "min_food_distance": 4,
        "food_weights": {
            "OH": 18,
            "CH3": 18,
            "C2H5": 14,
            "C6H5": 8,
            "COLD": 8,
            "HOT": 6,
            "CATALYST": 3,
            "BUFFER": 3,
            "C3H7": 8,
            "NH2": 8,
            "COOH": 7,
            "SO3H": 3,
            "NO2": 5,
            "CHO": 5,
            "CN": 5,
            "SH": 5,
            "C2H3": 5,
            "IPR": 3,
            "TBU": 3,
            "PO3H2": 3,
            "PEROX": 3,
            "AZIDO": 2,
            "N2": 5,
            "AR": 4,
        },
        "strong_weights": {
            "F": 22,
            "Cl": 18,
            "H": 16,
            "Br": 12,
            "I": 9,
            "OX": 6,
            "ClO": 8,
            "S2O8": 4,
            "Na": 6,
            "K": 5,
            "Mg": 4,
        },
    },
    "groups": {
        "OH": {
            "label": "OH",
            "attach": "side",
            "score": 1,
            "grow": 1,
            "steric": 1,
            "temp": 0.0,
            "effect": None,
            "color": [231, 76, 60],
        },
        "CH3": {
            "label": "CH3",
            "attach": "main",
            "score": 1,
            "grow": 1,
            "steric": 0,
            "temp": 0.0,
            "effect": None,
            "color": [46, 204, 113],
        },
        "C2H5": {
            "label": "C2H5",
            "attach": "main",
            "score": 1,
            "grow": 1,
            "steric": 0,
            "temp": 0.0,
            "effect": None,
            "color": [230, 126, 34],
        },
        "C6H5": {
            "label": "Ph",
            "attach": "side",
            "score": 3,
            "grow": 1,
            "steric": 4,
            "temp": 0.0,
            "effect": None,
            "color": [155, 89, 182],
        },
        "COLD": {
            "label": "T-",
            "attach": "effect",
            "score": 1,
            "grow": 1,
            "steric": 0,
            "temp": -8.0,
            "effect": None,
            "color": [90, 200, 250],
        },
        "HOT": {
            "label": "T+",
            "attach": "effect",
            "score": 2,
            "grow": 1,
            "steric": 0,
            "temp": 8.0,
            "effect": None,
            "color": [255, 110, 70],
        },
        "CATALYST": {
            "label": "Cat",
            "attach": "effect",
            "score": 1,
            "grow": 0,
            "steric": 0,
            "temp": 0.0,
            "effect": "catalyst",
            "color": [255, 214, 64],
        },
        "BUFFER": {
            "label": "Buf",
            "attach": "effect",
            "score": 1,
            "grow": 0,
            "steric": 0,
            "temp": 0.0,
            "effect": "shield",
            "color": [126, 217, 150],
        },
        "PEROX": {
            "label": "O-O",
            "attach": "effect",
            "score": 2,
            "grow": 0,
            "steric": 0,
            "temp": 0.0,
            "effect": "peroxide",
            "color": [255, 138, 72],
        },
        "AZIDO": {
            "label": "N3",
            "attach": "effect",
            "score": 4,
            "grow": 0,
            "steric": 0,
            "temp": 0.0,
            "effect": "azide",
            "color": [255, 84, 72],
        },
        "C3H7": {
            "label": "C3H7",
            "attach": "main",
            "score": 1,
            "grow": 1,
            "steric": 0,
            "temp": 0.0,
            "effect": None,
            "color": [72, 201, 176],
        },
        "NH2": {
            "label": "NH2",
            "attach": "side",
            "score": 1,
            "grow": 1,
            "steric": 1,
            "temp": 0.0,
            "pressure": -8.0,
            "effect": None,
            "color": [90, 160, 255],
        },
        "COOH": {
            "label": "COOH",
            "attach": "side",
            "score": 2,
            "grow": 1,
            "steric": 1,
            "temp": 0.0,
            "pressure": -8.0,
            "effect": None,
            "color": [235, 110, 160],
        },
        "SO3H": {
            "label": "SO3H",
            "attach": "side",
            "score": 3,
            "grow": 1,
            "steric": 3,
            "temp": 0.0,
            "pressure": -12.0,
            "effect": None,
            "color": [250, 170, 50],
        },
        "NO2": {
            "label": "NO2",
            "attach": "side",
            "score": 2,
            "grow": 1,
            "steric": 2,
            "temp": 4.0,
            "effect": None,
            "color": [255, 120, 60],
        },
        "CHO": {
            "label": "CHO",
            "attach": "side",
            "score": 1,
            "grow": 1,
            "steric": 1,
            "temp": 0.0,
            "effect": None,
            "color": [240, 160, 90],
        },
        "CN": {
            "label": "CN",
            "attach": "side",
            "score": 2,
            "grow": 1,
            "steric": 1,
            "temp": 0.0,
            "effect": None,
            "color": [150, 200, 235],
        },
        "SH": {
            "label": "SH",
            "attach": "side",
            "score": 1,
            "grow": 1,
            "steric": 1,
            "temp": 0.0,
            "effect": None,
            "color": [245, 215, 90],
        },
        "C2H3": {
            "label": "C2H3",
            "attach": "side",
            "score": 2,
            "grow": 1,
            "steric": 2,
            "temp": 0.0,
            "effect": None,
            "color": [130, 200, 140],
        },
        "IPR": {
            "label": "i-Pr",
            "attach": "side",
            "score": 2,
            "grow": 1,
            "steric": 3,
            "temp": 0.0,
            "effect": None,
            "color": [190, 150, 235],
        },
        "TBU": {
            "label": "t-Bu",
            "attach": "side",
            "score": 3,
            "grow": 1,
            "steric": 4,
            "temp": 0.0,
            "effect": None,
            "color": [165, 130, 210],
        },
        "PO3H2": {
            "label": "PO3H2",
            "attach": "side",
            "score": 2,
            "grow": 1,
            "steric": 3,
            "temp": 0.0,
            "pressure": -8.0,
            "effect": None,
            "color": [230, 140, 200],
        },
        # 第四批：惰性气体（低饱和灰蓝，通入后稀释气云）
        "N2": {
            "label": "N2",
            "attach": "inert",
            "score": 1,
            "grow": 1,
            "steric": 0,
            "temp": 0.0,
            "effect": "inert",
            "color": [150, 180, 205],
        },
        "AR": {
            "label": "Ar",
            "attach": "inert",
            "score": 1,
            "grow": 1,
            "steric": 0,
            "temp": 0.0,
            "effect": "inert",
            "color": [178, 196, 216],
        },
    },
    "strongs": {
        "F": {"label": "F", "tier": 1, "color": [0, 229, 255]},
        "Cl": {"label": "Cl", "tier": 1, "color": [155, 246, 122]},
        "H": {"label": "H", "tier": 1, "color": [240, 244, 248]},
        "Br": {"label": "Br", "tier": 1, "color": [196, 120, 74]},
        "I": {"label": "I", "tier": 1, "color": [176, 132, 255]},
        "OX": {"label": "Ox", "tier": 2, "color": [255, 92, 92]},
        # 第四批：活性氧化剂/还原剂强基团（吃下截断并授予对应氧化还原护盾）
        "ClO": {"label": "ClO", "tier": 1, "color": [130, 240, 220]},
        "S2O8": {"label": "S2O8", "tier": 2, "color": [255, 150, 80]},
        "Na": {"label": "Na", "tier": 1, "color": [255, 205, 90]},
        "K": {"label": "K", "tier": 1, "color": [201, 160, 255]},
        "Mg": {"label": "Mg", "tier": 1, "color": [215, 222, 232]},
    },
    # 第四批：无尽模式活性梯度
    "endless": {
        "stage_score": 25,
        "max_stage": 6,
        "speed_mult_per_stage": 0.06,
        "active_ratio_base": 0.15,
        "active_ratio_max": 0.85,
        "active_oxidizers": ["act_MnO4", "act_Cr2O7", "ClO", "S2O8"],
        "active_reducers": ["act_Na", "act_K", "Mg", "S2", "SO3"],
        "backlash_loss_base": 2,
        "backlash_toxicity": 10.0,
        "backlash_toxicity_per_stage": 1.0,
        "backlash_temp": 4.0,
        "weak_bond_base": 2,
        "weak_bond_decay_steps": 2,
    },
    # 第四批：化学方程式（基础 7 条由组合反应触发，复合 5 条由粒子自组装触发）
    "equations": [
        {
            "id": "kcl",
            "text": "K + Cl → KCl",
            "reactants": {"K": 1, "Cl": 1},
            "products": ["KCl"],
            "quality": "basic",
            "score": 5,
            "effects": {"shield": True, "shield_bonus": 3, "conc": 20.0},
            "assembly": False,
        },
        {
            "id": "nacl",
            "text": "Na + Cl → NaCl",
            "reactants": {"Na": 1, "Cl": 1},
            "products": ["NaCl"],
            "quality": "basic",
            "score": 3,
            "effects": {"shield": True, "shield_bonus": 2, "conc": 12.0},
            "assembly": False,
        },
        {
            "id": "neutralize",
            "text": "COOH + NH2 → CONH + H2O",
            "reactants": {"COOH": 1, "NH2": 1},
            "products": ["CONH", "H2O"],
            "quality": "basic",
            "score": 2,
            "effects": {"temp": 4.0, "pressure": -10.0, "conc": 10.0},
            "assembly": False,
        },
        {
            "id": "methanol",
            "text": "CH3 + OH → CH3OH",
            "reactants": {"CH3": 1, "OH": 1},
            "products": ["CH3OH"],
            "quality": "basic",
            "score": 3,
            "effects": {"toxicity": 20.0},
            "assembly": False,
        },
        {
            "id": "ethanol",
            "text": "C2H5 + OH → C2H5OH",
            "reactants": {"C2H5": 1, "OH": 1},
            "products": ["C2H5OH"],
            "quality": "basic",
            "score": 3,
            "effects": {"flammable": 6.0},
            "assembly": False,
        },
        {
            "id": "nitrobenzene",
            "text": "C6H5 + NO2 → C6H5NO2",
            "reactants": {"C6H5": 1, "NO2": 1},
            "products": ["C6H5NO2"],
            "quality": "basic",
            "score": 4,
            "effects": {"toxicity": 25.0},
            "assembly": False,
        },
        {
            "id": "redox",
            "text": "C2H3 + MnO4 → C2H3O2 + MnO2",
            "reactants": {"C2H3": 1, "MnO4": 1},
            "products": ["C2H3O2", "MnO2"],
            "quality": "basic",
            "score": 4,
            "effects": {"toxicity": -10.0},
            "assembly": False,
        },
        {
            "id": "esterify",
            "text": "CH3 + COOH + C2H5 + OH → CH3COOC2H5 + H2O",
            "reactants": {"CH3": 1, "COOH": 1, "C2H5": 1, "OH": 1},
            "products": ["CH3COOC2H5", "H2O"],
            "quality": "advanced",
            "score": 8,
            "effects": {"flammable": 6.0, "conc": 15.0, "pressure": -10.0, "temp": 2.0},
            "assembly": True,
        },
        {
            "id": "nacl2",
            "text": "2Na + 2Cl → 2NaCl",
            "reactants": {"Na": 2, "Cl": 2},
            "products": ["2NaCl"],
            "quality": "advanced",
            "score": 6,
            "effects": {"shield": True, "shield_bonus": 2, "conc": 20.0, "temp": 2.0},
            "assembly": True,
        },
        {
            "id": "saponify",
            "text": "COOH + Na + OH → COONa + H2O",
            "reactants": {"COOH": 1, "Na": 1, "OH": 1},
            "products": ["COONa", "H2O"],
            "quality": "advanced",
            "score": 7,
            "effects": {"temp": 2.0, "pressure": -12.0, "conc": 15.0},
            "assembly": True,
        },
        {
            "id": "hydrogenate",
            "text": "C2H3 + CH3 + H → C3H7",
            "reactants": {"C2H3": 1, "CH3": 1, "H": 1},
            "products": ["C3H7"],
            "quality": "advanced",
            "score": 6,
            "effects": {"temp": -4.0, "conc": 10.0},
            "assembly": True,
        },
        {
            "id": "sulfuric",
            "text": "SO3H + OH → H2SO4",
            "reactants": {"SO3H": 1, "OH": 1},
            "products": ["H2SO4"],
            "quality": "precise",
            "score": 9,
            "effects": {"temp": 6.0, "pressure": -10.0, "conc": 20.0},
            "assembly": True,
        },
    ],
    # 第四批：工程师等阶（本局有效）
    "levels": {
        "lv2": {
            "min_length": 8,
            "min_equations": 1,
            "combo_window_mult": 1.2,
            "reaction_score_mult": 1.1,
        },
        "lv3": {
            "min_length": 12,
            "min_equations": 3,
            "min_advanced": 1,
            "toxicity_growth_mult": 0.7,
            "shield_grant": 1,
        },
        "lv4": {
            "min_length": 16,
            "min_equations": 5,
            "explosion_temp_mult": 0.7,
            "tier1_soften_chance": 0.35,
        },
        "lv5": {
            "min_length": 20,
            "min_equations": 8,
            "min_advanced": 2,
            "backlash_damage_mult": 0.5,
            "score_mult": 1.15,
        },
    },
    # 第四批：粒子自组装（碳链稳定度 + 游离粒子方程式）
    "assembly": {
        "scan_interval": 2.0,
        "chain_tiers": [4, 6, 8],
        "stability_threshold": 0.6,
        "carbon_atoms": {
            "CH3": 1,
            "C2H5": 2,
            "C3H7": 3,
            "C6H5": 6,
            "C2H3": 2,
            "COOH": 1,
            "CHO": 1,
            "CN": 1,
        },
        "bulky_groups": ["IPR", "TBU"],
        "bulky_penalty": 0.10,
        "bulky_adjacent_penalty": 0.15,
        "unsaturation_groups": ["C2H3"],
        "unsaturation_penalty": 0.06,
        "nitrogen_groups": ["CN", "NO2", "NH2"],
        "nitrogen_penalty": 0.05,
        "rewards": {
            "4": {"score": 6, "grow": 1, "shield": False, "credits": 2},
            "6": {"score": 12, "grow": 2, "shield": True, "credits": 4},
            "8": {"score": 20, "grow": 2, "shield": True, "credits": 6},
        },
        "equation_cooldown": 6.0,
        "equation_credits": {"basic": 1, "advanced": 2, "precise": 3},
    },
    # 第四批：氧化还原护盾（吃下强基团截断的同时获得）
    "redox_shield": {
        "duration": 8.0,
        "swallow_score": 2,
        "swallow_grow": 1,
    },
    # 第四批：惰性气体稀释与保护
    "inert": {
        "gases": ["N2", "AR"],
        "cloud_radius": 2.4,
        "cloud_ttl": 4.0,
        "cloud_shrink": 0.25,
        "cloud_ttl_cut": 0.25,
        "cloud_min_radius": 0.6,
        "conc_reduce": 8.0,
        "toxicity_reduce": 4.0,
        "toxicity_gain_mult": 0.5,
        "blast_radius_mult": 0.8,
        "pressure_gain": 5.0,
        "pressure_decay_per_sec": 2.0,
    },
    # 第五批：三态介质（固相 → 液相 → 气相，单向按时间推进）
    "medium": {
        "enabled": True,
        "solid_duration": 50.0,
        "liquid_duration": 60.0,
        # 相变时间倍率：温度超过舒适上限 / 压力超过减速阈值后线性加速
        "time_scale_max_extra": 1.5,
        "time_scale_cap": 2.5,
        "solid_speed_player": 0.9,
        "solid_speed_opponent": 0.75,
        "liquid_speed_player": 1.0,
        "liquid_speed_opponent": 1.0,
        "gas_speed_player": 0.85,
        "gas_speed_opponent": 1.0,
        "obstacle_count": 12,
        "obstacle_min_distance": 4,
        "obstacle_spacing": 2,
        "particle_target": 10,
        "particle_score": 1,
        "fog_radius": 7.0,
        "fog_fade": 1.5,
        "fog_vignette": 64,
        # 相变进程：时间基线 1 秒 ≈ 1 单位（受温度/压力加速），事件额外加速
        # 上限 = solid + liquid = 110
        "progress_grow_every": 4,
        "progress_grow_bonus": 1.5,
        "progress_cut_bonus": 2.0,
        "progress_kill_bonus": 4.0,
        "progress_reaction_bonus": 2.0,
        "micro_fuse_liquid": 6.0,
        "micro_fuse_gas": 3.0,
        "micro_blast_radius": 1.6,
        "micro_blast_tier": 1,
        "micro_blast_temp": 4.0,
        "split_min_length": 3,
        "split_max_extra": 3,
        "regrow_delay": 4.0,
        "regrow_interval": 1.0,
        "gate_count": 1,
        "gate_length": 5,
        "gate_min_distance": 8,
        "gate_trigger_radius": 3.0,
        "gate_time_seconds": 15.0,
        "gate_reward_grow": 2,
        "gate_reward_score": 6,
        "gate_penalty_hazards": 1,
        "gate_penalty_opponents": 1,
    },
    # 我方蛇速度随对局时间缓慢提升（幅度很小，只作用于真人玩家）
    "speed_ramp": {
        "enabled": True,
        "window_seconds": 60.0,
        "per_minute": 0.02,
        "cap": 0.10,
    },
    # 第五批：升级三选一
    "upgrades": {
        "grow_segments": 2,
        "speed_bonus": 0.10,
        "speed_max_stacks": 3,
        "slow_interval_bonus": 0.15,
        "slow_max_stacks": 2,
    },
    # 第五轮：复活答题与延迟伤害拆弹答题
    "quiz": {
        "revive_enabled": True,
        "revive_total": 3,
        "revive_needed": 2,
        "revive_time_seconds": 12.0,
        "revive_max_per_run": 1,
        "revive_grace_seconds": 3.0,
        "revive_min_length": 6,
        "fuse_quiz_enabled": True,
        "fuse_time_seconds": 10.0,
        "fuse_reward_score": 2,
    },
    # 第五轮：元素晶片、化学史事件与危险科普
    "collection": {
        "element_crystals": True,
        "element_spawn_interval": 10.0,
        "element_first_delay": 6.0,
        "element_max_active": 2,
        "element_score": 1,
        "history_enabled": True,
        "history_pause_seconds": 6.0,
        "hazard_tips": True,
    },
    # 第六轮：特殊物质微粒桥段（纯表现 + 科普提示，不改变主流程）
    "episodes": {
        "enabled": True,
        "first_delay": 8.0,
        "interval": 18.0,
        "duration": 6.0,
        "tip_seconds": 6.0,
    },
    "audio": {"volume": 0.6, "music_volume": 0.35},
    # 第六轮：联机对战（中继服务器地址与主机快照频率）
    "online": {
        "server_url": "ws://127.0.0.1:8765",
        "snapshot_hz": 15,
        # 联机里的智能敌人蛇数量（房主端模拟并同步给加入者）
        "opponent_count": 2,
        "opponent_max": 4,
        # 敌人蛇出生距离（曼哈顿格数）与开局静止宽限（秒）
        "opponent_spawn_distance": 12,
        "opponent_grace_seconds": 2.5,
        # 开赛时双方蛇原地站定的准备时间（秒），只由大厅开赛时设置
        "start_grace_seconds": 1.5,
    },
}

DEFAULT_RECIPE: dict[str, int] = {
    "cuso4": 2,
    "fecl3": 0,
    "kmno4": 0,
    "k2cr2o7": 0,
    "cocl2": 0,
    "pbi2": 1,
    "feso4": 0,
    "niso4": 0,
    "k2cro4": 0,
    "i2": 0,
    "br2": 0,
    "cucl2": 0,
}

MODES: tuple[str, ...] = ("goal", "endless")
CONTROL_MODES: tuple[str, ...] = ("arrows", "wasd", "mouse")
DIFFICULTIES: tuple[str, ...] = ("easy", "normal", "hard")
DIFFICULTY_CHOICES: tuple[str, ...] = ("easy", "normal", "hard", "custom")

# 自定义难度：可调旋钮的默认值与取值范围 (最小值, 最大值, 步进)
CUSTOM_DEFAULTS: dict[str, Any] = {
    "player_speed": 6.0,
    "opponent_interval": 0.15,
    "opponent_count": 7,
    "opponent_inertia": 2,
    "opponent_ai": 2,
    "blast_scale": 1.0,
    "hazard_max": 4,
    "hazard_initial": 3,
    "pair_max": 3,
    "pair_initial": 2,
    "food_target": 8,
    "strong_target": 4,
}

CUSTOM_RANGES: dict[str, tuple[float, float, float]] = {
    "player_speed": (3.0, 12.0, 0.5),
    "opponent_interval": (0.10, 0.40, 0.02),
    "opponent_count": (1, 12, 1),
    "opponent_inertia": (0, 4, 1),
    "opponent_ai": (0, 3, 1),
    "blast_scale": (0.5, 2.0, 0.1),
    "hazard_max": (0, 8, 1),
    "hazard_initial": (0, 8, 1),
    "pair_max": (0, 6, 1),
    "pair_initial": (0, 6, 1),
    "food_target": (2, 14, 1),
    "strong_target": (0, 8, 1),
}

DEFAULT_PROFILE: dict[str, Any] = {
    "language": "zh",
    "muted": False,
    "music_on": True,
    "skin": "graphite",
    "mode": "goal",
    "difficulty": "normal",
    "control_mode": "arrows",
    "initial_length": 4,
    "injected_group": "none",
    "environment": "classic",
    "custom": dict(CUSTOM_DEFAULTS),
    "background": {
        "recipe": dict(DEFAULT_RECIPE),
        "particles": 45,
        "stars": 55,
    },
}


def sanitize_custom(raw: Any) -> dict[str, Any]:
    """把自定义难度参数收敛到合法范围并取整到合适精度。"""
    result: dict[str, Any] = dict(CUSTOM_DEFAULTS)
    if isinstance(raw, dict):
        for key, default in CUSTOM_DEFAULTS.items():
            lo, hi, _step = CUSTOM_RANGES[key]
            value = raw.get(key, default)
            try:
                num = float(value)
            except (TypeError, ValueError):
                num = float(default)
            if not math.isfinite(num):
                num = float(default)
            num = max(float(lo), min(float(hi), num))
            if isinstance(default, int):
                result[key] = int(round(num))
            elif key == "opponent_interval":
                result[key] = round(num, 2)
            else:
                result[key] = round(num, 1)
    result["hazard_initial"] = min(result["hazard_initial"], result["hazard_max"])
    result["pair_initial"] = min(result["pair_initial"], result["pair_max"])
    return result


def custom_overrides(custom: Any, base: dict[str, Any]) -> dict[str, Any]:
    """把自定义难度参数转换成覆盖项字典（与难度预设同构）。"""
    c = sanitize_custom(custom)
    gameplay = base["gameplay"]
    hazard_max = int(c["hazard_max"])
    pair_max = int(c["pair_max"])
    return {
        "gameplay": {
            "base_speed": float(c["player_speed"]),
            "max_speed": max(float(gameplay["max_speed"]), float(c["player_speed"])),
            "blast_scale": float(c["blast_scale"]),
        },
        "opponent": {
            "count": int(c["opponent_count"]),
            "move_interval": float(c["opponent_interval"]),
            "turn_inertia": int(c["opponent_inertia"]),
            "ai_level": int(c["opponent_ai"]),
        },
        "hazards": {
            "max_active": hazard_max,
            "initial": min(int(c["hazard_initial"]), hazard_max),
        },
        "fh": {
            "max_pairs": pair_max,
            "initial_pairs": min(int(c["pair_initial"]), pair_max),
        },
        "spawn": {
            "food_target": int(c["food_target"]),
            "strong_target": int(c["strong_target"]),
        },
    }


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """递归合并两个字典，返回新字典；override 中非字典值覆盖 base。"""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _web_store_key(path: Path) -> str:
    return Path(path).name


def _web_storage_read(name: str) -> str:
    """网页版：从浏览器 localStorage 读回存档文本（桌面版返回空串）。"""
    try:
        from . import web_bridge
    except Exception:
        return ""
    return web_bridge.storage_get(name)


def _web_storage_write(name: str, text: str) -> None:
    try:
        from . import web_bridge
    except Exception:
        return
    web_bridge.storage_set(name, text)


def _read_json(path: Path) -> dict[str, Any] | None:
    """读取 JSON 对象；不存在或损坏返回 None，损坏文件备份为 .bak。

    网页版文件系统只在内存里，实际数据来自浏览器 localStorage。
    """
    if not path.exists():
        cached = _web_storage_read(_web_store_key(path))
        if cached:
            try:
                data = json.loads(cached)
            except (ValueError, TypeError):
                return None
            return data if isinstance(data, dict) else None
        return None
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        try:
            shutil.copyfile(path, path.with_suffix(path.suffix + ".bak"))
        except OSError:
            pass
        return None
    return data if isinstance(data, dict) else None


def _write_json(path: Path, data: dict[str, Any]) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if is_web_runtime():
        # 网页版以浏览器 localStorage 为准，先落盘再写文件，读写失败也不丢进度
        _web_storage_write(_web_store_key(path), text)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write(text)


def _safe_write_json(path: Path, data: dict[str, Any]) -> None:
    """写入 JSON；在只读/受限文件系统（如网页版）下静默跳过。"""
    try:
        _write_json(path, data)
    except OSError:
        pass


def settings_path(data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "settings.json"


def profile_path(data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "profile.json"


def highscore_path(data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "highscore.json"


# 第六轮开发过程中的过渡默认（世界 54×34 + 可视 36×22）：存档若正好停在这组
# 未被玩家改动过的值，直接升级到当前默认，避免试玩档看不到更大的地图。
INTERIM_WORLD_DEFAULT = {"cols": 54, "rows": 34, "view_cols": 36, "view_rows": 22}


def load_settings(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """加载 settings.json 并与默认值合并；文件缺失时生成默认文件。

    旧版 display 没有 view_cols（地图仍是 36×22），检测到后把棋盘尺寸
    迁移为新的世界 + 可视窗口；停留在过渡默认 54×34 的存档升级到当前世界尺寸。
    """
    path = settings_path(data_dir)
    stored = _read_json(path)
    merged = deep_merge(DEFAULT_SETTINGS, stored or {})
    stored_display = stored.get("display") if isinstance(stored, dict) else None
    if isinstance(stored_display, dict):
        if "view_cols" not in stored_display:
            for key in ("cols", "rows", "view_cols", "view_rows"):
                merged["display"][key] = DEFAULT_SETTINGS["display"][key]
        elif all(
            int(stored_display.get(key, -1)) == value
            for key, value in INTERIM_WORLD_DEFAULT.items()
        ):
            merged["display"].update(
                {
                    key: DEFAULT_SETTINGS["display"][key]
                    for key in INTERIM_WORLD_DEFAULT
                    if key in DEFAULT_SETTINGS["display"]
                }
            )
    if stored is None or stored != merged:
        _safe_write_json(path, merged)
    return merged


def save_settings(settings: dict[str, Any], data_dir: Path = DEFAULT_DATA_DIR) -> None:
    _safe_write_json(settings_path(data_dir), settings)


def load_profile(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """加载用户偏好并与默认值合并；文件缺失时生成默认文件。"""
    path = profile_path(data_dir)
    stored = _read_json(path)
    merged = deep_merge(DEFAULT_PROFILE, stored or {})
    pref = merged["background"]
    recipe = pref.get("recipe")
    if not isinstance(recipe, dict):
        recipe = dict(DEFAULT_RECIPE)
    # 药剂用量收敛到 0~5 的整数，颗粒密度收敛到 0~80
    cleaned_recipe: dict[str, int] = {}
    for key, default_amount in DEFAULT_RECIPE.items():
        try:
            amount = int(recipe.get(key, default_amount))
        except (TypeError, ValueError):
            amount = default_amount
        cleaned_recipe[key] = max(0, min(5, amount))
    try:
        particles = int(
            pref.get("particles", DEFAULT_PROFILE["background"]["particles"])
        )
    except (TypeError, ValueError):
        particles = int(DEFAULT_PROFILE["background"]["particles"])
    try:
        stars = int(pref.get("stars", DEFAULT_PROFILE["background"]["stars"]))
    except (TypeError, ValueError):
        stars = int(DEFAULT_PROFILE["background"]["stars"])
    merged["background"] = {
        "recipe": cleaned_recipe,
        "particles": max(0, min(80, particles)),
        "stars": max(0, min(80, stars)),
    }
    if merged.get("language") not in ("zh", "en"):
        merged["language"] = "zh"
    merged["muted"] = bool(merged.get("muted", False))
    merged["music_on"] = bool(merged.get("music_on", True))
    if merged.get("mode") not in MODES:
        merged["mode"] = "goal"
    if merged.get("difficulty") not in DIFFICULTY_CHOICES:
        merged["difficulty"] = "normal"
    if merged.get("control_mode") not in CONTROL_MODES:
        merged["control_mode"] = "arrows"
    from . import environments

    if not environments.is_valid_environment(merged.get("environment")):
        merged["environment"] = environments.DEFAULT_ENVIRONMENT_ID
    merged["custom"] = sanitize_custom(merged.get("custom"))
    if stored is None or stored != merged:
        _safe_write_json(path, merged)
    return merged


def save_profile(profile: dict[str, Any], data_dir: Path = DEFAULT_DATA_DIR) -> None:
    _safe_write_json(profile_path(data_dir), profile)


def load_highscores(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, int]:
    """读取各模式最高分；旧版单一 high_score 同时迁入达标与无尽。"""
    data = _read_json(highscore_path(data_dir)) or {}
    legacy = data.get("high_score")
    scores: dict[str, int] = {}
    for mode in MODES:
        raw = data.get(mode, legacy if legacy is not None else 0)
        try:
            value = int(raw)
        except (TypeError, ValueError):
            value = 0
        scores[mode] = max(0, value)
    return scores


def save_highscore(
    score: int, data_dir: Path = DEFAULT_DATA_DIR, mode: str = "goal"
) -> dict[str, int]:
    """写入指定模式的最高分（只增不减），返回保存后的各模式最高分。"""
    scores = load_highscores(data_dir)
    key = mode if mode in MODES else "goal"
    scores[key] = max(scores[key], int(score))
    _safe_write_json(highscore_path(data_dir), scores)
    return scores


def achievements_path(data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "achievements.json"


def load_achievements(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """读取成就存档；缺失或损坏时回退为空存档并落盘。"""
    path = achievements_path(data_dir)
    stored = _read_json(path)
    from . import achievements

    cleaned = achievements.sanitize_state(stored)
    if stored is None or stored != cleaned:
        _safe_write_json(path, cleaned)
    return cleaned


def save_achievements(state: dict[str, Any], data_dir: Path = DEFAULT_DATA_DIR) -> None:
    from . import achievements

    _safe_write_json(achievements_path(data_dir), achievements.sanitize_state(state))
