"""溶液背景测试：底色混色、温度偏移、颗粒数量夹取、搅拌与渲染。"""

from __future__ import annotations

import copy

import pygame
import pytest
from src.modules import chemistry as chem
from src.modules.background import VAPOR_MAX, Background, Vapor
from src.modules.config_store import DEFAULT_PROFILE, DEFAULT_RECIPE, DEFAULT_SETTINGS


@pytest.fixture(scope="module", autouse=True)
def _pygame_session():
    pygame.init()
    yield
    pygame.quit()


def make_background(
    profile: dict | None = None, width: int = 320, height: int = 200
) -> Background:
    return Background(DEFAULT_SETTINGS, profile, width=width, height=height, seed=7)


def test_default_recipe_and_particle_count_from_profile() -> None:
    bg = make_background(DEFAULT_PROFILE)
    assert bg.recipe == DEFAULT_RECIPE
    assert len(bg.particles) == int(DEFAULT_PROFILE["background"]["particles"])
    assert len(bg.stars) == int(DEFAULT_PROFILE["background"]["stars"]) == 55


def test_apply_profile_handles_missing_and_invalid_values() -> None:
    bg = make_background({})
    assert bg.recipe == DEFAULT_RECIPE
    assert len(bg.particles) == int(DEFAULT_PROFILE["background"]["particles"])
    assert len(bg.stars) == int(DEFAULT_PROFILE["background"]["stars"])
    bg.apply_profile({"background": {"recipe": {"kmno4": 3}, "particles": "bad"}})
    assert bg.recipe["kmno4"] == 3
    assert len(bg.particles) == int(DEFAULT_PROFILE["background"]["particles"])
    bg.apply_profile({"background": {"stars": "bad"}})
    assert len(bg.stars) == int(DEFAULT_PROFILE["background"]["stars"])
    bg.apply_profile({"background": {"stars": 500}})
    assert len(bg.stars) == 80
    bg.apply_profile({"background": {"stars": -3}})
    assert bg.stars == []


def test_set_stars_clamps_and_reuses_existing() -> None:
    bg = make_background({"background": {"recipe": dict(DEFAULT_RECIPE), "stars": 10}})
    first = list(bg.stars)
    assert len(first) == 10
    bg.set_stars(5)
    assert bg.stars == first[:5]
    bg.set_stars(0)
    assert bg.stars == []
    bg.set_stars(-9)
    assert bg.stars == []
    bg.set_stars(500)
    assert len(bg.stars) == 80
    for star in bg.stars:
        assert 1.0 <= star.radius <= 2.6
        assert isinstance(star.sparkle, bool)
        assert len(star.color) == 3


def test_set_particles_clamps_and_reuses_existing() -> None:
    bg = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 10}}
    )
    first = list(bg.particles)
    bg.set_particles(5)
    assert len(bg.particles) == 5
    assert bg.particles == first[:5]
    bg.set_particles(0)
    assert bg.particles == []
    bg.set_particles(-9)
    assert bg.particles == []
    bg.set_particles(500)
    assert len(bg.particles) == 80


def test_set_recipe_ignores_unknown_keys_and_coerces() -> None:
    bg = make_background()
    bg.set_recipe({"cuso4": "4", "nope": 5})
    assert bg.recipe == {key: 0 for key in DEFAULT_RECIPE} | {"cuso4": 4}


def test_base_color_matches_chemistry_and_temperature_shift() -> None:
    bg = make_background()
    expect = chem.mix_solution_color(DEFAULT_RECIPE)
    assert bg.base_color(None) == expect
    tcfg = DEFAULT_SETTINGS["temperature"]
    hot = chem.shift_color_for_temperature(
        expect,
        float(tcfg["max"]),
        float(tcfg["comfort_min"]),
        float(tcfg["comfort_max"]),
        float(tcfg["min"]),
        float(tcfg["max"]),
    )
    assert bg.base_color(float(tcfg["max"])) == hot
    assert bg.base_color(float(tcfg["max"])) != bg.base_color(float(tcfg["min"]))


def test_update_moves_particles_and_wraps() -> None:
    bg = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 20}}
    )
    before = [(p.x, p.y) for p in bg.particles]
    bg.update(0.5)
    assert bg.time == pytest.approx(0.5)
    after = [(p.x, p.y) for p in bg.particles]
    assert before != after
    for p in bg.particles:
        assert 0.0 <= p.x < bg.width
        assert 0.0 <= p.y < bg.height
    bg.update(-1.0)
    assert bg.time == pytest.approx(0.5)


