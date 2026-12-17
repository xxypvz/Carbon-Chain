"""对局环境场景预设（纯逻辑，不依赖 pygame）。

5 个环境共用同一套玩法结构（三态介质、危险品、对手、答题门墙、元素晶片、
化学史事件等），只改变背景溶剂配方、反光颗粒/星光密度、界面强调色与
专属的「特殊物质微粒桥段」（纯表现 + 科普提示，不改变主流程）。
"""

from __future__ import annotations

import random
from dataclasses import dataclass

DEFAULT_ENVIRONMENT_ID = "classic"

# 药剂键（与 chemistry.REAGENTS / config_store.DEFAULT_RECIPE 一致）
REAGENT_KEYS: tuple[str, ...] = (
    "cuso4",
    "fecl3",
    "kmno4",
    "k2cr2o7",
    "cocl2",
    "pbi2",
    "feso4",
    "niso4",
    "k2cro4",
    "i2",
    "br2",
    "cucl2",
)


@dataclass(frozen=True)
class EnvironmentDef:
    id: str
    name_key: str
    desc_key: str
    # 相对水底色的药剂覆盖项（未列出的药剂用量为 0）
    recipe: tuple[tuple[str, int], ...]
    particles: int
    stars: int
    accent: tuple[int, int, int]
    border: tuple[int, int, int]
    episode_kind: str
    episode_key: str


ENVIRONMENTS: dict[str, EnvironmentDef] = {
    "classic": EnvironmentDef(
        id="classic",
        name_key="env.classic.name",
        desc_key="env.classic.desc",
        recipe=(("cuso4", 2), ("pbi2", 1)),
        particles=45,
        stars=55,
        accent=(126, 200, 255),
        border=(96, 158, 220),
        episode_kind="brownian",
        episode_key="env.classic.episode",
    ),
    "ice": EnvironmentDef(
        id="ice",
        name_key="env.ice.name",
        desc_key="env.ice.desc",
        recipe=(("cucl2", 2), ("feso4", 1)),
        particles=30,
        stars=35,
        accent=(168, 232, 248),
        border=(120, 198, 226),
        episode_kind="nucleation",
        episode_key="env.ice.episode",
    ),
    "furnace": EnvironmentDef(
        id="furnace",
        name_key="env.furnace.name",
        desc_key="env.furnace.desc",
        recipe=(("k2cr2o7", 2), ("fecl3", 1)),
        particles=60,
        stars=20,
        accent=(255, 178, 96),
        border=(232, 122, 64),
        episode_kind="updraft",
        episode_key="env.furnace.episode",
    ),
    "abyss": EnvironmentDef(
        id="abyss",
        name_key="env.abyss.name",
        desc_key="env.abyss.desc",
        recipe=(("cuso4", 2), ("kmno4", 1)),
        particles=35,
        stars=15,
        accent=(104, 204, 232),
        border=(58, 148, 198),
        episode_kind="bubbles",
        episode_key="env.abyss.episode",
    ),
    "starry": EnvironmentDef(
        id="starry",
        name_key="env.starry.name",
        desc_key="env.starry.desc",
        recipe=(("kmno4", 2), ("cocl2", 1)),
        particles=70,
        stars=80,
        accent=(204, 164, 255),
        border=(152, 120, 236),
        episode_kind="stardust",
        episode_key="env.starry.episode",
    ),
}

ENVIRONMENT_IDS: tuple[str, ...] = tuple(ENVIRONMENTS.keys())

# 界面配套环境：蛇头选择页固定星空器皿、手册页固定冰晶；菜单、调配、对局与
# 结算跟随玩家在溶液调配中保存的环境（默认经典溶液），因此不在此表内。
SCENE_BACKGROUNDS: dict[str, str] = {
    "skins": "starry",
    "lab": "ice",
}

EPISODE_KINDS: tuple[str, ...] = (
    "brownian",
    "nucleation",
    "updraft",
    "bubbles",
    "stardust",
)


def is_valid_environment(env_id: object) -> bool:
    return isinstance(env_id, str) and env_id in ENVIRONMENTS


def get_environment(env_id: object) -> EnvironmentDef:
    """按 id 取环境定义；未知 id 回退经典溶液。"""
    if isinstance(env_id, str) and env_id in ENVIRONMENTS:
        return ENVIRONMENTS[env_id]
    return ENVIRONMENTS[DEFAULT_ENVIRONMENT_ID]


def recipe_overrides(env_id: object) -> dict[str, int]:
    """环境预设的药剂用量（完整 12 种药剂，未列出的为 0）。"""
    env = get_environment(env_id)
    amounts = {key: 0 for key in REAGENT_KEYS}
    for key, value in env.recipe:
        if key in amounts:
            amounts[key] = int(value)
    return amounts


def random_environment(rng: random.Random) -> str:
    return rng.choice(ENVIRONMENT_IDS)
