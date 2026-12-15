"""JSON 配置、用户偏好与最高分存档的读写。

所有可调参数、用户偏好（语言、静音、皮肤、背景配方）与最高分都以 JSON
保存在项目根目录的 data/ 下。默认值内置于本模块，文件缺失或损坏时自动
回退默认值并重建。
"""

from __future__ import annotations

import copy
import json
import math
import shutil
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"

DEFAULT_SETTINGS: dict[str, Any] = {
    "display": {
        "width": 1280,
        "height": 800,
        "fps": 60,
        "cell": 32,
        "cols": 36,
        "rows": 22,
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
                "count": 2,
                "move_interval": 0.26,
                "ai_level": 0,
                "turn_inertia": 2,
            },
            "hazards": {
                "max_active": 1,
                "initial": 0,
                "spawn_delay": 5.0,
                "spawn_interval": 10.0,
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
                "max_pairs": 1,
                "initial_pairs": 0,
                "respawn_delay": 6.0,
                "spawn_weights": {
                    "hf": 10,
                    "hcl": 12,
                    "hbr": 10,
                    "hi": 8,
                    "cl2": 14,
                },
            },
        },
        "normal": {
            "gameplay": {
                "base_speed": 6.0,
                "speed_step": 1.0,
                "speed_step_every": 5,
                "max_speed": 14.0,
            },
            "opponent": {
                "count": 3,
                "move_interval": 0.19,
                "ai_level": 1,
                "turn_inertia": 2,
            },
            "hazards": {
                "max_active": 2,
                "initial": 1,
                "spawn_delay": 4.0,
                "spawn_interval": 7.0,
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
                "max_pairs": 2,
                "initial_pairs": 1,
                "respawn_delay": 4.0,
                "spawn_weights": {
                    "hf": 10,
                    "hcl": 12,
                    "hbr": 10,
                    "hi": 8,
                    "cl2": 8,
                },
            },
        },
        "hard": {
            "gameplay": {
                "base_speed": 7.0,
                "speed_step": 1.0,
                "speed_step_every": 4,
                "max_speed": 15.0,
            },
            "opponent": {
                "count": 4,
                "move_interval": 0.14,
                "ai_level": 2,
                "turn_inertia": 2,
            },
            "hazards": {
                "max_active": 3,
                "initial": 2,
                "spawn_delay": 2.0,
                "spawn_interval": 5.0,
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
                "max_pairs": 2,
                "initial_pairs": 2,
                "respawn_delay": 3.0,
                "spawn_weights": {
                    "hf": 14,
                    "hcl": 16,
                    "hbr": 14,
                    "hi": 10,
                    "cl2": 8,
                },
            },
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
        "count": 3,
        "length": 7,
        "length_jitter": 1,
        "max_length": 14,
        "move_interval": 0.19,
        "ai_level": 0,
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
        "max_active": 2,
        "initial": 1,
        "spawn_delay": 4.0,
        "spawn_interval": 7.0,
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
        },
        "strong_weights": {"F": 26, "Cl": 22, "H": 20, "Br": 14, "I": 10, "OX": 8},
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
    },
    "strongs": {
        "F": {"label": "F", "tier": 1, "color": [0, 229, 255]},
        "Cl": {"label": "Cl", "tier": 1, "color": [155, 246, 122]},
        "H": {"label": "H", "tier": 1, "color": [240, 244, 248]},
        "Br": {"label": "Br", "tier": 1, "color": [196, 120, 74]},
        "I": {"label": "I", "tier": 1, "color": [176, 132, 255]},
        "OX": {"label": "Ox", "tier": 2, "color": [255, 92, 92]},
    },
    "audio": {"volume": 0.6},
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
    "opponent_interval": 0.19,
    "opponent_count": 3,
    "opponent_inertia": 2,
    "opponent_ai": 1,
    "blast_scale": 1.0,
    "hazard_max": 2,
    "hazard_initial": 1,
    "pair_max": 2,
    "pair_initial": 1,
    "food_target": 8,
    "strong_target": 4,
}

CUSTOM_RANGES: dict[str, tuple[float, float, float]] = {
    "player_speed": (3.0, 12.0, 0.5),
    "opponent_interval": (0.10, 0.40, 0.02),
    "opponent_count": (1, 6, 1),
    "opponent_inertia": (0, 4, 1),
    "opponent_ai": (0, 2, 1),
    "blast_scale": (0.5, 2.0, 0.1),
    "hazard_max": (0, 6, 1),
    "hazard_initial": (0, 6, 1),
    "pair_max": (0, 4, 1),
    "pair_initial": (0, 4, 1),
    "food_target": (2, 14, 1),
    "strong_target": (0, 8, 1),
}

DEFAULT_PROFILE: dict[str, Any] = {
    "language": "zh",
    "muted": False,
    "skin": "graphite",
    "mode": "goal",
    "difficulty": "normal",
    "control_mode": "arrows",
    "initial_length": 4,
    "injected_group": "none",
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


def _read_json(path: Path) -> dict[str, Any] | None:
    """读取 JSON 对象；不存在或损坏返回 None，损坏文件备份为 .bak。"""
    if not path.exists():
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def settings_path(data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "settings.json"


def profile_path(data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "profile.json"


def highscore_path(data_dir: Path = DEFAULT_DATA_DIR) -> Path:
    return Path(data_dir) / "highscore.json"


def load_settings(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """加载 settings.json 并与默认值合并；文件缺失时生成默认文件。"""
    path = settings_path(data_dir)
    stored = _read_json(path)
    merged = deep_merge(DEFAULT_SETTINGS, stored or {})
    if stored is None or stored != merged:
        _write_json(path, merged)
    return merged


def save_settings(settings: dict[str, Any], data_dir: Path = DEFAULT_DATA_DIR) -> None:
    _write_json(settings_path(data_dir), settings)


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
    if merged.get("mode") not in MODES:
        merged["mode"] = "goal"
    if merged.get("difficulty") not in DIFFICULTY_CHOICES:
        merged["difficulty"] = "normal"
    if merged.get("control_mode") not in CONTROL_MODES:
        merged["control_mode"] = "arrows"
    merged["custom"] = sanitize_custom(merged.get("custom"))
    if stored is None or stored != merged:
        _write_json(path, merged)
    return merged


def save_profile(profile: dict[str, Any], data_dir: Path = DEFAULT_DATA_DIR) -> None:
    _write_json(profile_path(data_dir), profile)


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
    _write_json(highscore_path(data_dir), scores)
    return scores