def test_stir_rotates_particles_inside_radius_only() -> None:
    bg = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 30}}
    )
    for index, particle in enumerate(bg.particles):
        particle.x = 1000.0 + index * 10.0
        particle.y = 1000.0
    target = bg.particles[0]
    target.x, target.y = 110.0, 100.0
    far = bg.particles[1]
    far.x, far.y = 300.0, 180.0
    target_before = (target.x, target.y)
    far_before = (far.x, far.y)
    influence = bg.stir(100.0, 100.0, 10.0, 0.0, radius=50.0)
    assert influence == pytest.approx(1.0 - 10.0 / 50.0)
    assert (target.x, target.y) != target_before
    assert (far.x, far.y) == far_before
    assert bg.stir(5000.0, 5000.0, 5.0, 5.0, radius=20.0) == 0.0


def test_render_draws_gradient_and_particles() -> None:
    bg = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 12}}
    )
    surface = pygame.Surface((320, 200))
    surface.fill((0, 0, 0))
    bg.render(surface)
    top = surface.get_at((160, 4))[:3]
    bottom = surface.get_at((160, 196))[:3]
    plain = bg.base_color(None)
    assert top != bottom
    assert top != (0, 0, 0)
    # 温度参数会改变整体色调，且渐变缓存可复用
    bg.render(surface, temp=95.0)
    hot_top = surface.get_at((160, 4))[:3]
    bg.render(surface, temp=0.0)
    cold_top = surface.get_at((160, 4))[:3]
    assert hot_top != cold_top
    assert bg._grad_surface is not None
    bg.render(surface)
    assert plain != (0, 0, 0)


def test_render_supersaturation_haze_and_crystal_glints() -> None:
    profile = {
        "background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0, "stars": 0}
    }
    bg = make_background(profile)
    bg.time = 1.7
    clear = pygame.Surface((320, 200))
    bg.render(clear, saturation=0.0)
    cloudy = pygame.Surface((320, 200))
    bg.render(cloudy, saturation=0.9)
    assert pygame.image.tobytes(clear, "RGB") != pygame.image.tobytes(cloudy, "RGB")
    # 饱和程度越深越浑浊，且与过饱和展示拉满（1.0）不同
    full = pygame.Surface((320, 200))
    bg.render(full, saturation=1.0)
    assert pygame.image.tobytes(full, "RGB") != pygame.image.tobytes(cloudy, "RGB")
    # 越界值与 None 被夹取为 0，不抛异常
    clamped = pygame.Surface((320, 200))
    bg.render(clamped, saturation=-2.0)
    assert pygame.image.tobytes(clamped, "RGB") == pygame.image.tobytes(clear, "RGB")
    bg.render(clamped, saturation=5.0)
    bg.render(clamped, saturation=None)
    assert pygame.image.tobytes(clamped, "RGB") == pygame.image.tobytes(clear, "RGB")


def test_render_draws_twinkling_stars_and_sparkle_rays() -> None:
    from src.modules.background import Star

    plain = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0, "stars": 0}}
    )
    surface_plain = pygame.Surface((320, 200))
    plain.render(surface_plain)

    bg = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0, "stars": 1}}
    )
    bg.time = 0.0
    bg.stars = [
        Star(
            x=160.0,
            y=100.0,
            radius=3.0,
            alpha=1.0,
            phase=0.0,
            speed=1.0,
            sparkle=True,
            color=(255, 248, 232),
        )
    ]
    surface_star = pygame.Surface((320, 200))
    bg.render(surface_star)
    bytes_plain = pygame.image.tobytes(surface_plain, "RGB")
    bytes_star = pygame.image.tobytes(surface_star, "RGB")
    assert bytes_plain != bytes_star
    # 四芒星芒沿水平方向延伸（wave=0.5 → ray=10）
    assert surface_star.get_at((170, 100))[:3] != surface_plain.get_at((170, 100))[:3]
    assert surface_star.get_at((160, 110))[:3] != surface_plain.get_at((160, 110))[:3]
    # 中心一定有高亮像素
    assert surface_star.get_at((160, 100))[:3] != surface_plain.get_at((160, 100))[:3]


def test_background_does_not_mutate_profile() -> None:
    profile = copy.deepcopy(DEFAULT_PROFILE)
    snapshot = copy.deepcopy(profile)
    bg = make_background(profile)
    bg.set_recipe({"cuso4": 5})
    bg.set_particles(1)
    bg.set_stars(3)
    assert profile == snapshot


def make_vapor(kind: str = "mist", **overrides) -> Vapor:
    data = {
        "kind": kind,
        "x": 150.0,
        "y": 100.0,
        "vx": 0.0,
        "vy": -10.0,
        "radius": 20.0,
        "age": 0.0,
        "life": 5.0,
        "alpha": 0.5,
        "phase": 0.0,
        "color": (230, 240, 255),
    }
    data.update(overrides)
    return Vapor(**data)


