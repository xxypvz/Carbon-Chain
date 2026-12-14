"""JSON 配置、用户偏好与最高分存档的读写。

所有可调参数、用户偏好（语言、静音、皮肤、背景配方）与最高分都以 JSON
保存在项目根目录的 data/ 下。默认值内置于本模块，文件缺失或损坏时自动
回退默认值并重建。
"""

from __future__ import annotations

import copy
import json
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
        "count": 2,
        "length": 7,
        "length_jitter": 1,
        "max_length": 14,
        "move_interval": 0.24,
        "grow_interval": 7.0,
        "respawn_delay": 4.0,
        "hit_cooldown": 1.5,
        "spawn_distance": 8,
        "cleave_score": 1,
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
        "fire": {"heat_per_sec": 6.0, "tick_interval": 0.5, "tail_loss": 1},
        "cloud": {"cl2_consume": 5.0, "o2_slow": 0.75},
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

DEFAULT_PROFILE: dict[str, Any] = {
    "language": "zh",
    "muted": False,
    "skin": "graphite",
    "initial_length": 4,
    "injected_group": "none",
    "background": {
        "recipe": dict(DEFAULT_RECIPE),
        "particles": 45,
        "stars": 55,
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
    if stored is None or stored != merged:
        _write_json(path, merged)
    return merged


def save_profile(profile: dict[str, Any], data_dir: Path = DEFAULT_DATA_DIR) -> None:
    _write_json(profile_path(data_dir), profile)


def load_highscore(data_dir: Path = DEFAULT_DATA_DIR) -> int:
    """读取最高分，缺失或损坏时返回 0。"""
    data = _read_json(highscore_path(data_dir)) or {}
    try:
        value = int(data.get("high_score", 0))
    except (TypeError, ValueError):
        value = 0
    return max(0, value)


def save_highscore(score: int, data_dir: Path = DEFAULT_DATA_DIR) -> int:
    """写入最高分（只增不减），返回保存后的最高分。"""
    best = max(load_highscore(data_dir), int(score))
    _write_json(highscore_path(data_dir), {"high_score": best})
    return best
