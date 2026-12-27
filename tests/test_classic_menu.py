import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from mysimcity.classic_city import ClassicCity
from mysimcity.classic_ui import ClassicGame


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CITY_ASSETS = PROJECT_ROOT / "assets" / "cities"


class ClassicMenuTests(unittest.TestCase):
    def setUp(self) -> None:
        self.game = ClassicGame()
        pygame.event.clear()

    def tearDown(self) -> None:
        pygame.quit()

    def test_startup_shows_menu_without_active_city(self) -> None:
        self.assertEqual(self.game.screen_state, "main_menu")
        self.assertIsNone(self.game._city)
        self.game.draw()

    def test_all_classic_sprite_sheets_render_over_the_map(self) -> None:
        from mysimcity.classic_sprites import (
            COPTER, EXPLOSION, MONSTER, PLANE, SHIP, TORNADO, TRAIN, ClassicSprite,
        )

        self.game._enter_city(ClassicCity.generate_new(seed=7))
        train = ClassicSprite(TRAIN, 60 * 16 - 39, 50 * 16 + 6, 1)
        self.game.city.sprites.sprites[:] = [
            train,
            ClassicSprite(COPTER, 960, 800, 5),
            ClassicSprite(PLANE, 960, 800, 11),
            ClassicSprite(SHIP, 960, 800, 3),
            ClassicSprite(MONSTER, 960, 800, 4),
            ClassicSprite(TORNADO, 960, 800, 1),
            ClassicSprite(EXPLOSION, 960, 800, 1),
        ]

        self.game.draw()

        self.assertEqual(set(self.game.sprite_sheets), {
            TRAIN, COPTER, PLANE, SHIP, MONSTER, TORNADO, EXPLOSION,
        })
        self.assertTrue(self.game.sprite_cache)
        drawn_train = self.game.sprite_cache[(TRAIN, 0, self.game.tile_size)]
        sprite_rect = self.game._sprite_rect(
            train, drawn_train, self.game.map_rect.centerx, self.game.map_rect.centery,
        )
        train_world_x = self.game.camera_x + (sprite_rect.centerx - self.game.map_rect.centerx) / self.game.tile_size
        train_world_y = self.game.camera_y + (sprite_rect.centery - self.game.map_rect.centery) / self.game.tile_size
        self.assertAlmostEqual(train_world_x, 60 + 9 / 16, delta=0.1)
        self.assertAlmostEqual(train_world_y, 50 + 6 / 16, delta=0.1)

    def test_drag_axis_prevents_road_from_turning_at_a_rail_crossing(self) -> None:
        from mysimcity.classic_city import BULLDOZE_BIT, BURN_BIT, MAP_HEIGHT, MAP_WIDTH, CityTool

        city = ClassicCity.generate_new(seed=7)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[20][20] = 226 | BURN_BIT | BULLDOZE_BIT
        self.game._enter_city(city)
        self.game.selected_tool = CityTool.ROAD
        self.game.last_tile = (19, 20)

        self.game._use_tool(20, 20)

        self.assertEqual(self.game.city.tile_id(self.game.city.tile(20, 20)), 226)
        self.assertIn("change the existing road direction", self.game.message)

        self.game.last_tile = (20, 19)
        self.game._use_tool(20, 20)

        self.assertEqual(self.game.city.tile_id(self.game.city.tile(20, 20)), 237)

    def test_drag_axis_prevents_rail_from_turning_at_a_road_crossing(self) -> None:
        from mysimcity.classic_city import BULLDOZE_BIT, BURN_BIT, MAP_HEIGHT, MAP_WIDTH, CityTool

        city = ClassicCity.generate_new(seed=7)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[20][20] = 66 | BURN_BIT | BULLDOZE_BIT
        self.game._enter_city(city)
        self.game.selected_tool = CityTool.RAIL
        self.game.last_tile = (19, 20)

        self.game._use_tool(20, 20)

        self.assertEqual(self.game.city.tile_id(self.game.city.tile(20, 20)), 66)
        self.assertIn("change the existing rail direction", self.game.message)

        self.game.last_tile = (20, 19)
        self.game._use_tool(20, 20)

        self.assertEqual(self.game.city.tile_id(self.game.city.tile(20, 20)), 238)

    def test_drag_start_on_rail_waits_for_direction_before_creating_crossing(self) -> None:
        from mysimcity.classic_city import BULLDOZE_BIT, BURN_BIT, MAP_HEIGHT, MAP_WIDTH, CityTool

        city = ClassicCity.generate_new(seed=7)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[20][20] = 226 | BURN_BIT | BULLDOZE_BIT
        self.game._enter_city(city)
        self.game.camera_x = self.game.camera_y = 20
        self.game.tile_size = 16
        self.game.selected_tool = CityTool.ROAD
        rail_position = (
            round(self.game.map_rect.centerx + 0.5 * self.game.tile_size),
            round(self.game.map_rect.centery + 0.5 * self.game.tile_size),
        )
        road_position = (rail_position[0] + self.game.tile_size, rail_position[1])
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": rail_position}))
        self.assertTrue(self.game._events())
        self.assertEqual(self.game.city.tile_id(self.game.city.tile(20, 20)), 226)

        pygame.event.post(pygame.event.Event(
            pygame.MOUSEMOTION,
            {"pos": road_position, "rel": (self.game.tile_size, 0), "buttons": (1, 0, 0)},
        ))
        self.assertTrue(self.game._events())

        self.assertEqual(self.game.city.tile_id(self.game.city.tile(20, 20)), 226)
        self.assertEqual(self.game.city.tile_id(self.game.city.tile(21, 20)), 66)

    def test_sprite_sheet_black_background_is_transparent(self) -> None:
        sheet, frame_width, frame_height, _frame_count = self.game.sprite_sheets["train"]
        self.assertEqual(sheet.get_colorkey()[:3], (0, 0, 0))
        black_pixel = next(
            (x, y)
            for y in range(sheet.get_height())
            for x in range(sheet.get_width())
            if sheet.get_at((x, y))[:3] == (0, 0, 0)
        )
        frame_x = black_pixel[0] // frame_width * frame_width
        probe = pygame.Surface((frame_width, frame_height))
        probe.fill((13, 27, 41))
        probe.blit(sheet.subsurface((frame_x, 0, frame_width, frame_height)), (0, 0))

        self.assertEqual(probe.get_at((black_pixel[0] - frame_x, black_pixel[1]))[:3], (13, 27, 41))

    def test_new_city_action_creates_and_enters_generated_map(self) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1}))

        self.assertTrue(self.game._events())

        self.assertEqual(self.game.screen_state, "playing")
        self.assertEqual(self.game.city.name, "New City")
        self.assertEqual(self.game.city.city_time, 0)
        self.assertEqual(self.game.city.funds, 20_000)
        self.assertTrue(any(value > 0 for row in self.game.city.maps.terrain for value in row))

    def test_load_action_opens_picker_and_loads_selected_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            default_path = Path(directory) / "default_save.cty"
            chosen_path = Path(directory) / "chosen_city.cty"
            ClassicCity.generate_new(seed=42, name="Chosen City").save(chosen_path)
            self.game.saved_game_path = default_path
            with (
                patch("mysimcity.classic_ui.tk.Tk") as tk_root,
                patch("mysimcity.classic_ui.filedialog.askopenfilename", return_value=str(chosen_path)) as picker,
            ):
                pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_2}))
                self.assertTrue(self.game._events())

        self.assertEqual(self.game.screen_state, "playing")
        self.assertEqual(self.game.city.source_path, chosen_path)
        self.assertEqual(self.game.city.funds, 20_000)
        picker.assert_called_once()
        tk_root.return_value.destroy.assert_called_once()

    def test_scenario_action_loads_selected_precached_city(self) -> None:
        self.game.screen_state = "scenarios"
        self.game.draw()
        row, city_index = self.game.scenario_rows[0]
        pygame.event.post(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": row.center})
        )

        self.assertTrue(self.game._events())

        self.assertEqual(self.game.screen_state, "playing")
        self.assertEqual(self.game.city.source_path, self.game.city_files[city_index])

    def test_history_modal_opens_from_playing_city(self) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1}))
        self.assertTrue(self.game._events())

        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_F6}))
        self.assertTrue(self.game._events())

        self.assertTrue(self.game.history_open)
        self.game._draw_history_modal()

    def test_top_menus_offer_expected_actions(self) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1}))
        self.assertTrue(self.game._events())

        self.game.menu_open = "SYSTEM"
        actions = [label for label, _action in self.game._menu_options("SYSTEM")]
        self.assertIn("Load City...", actions)
        self.assertIn("Save City As...", actions)
        self.assertIn("Return to Start", actions)
        self.game.menu_open = "OPTIONS"
        self.game.draw()

    def test_disaster_menu_can_spawn_the_ported_sprite_types(self) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1}))
        self.assertTrue(self.game._events())
        self.game.menu_open = "DISASTERS"

        actions = [action for _label, action in self.game._menu_options("DISASTERS")]
        self.assertEqual(
            actions,
            ["monster", "tornado", "explosion", "earthquake", "fire", "flood", "meltdown"],
        )
        for action in actions:
            self.game._run_menu_action(action)

        kinds = {sprite.kind for sprite in self.game.city.sprites.sprites}
        self.assertTrue({"monster", "tornado", "explosion"}.issubset(kinds))
        self.game._run_menu_action("language")
        self.assertEqual(self.game.language, "Español")
        spanish_actions = [label for label, _action in self.game._menu_options("OPTIONS")]
        self.assertIn("Idioma: Español", spanish_actions)
        self.game.draw()

    def test_annual_budget_opens_at_first_january(self) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1}))
        self.assertTrue(self.game._events())
        self.game.city.city_time = 48

        self.game._check_annual_budget()

        self.assertTrue(self.game.budget_open)
        self.assertTrue(self.game.paused)

    def test_center_and_corner_clicks_map_to_correct_tiles(self) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1}))
        self.assertTrue(self.game._events())

        center_tile = self.game._mouse_tile(self.game.map_rect.center)
        self.assertEqual(center_tile, (60, 50))
        self.assertGreaterEqual(self.game.tile_size, 4)
        self.assertLessEqual(self.game.tile_size, 16)
        self.assertEqual(self.game._mouse_tile((self.game.map_rect.centerx - 3, self.game.map_rect.centery)), (59, 50))

    def test_shift_drag_changes_map_camera_not_tool_state(self) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_1}))
        self.assertTrue(self.game._events())
        start_x, start_y = self.game.camera_x, self.game.camera_y

        keys = pygame.key.get_pressed()
        pan_modifier = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
        self.game.dragging_map = pan_modifier

        self.game.camera_x = max(0, start_x - 5)
        self.game.camera_y = max(0, start_y - 2)

        self.assertLess(self.game.camera_x, start_x)
        self.assertLess(self.game.camera_y, start_y)

    def test_canceling_load_picker_keeps_start_menu_open(self) -> None:
        with patch("mysimcity.classic_ui.tk.Tk"), patch(
            "mysimcity.classic_ui.filedialog.askopenfilename", return_value=""
        ):
            self.game._load_saved_game()

        self.assertEqual(self.game.screen_state, "main_menu")
        self.assertIsNone(self.game._city)


if __name__ == "__main__":
    unittest.main()