def test_vapors_start_empty_and_spawn_during_update() -> None:
    bg = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0}}
    )
    # 首帧无雾气（纯渲染保持确定性），只有 update 才会生成
    assert bg.vapors == []
    bg.update(0.0)
    assert bg.vapors == []
    # 初始累计 0.22 秒，update(1.0) 内按 0.22 秒间隔生成 5 个
    bg.update(1.0)
    assert len(bg.vapors) == 5
    kinds = {v.kind for v in bg.vapors}
    assert kinds <= {"mist", "bubble"} and kinds  # 至少一种
    for v in bg.vapors:
        assert v.age == 0.0  # 本次 update 补货时新生成
        assert v.life >= 4.0
        assert v.alpha > 0.0
        assert len(v.color) == 3
        assert -v.radius * 2 - 8 <= v.x <= bg.width + v.radius * 2 + 8
    # 雾气缓慢上浮、气泡左右摇摆，两者都会在各自寿命内移动
    before = [(v.x, v.y) for v in bg.vapors]
    bg.update(0.5)
    after = [(v.x, v.y) for v in bg.vapors[: len(before)]]
    assert before != after
    for (_, y0), (_, y1) in zip(before, after, strict=True):
        assert y1 < y0
    assert all(v.age == pytest.approx(0.5) for v in bg.vapors[: len(before)])


def test_vapor_expires_after_life_and_wraps_horizontally() -> None:
    bg = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0}}
    )
    bg._vapor_spawn_acc = -1000.0  # 关闭自动生成，只观察手工放置的雾气
    bg.vapors = [make_vapor(life=2.0)]
    bg.update(0.5)
    assert len(bg.vapors) == 1
    assert bg.vapors[0].age == pytest.approx(0.5)
    assert bg.vapors[0].y == pytest.approx(95.0)
    bg.update(1.6)  # age 2.1 >= life 2.0 → 移除
    assert bg.vapors == []

    # 向左飘出边界后从右侧回绕
    bg.vapors = [make_vapor(x=3.0, vx=-100.0, vy=0.0, radius=4.0, life=5.0)]
    bg._vapor_spawn_acc = -1000.0
    bg.update(0.2)
    assert len(bg.vapors) == 1
    assert bg.vapors[0].x == pytest.approx(float(bg.width) + 4.0 * 2.0 + 8.0)


