"""溶液背景测试：底色混色、温度偏移、颗粒数量夹取、搅拌与渲染。"""

from __future__ import annotations

import copy

import pygame
import pytest
from src.modules import chemistry as chem
from src.modules.background import Background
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