def test_vapors_never_exceed_max_count() -> None:
    from src.modules.background import VAPOR_INTERVAL

    bg = make_background(
        {"background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0}}
    )
    bg.vapors = [
        make_vapor(
            kind="bubble",
            x=10.0 + i * 6.0,
            y=120.0,
            vy=-4.0,
            radius=5.0,
            life=999.0,
            alpha=0.5,
        )
        for i in range(VAPOR_MAX)
    ]
    bg._vapor_spawn_acc = 0.0
    # 7 秒内不断尝试补货（7 / 0.22 > VAPOR_MAX），但数量封顶
    bg.update(7.0)
    assert len(bg.vapors) == VAPOR_MAX
    assert bg._vapor_spawn_acc == 0.0
    assert 7.0 / VAPOR_INTERVAL > VAPOR_MAX


def test_render_draws_vapors_over_background() -> None:
    profile = {
        "background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0, "stars": 0}
    }
    plain = make_background(profile)
    surface_plain = pygame.Surface((320, 200))
    plain.render(surface_plain)

    bg = make_background(profile)
    bg.vapors = [
        make_vapor(
            kind="mist", x=160.0, y=100.0, radius=40.0, age=1.0, life=6.0, alpha=0.2
        ),
        make_vapor(
            kind="bubble",
            x=80.0,
            y=60.0,
            radius=8.0,
            age=1.0,
            life=6.0,
            alpha=0.7,
            color=(200, 230, 255),
        ),
    ]
    surface = pygame.Surface((320, 200))
    bg.render(surface)
    assert pygame.image.tobytes(surface, "RGB") != pygame.image.tobytes(
        surface_plain, "RGB"
    )
    # 雾气中心被提亮
    assert surface.get_at((160, 100))[:3] != surface_plain.get_at((160, 100))[:3]
    # 气泡高光点
    assert surface.get_at((78, 58))[:3] != surface_plain.get_at((78, 58))[:3]

    # 生命刚出生（fade_in）与将尽（fade_out）时几乎不可见，不会崩
    bg.vapors = [make_vapor(age=0.01, life=6.0)]
    bg.render(surface)
    bg.vapors = [make_vapor(age=5.99, life=6.0)]
    bg.render(surface)


def make_low_power_background(profile: dict | None = None) -> Background:
    return Background(
        DEFAULT_SETTINGS, profile, width=320, height=200, seed=7, low_power=True
    )


def test_low_power_render_reuses_frame_and_throttles_overlay() -> None:
    profile = {
        "background": {"recipe": dict(DEFAULT_RECIPE), "particles": 12, "stars": 6}
    }
    bg = make_low_power_background(profile)
    assert bg.low_power is True
    surface = pygame.Surface((320, 200))
    surface.fill((0, 0, 0))
    bg.render(surface)
    frame = bg._lp_frame
    assert frame is not None and bg._lp_bases
    first = pygame.image.tobytes(surface, "RGB")
    top = surface.get_at((160, 4))[:3]
    bottom = surface.get_at((160, 196))[:3]
    assert top != bottom and top != (0, 0, 0)
    # 节流窗口内直接复用上次合成帧，不重画叠加层
    redraws = 0
    original = bg._draw_lp_overlay

    def counting(*args, **kwargs):
        nonlocal redraws
        redraws += 1
        return original(*args, **kwargs)

    bg._draw_lp_overlay = counting  # type: ignore[method-assign]
    bg.time = 3.0
    bg.render(surface)
    assert redraws == 0
    assert bg._lp_frame is frame
    assert pygame.image.tobytes(surface, "RGB") == first
    # 越过节流间隔后重画叠加层（星点闪烁随时间变化）
    bg._lp_last_draw -= 1.0
    bg.render(surface)
    assert redraws == 1
    assert bg._lp_frame is frame
    assert pygame.image.tobytes(surface, "RGB") != first


def test_low_power_render_draws_vapors_and_honors_saturation() -> None:
    profile = {
        "background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0, "stars": 0}
    }
    plain = make_low_power_background(profile)
    surface_plain = pygame.Surface((320, 200))
    plain.render(surface_plain)

    bg = make_low_power_background(profile)
    bg.vapors = [
        make_vapor(kind="mist", x=160.0, y=100.0, radius=40.0, age=1.0, life=6.0)
    ]
    surface = pygame.Surface((320, 200))
    bg.render(surface)
    assert surface.get_at((160, 100))[:3] != surface_plain.get_at((160, 100))[:3]

    clear = pygame.Surface((320, 200))
    bg.vapors = []
    bg.render(clear, saturation=0.0)
    cloudy = pygame.Surface((320, 200))
    bg.render(cloudy, saturation=0.9)
    assert pygame.image.tobytes(clear, "RGB") != pygame.image.tobytes(cloudy, "RGB")
    clamped = pygame.Surface((320, 200))
    bg.render(clamped, saturation=-2.0)
    assert pygame.image.tobytes(clamped, "RGB") == pygame.image.tobytes(clear, "RGB")


def test_low_power_quantizes_temperature_and_limits_vapors() -> None:
    from src.modules.background import (
        LOW_POWER_VAPOR_INTERVAL,
        LOW_POWER_VAPOR_MAX,
        VAPOR_INTERVAL,
        VAPOR_MAX,
    )

    assert LOW_POWER_VAPOR_MAX < VAPOR_MAX
    assert LOW_POWER_VAPOR_INTERVAL > VAPOR_INTERVAL

    profile = {
        "background": {"recipe": dict(DEFAULT_RECIPE), "particles": 0, "stars": 0}
    }
    bg = make_low_power_background(profile)
    # 低功耗下温度按 2℃ 步长量化：同一步长内复用同一底图，跨步长后更新
    warm_a = pygame.Surface((320, 200))
    warm_b = pygame.Surface((320, 200))
    bg.render(warm_a, temp=95.2)
    bg.render(warm_b, temp=95.8)
    assert pygame.image.tobytes(warm_a, "RGB") == pygame.image.tobytes(warm_b, "RGB")
    hotter = pygame.Surface((320, 200))
    bg.render(hotter, temp=97.5)
    assert pygame.image.tobytes(hotter, "RGB") != pygame.image.tobytes(warm_a, "RGB")
    # 初始累计 0.22 秒，update(1.0) 按 0.40 秒间隔只补 3 个雾气
    bg2 = make_low_power_background(profile)
    bg2.update(1.0)
    assert len(bg2.vapors) == 3
    bg2.vapors = [
        make_vapor(
            kind="bubble",
            x=10.0 + i * 6.0,
            y=120.0,
            vy=-4.0,
            radius=5.0,
            life=999.0,
        )
        for i in range(LOW_POWER_VAPOR_MAX)
    ]
    bg2._vapor_spawn_acc = 0.0
    bg2.update(7.0)
    assert len(bg2.vapors) == LOW_POWER_VAPOR_MAX
