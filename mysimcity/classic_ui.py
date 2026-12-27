"""Classic Micropolis-style Pygame interface using original map tiles."""

from __future__ import annotations

from dataclasses import dataclass
import math
from os import environ
from pathlib import Path

import pygame
import tkinter as tk
from tkinter import filedialog

from . import __version__
from .classic_animate import animate_tiles
from .classic_city import (
    CONDUCTIVE_BIT,
    GAME_LEVELS,
    MAP_HEIGHT,
    MAP_WIDTH,
    POWER_BIT,
    START_FUNDS,
    TILE_MASK,
    TOOL_SPECS,
    ZONE_BIT,
    CityTool,
    ClassicCity,
)
from .classic_evaluate import PROBLEM_NAMES


WIDTH, HEIGHT = 1280, 800
SIDEBAR_WIDTH, TOOLBAR_WIDTH, MENU_HEIGHT = 270, 100, 28
BUDGET_PANEL = pygame.Rect(410, 190, 460, 404)
BUDGET_DONE = pygame.Rect(758, 546, 90, 32)
MAP_LEFT = SIDEBAR_WIDTH + TOOLBAR_WIDTH
TILE_PIXELS = 16
GRAY = (180, 184, 180)
LIGHT = (229, 231, 226)
SHADOW = (105, 109, 106)
INK = (27, 38, 42)
CYAN = (0, 157, 229)

TOOL_SHORTCUTS = {
    CityTool.BULLDOZER: pygame.K_b,
    CityTool.PARK: pygame.K_k,
    CityTool.RESIDENTIAL: pygame.K_r,
    CityTool.COMMERCIAL: pygame.K_c,
    CityTool.INDUSTRIAL: pygame.K_i,
    CityTool.FIRE: pygame.K_f,
    CityTool.POLICE: pygame.K_p,
    CityTool.QUERY: pygame.K_q,
    CityTool.RAIL: pygame.K_t,
    CityTool.ROAD: pygame.K_d,
    CityTool.WIRE: pygame.K_w,
    CityTool.COAL: pygame.K_o,
    CityTool.STADIUM: pygame.K_s,
    CityTool.AIRPORT: pygame.K_a,
    CityTool.SEAPORT: pygame.K_e,
    CityTool.NUCLEAR: pygame.K_n,
}
TOOL_ORDER = (
    CityTool.BULLDOZER, CityTool.PARK,
    CityTool.RESIDENTIAL, CityTool.COMMERCIAL,
    CityTool.INDUSTRIAL, CityTool.FIRE,
    CityTool.POLICE, CityTool.QUERY,
    CityTool.RAIL, CityTool.ROAD,
    CityTool.WIRE, CityTool.COAL,
    CityTool.STADIUM, CityTool.AIRPORT,
    CityTool.SEAPORT, CityTool.NUCLEAR,
)
MAP_MODES = ("CITY", "ZONES", "WIRES", "POLLUTION", "LAND_VALUE", "CRIME", "POPULATION", "TERRAIN", "GROWTH", "POWER", "TRAFFIC", "FIRE_COVER", "POLICE_COVER")
# Picture in the train sheet for each C frame; frame 5 (rail under water) is not drawn.
TRAIN_PICTURES = {1: 0, 2: 2, 3: 3, 4: 1}
SPRITE_DRAW_OFFSETS = {
    "train": (32, -16), "copter": (32, -16), "plane": (24, 0),
    "ship": (32, -16), "monster": (24, 0), "tornado": (24, 0),
    "explosion": (24, 0),
}


@dataclass(slots=True)
class ToolButton:
    rect: pygame.Rect
    tool: CityTool
    icon: pygame.Surface


class ClassicGame:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption(f"Micropolis - Python Edition {__version__}")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("Tahoma", 14)
        self.small_font = pygame.font.SysFont("Tahoma", 12)
        self.bold_font = pygame.font.SysFont("Tahoma", 14, bold=True)

        self.project_root = Path(__file__).resolve().parents[1]
        self.assets = self.project_root / "assets"
        self.cities_dir = self.assets / "cities"
        self.city_files = sorted(
            self.cities_dir.glob("*.cty"),
            key=lambda path: (not path.stem.startswith("scenario_"), path.name.lower()),
        )
        self._city: ClassicCity | None = None
        self.city_index = 0
        self.saved_game_path = Path(environ.get("LOCALAPPDATA", Path.home())) / "MySimCity" / "saved_city.cty"
        self.screen_state = "main_menu"
        self.menu_message = "Choose how to begin."
        self.scenario_scroll = 0
        self.scenario_rows: list[tuple[pygame.Rect, int]] = []
        self.atlas = pygame.image.load(str(self.assets / "tiles" / "classic.png")).convert()
        self.sprite_sheets = {
            "train": (pygame.image.load(str(self.assets / "sprites" / "classic-sprite-train.png")).convert_alpha(), 32, 32, 9),
            "copter": (pygame.image.load(str(self.assets / "sprites" / "classic-sprite-chopper.png")).convert_alpha(), 32, 32, 8),
            "plane": (pygame.image.load(str(self.assets / "sprites" / "classic-sprite-plane.png")).convert_alpha(), 48, 48, 8),
            "ship": (pygame.image.load(str(self.assets / "sprites" / "classic-sprite-ship.png")).convert_alpha(), 48, 48, 8),
            "monster": (pygame.image.load(str(self.assets / "sprites" / "classic-sprite-monster.png")).convert_alpha(), 48, 48, 16),
            "tornado": (pygame.image.load(str(self.assets / "sprites" / "classic-sprite-tornado.png")).convert_alpha(), 48, 48, 3),
            "explosion": (pygame.image.load(str(self.assets / "sprites" / "classic-sprite-explode.png")).convert_alpha(), 48, 48, 6),
        }
        for sheet, _frame_width, _frame_height, _frame_count in self.sprite_sheets.values():
            sheet.set_colorkey((0, 0, 0))
        self.sprite_cache: dict[tuple[str, int, int], pygame.Surface] = {}
        self.menu_background = pygame.image.load(str(self.assets / "menu" / "smltitle.bmp")).convert()
        self.scenario_thumbnails = {
            index: pygame.image.load(str(self.assets / "menu" / f"scen{index}u.bmp")).convert()
            for index in range(8)
        }
        map_assets = self.assets / "maps"
        self.map_palettes = {
            "data": pygame.image.load(str(map_assets / "dataColorMap.png")).convert_alpha(),
            "terrain": pygame.image.load(str(map_assets / "terrainColorMap.png")).convert_alpha(),
            "rate": pygame.image.load(str(map_assets / "rateColorMap.png")).convert_alpha(),
            "power": pygame.image.load(str(map_assets / "powerGridColorMap.png")).convert_alpha(),
        }
        self.tool_buttons = self._load_tools()
        self.selected_tool = CityTool.BULLDOZER
        self.tile_size = TILE_PIXELS
        self.camera_x, self.camera_y = MAP_WIDTH / 2, MAP_HEIGHT / 2
        self.map_rect = pygame.Rect(MAP_LEFT, MENU_HEIGHT, WIDTH - MAP_LEFT, HEIGHT - MENU_HEIGHT)
        self.paused = False
        self.speed = 2
        self.accumulator = 0.0
        self.animation_accumulator = 0.0
        self.view_mode = "CITY"
        self.message = "Select a tool, then click the city map."
        self.query_message = "Click QUERY to inspect a tile."
        self.message_time = 5.0
        self.power_alert_active = False
        self.budget_open = False
        self.history_open = False
        self.last_budget_prompt_year: int | None = None
        self.annual_budget_paused = False
        self.menu_open: str | None = None
        self.language = "English"
        # C options. They belong to the session, so every city opened gets them.
        self.options = {"auto_bulldoze": True, "auto_goto": True, "enable_sound": True, "enable_disasters": True}
        self.game_level = 0
        self.query_status: tuple[str, list[tuple[str, str]]] | None = None
        self.sounds: dict[str, pygame.mixer.Sound | None] = {}
        self.dragging_map = False
        self.drag_position = (0, 0)
        self.painting = False
        self.last_tile: tuple[int, int] | None = None
        self.pending_road_rail_tile: tuple[int, int] | None = None
        self.tile_cache: dict[tuple[int, int], pygame.Surface] = {}
        self.overlay_cache: dict[tuple[str, int, int], pygame.Surface | None] = {}
        self._bolt_surface: pygame.Surface | None = None
        self.minimap = pygame.Surface((MAP_WIDTH, MAP_HEIGHT)).convert()
        self.minimap.fill((183, 120, 47))

    @property
    def city(self) -> ClassicCity:
        if self._city is None:
            raise RuntimeError("No active city; choose New, Load, or a scenario first.")
        return self._city

    @city.setter
    def city(self, value: ClassicCity) -> None:
        self._city = value

    def _load_tools(self) -> list[ToolButton]:
        buttons = []
        for index, tool in enumerate(TOOL_ORDER):
            path = self.assets / "tools" / TOOL_SPECS[tool].icon
            icon = pygame.image.load(str(path)).convert_alpha()
            icon = pygame.transform.scale(icon, (34, 34))
            column, row = index % 2, index // 2
            rect = pygame.Rect(278 + column * 46, 48 + row * 46, 42, 42)
            buttons.append(ToolButton(rect, tool, icon))
        return buttons

    def run(self) -> None:
        running = True
        while running:
            dt = min(self.clock.tick(60) / 1000, 0.1)
            running = self._events()
            if self.screen_state == "playing":
                self._simulate(dt)
                self._animate(dt)
            self.draw()
        pygame.quit()

    def draw(self) -> None:
        if self.screen_state != "playing":
            self._draw_start_screen()
            pygame.display.flip()
            return
        self.screen.fill(GRAY)
        self._draw_menu()
        self._draw_sidebar()
        self._draw_tools()
        self._draw_map()
        if self.budget_open:
            self._draw_budget_modal()
        if self.history_open:
            self._draw_history_modal()
        if self.menu_open:
            self._draw_top_menu_dropdown()
        pygame.display.flip()

    def _draw_start_screen(self) -> None:
        background = pygame.transform.scale(self.menu_background, (WIDTH, 960))
        self.screen.blit(background, (0, -80))
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 105))
        self.screen.blit(shade, (0, 0))

        panel = pygame.Rect(300, 112, 680, 576)
        pygame.draw.rect(self.screen, (13, 69, 24), panel)
        pygame.draw.rect(self.screen, (204, 207, 194), panel, 4)
        pygame.draw.rect(self.screen, (52, 94, 54), panel.inflate(-14, -14), 2)
        self._text("MICROPOLIS", (panel.x + 42, panel.y + 32), pygame.font.SysFont("Georgia", 39, bold=True), (245, 242, 219))
        self._text("CLASSIC CITY BUILDER", (panel.x + 48, panel.y + 86), self.bold_font, (206, 219, 183))

        if self.screen_state == "main_menu":
            for rect, label, _action in self._main_menu_options():
                self._menu_button(rect, label)
            self._text(self.menu_message, (panel.x + 42, panel.bottom - 49), self.small_font, (229, 224, 193))
            self._text("1  NEW CITY     2  LOAD SAVED     3  SELECT SCENARIO     4  LEVEL", (panel.x + 42, panel.bottom - 25), self.small_font, (178, 200, 166))
        else:
            self._text("SELECT SCENARIO / PRECARGED CITY", (panel.x + 42, panel.y + 93), self.font, (218, 228, 201))
            self.scenario_rows = []
            row_top = panel.y + 138
            row_height = 49
            visible_count = 8
            max_scroll = max(0, len(self.city_files) - visible_count)
            self.scenario_scroll = min(max_scroll, max(0, self.scenario_scroll))
            for visible_index, city_index in enumerate(range(self.scenario_scroll, min(len(self.city_files), self.scenario_scroll + visible_count))):
                y = row_top + visible_index * row_height
                rect = pygame.Rect(panel.x + 34, y, panel.width - 68, 43)
                self.scenario_rows.append((rect, city_index))
                hovered = rect.collidepoint(pygame.mouse.get_pos())
                pygame.draw.rect(self.screen, (34, 96, 42) if hovered else (21, 81, 31), rect)
                pygame.draw.rect(self.screen, (168, 189, 147), rect, 1)
                path = self.city_files[city_index]
                thumbnail = self._scenario_thumbnail(path)
                if thumbnail is not None:
                    self.screen.blit(pygame.transform.scale(thumbnail, (54, 36)), (rect.x + 4, rect.y + 3))
                kind = "SCENARIO" if path.stem.startswith("scenario_") else "CITY"
                self._text(kind, (rect.x + 69, rect.y + 5), self.small_font, (191, 210, 170))
                self._text(path.stem.replace("_", " ").upper(), (rect.x + 69, rect.y + 21), self.bold_font, (247, 241, 212))
            self._menu_button(pygame.Rect(panel.x + 34, panel.bottom - 62, 128, 40), "BACK")
            self._text("CLICK A CITY  ·  UP/DOWN TO SCROLL  ·  ENTER TO OPEN", (panel.x + 180, panel.bottom - 48), self.small_font, (211, 218, 185))
            if self.menu_message:
                self._text(self.menu_message, (panel.x + 34, panel.bottom - 17), self.small_font, (235, 219, 166))

    def _main_menu_options(self):
        left = 365
        width = 550
        return (
            (pygame.Rect(left, 242, width, 66), "NEW GAME  /  NEW CITY", self._start_new_city),
            (pygame.Rect(left, 328, width, 66), "LOAD SAVED GAME", self._load_saved_game),
            (pygame.Rect(left, 414, width, 66), "SELECT SCENARIO / CITY", self._open_scenario_menu),
            (pygame.Rect(left, 500, width, 50), f"NEW CITY LEVEL:  {GAME_LEVELS[self.game_level].upper()}  (${START_FUNDS[self.game_level]:,})", self._next_level),
        )

    def _menu_button(self, rect: pygame.Rect, label: str) -> None:
        active = rect.collidepoint(pygame.mouse.get_pos())
        fill = (20, 107, 33) if active else (15, 83, 27)
        pygame.draw.rect(self.screen, fill, rect)
        pygame.draw.line(self.screen, (222, 222, 202), rect.topleft, rect.topright, 3)
        pygame.draw.line(self.screen, (222, 222, 202), rect.topleft, rect.bottomleft, 3)
        pygame.draw.line(self.screen, (93, 119, 87), rect.bottomleft, rect.bottomright, 3)
        pygame.draw.line(self.screen, (93, 119, 87), rect.topright, rect.bottomright, 3)
        font = pygame.font.SysFont("Georgia", 21, bold=True)
        text = font.render(label, True, (248, 242, 213))
        self.screen.blit(text, text.get_rect(center=rect.center))

    def _scenario_thumbnail(self, path: Path) -> pygame.Surface | None:
        scenario_order = (
            "scenario_dullsville", "scenario_san_francisco", "scenario_hamburg",
            "scenario_bern", "scenario_tokyo", "scenario_detroit",
            "scenario_boston", "scenario_rio_de_janeiro",
        )
        try:
            index = scenario_order.index(path.stem)
        except ValueError:
            return None
        return self.scenario_thumbnails[index]

    def _start_new_city(self) -> None:
        self._enter_city(ClassicCity.generate_new(level=self.game_level))

    def _next_level(self) -> None:
        self.game_level = (self.game_level + 1) % len(GAME_LEVELS)

    def _load_saved_game(self) -> None:
        self._open_load_dialog()

    def _open_scenario_menu(self) -> None:
        self.screen_state = "scenarios"
        self.menu_message = "Choose an original city or scenario."
        self.scenario_scroll = 0

    def _enter_city(self, city: ClassicCity) -> None:
        self.city = city
        self._apply_options()
        self.query_status = None
        self.screen_state = "playing"
        self.camera_x, self.camera_y = MAP_WIDTH / 2, MAP_HEIGHT / 2
        self.tile_size = max(4, min(16, min(
            (self.map_rect.width - 20) // MAP_WIDTH,
            (self.map_rect.height - 20) // MAP_HEIGHT,
        )))
        self.tile_cache.clear()
        self.paused = False
        self.budget_open = False
        self.accumulator = 0.0
        self.animation_accumulator = 0.0
        self.message = f"Welcome to {city.name}."
        self.message_time = 5.0
        self.last_budget_prompt_year = None
        self._refresh_minimap()
        self._sync_power_alert()

    def _start_scenario(self, city_index: int) -> None:
        if not 0 <= city_index < len(self.city_files):
            return
        try:
            self.city_index = city_index
            self._enter_city(ClassicCity.load(self.city_files[city_index]))
        except (OSError, ValueError) as error:
            self.menu_message = f"Could not load city: {error}"

    def _handle_start_screen_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.screen_state == "scenarios":
                    self.screen_state = "main_menu"
                    self.menu_message = "Choose how to begin."
                    return True
                return False
            if self.screen_state == "main_menu":
                if event.key in (pygame.K_1, pygame.K_n):
                    self._start_new_city()
                elif event.key in (pygame.K_2, pygame.K_l):
                    self._load_saved_game()
                elif event.key in (pygame.K_3, pygame.K_s):
                    self._open_scenario_menu()
                elif event.key == pygame.K_4:
                    self._next_level()
            elif event.key in (pygame.K_UP, pygame.K_DOWN):
                delta = -1 if event.key == pygame.K_UP else 1
                self.scenario_scroll = min(
                    max(0, len(self.city_files) - 8),
                    max(0, self.scenario_scroll + delta),
                )
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._start_scenario(self.scenario_scroll)
            return True

        if event.type == pygame.MOUSEWHEEL and self.screen_state == "scenarios":
            self.scenario_scroll = min(
                max(0, len(self.city_files) - 8),
                max(0, self.scenario_scroll - event.y),
            )
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.screen_state == "main_menu":
                for rect, _label, action in self._main_menu_options():
                    if rect.collidepoint(event.pos):
                        action()
                        return True
            elif pygame.Rect(334, 626, 128, 40).collidepoint(event.pos):
                self.screen_state = "main_menu"
                self.menu_message = "Choose how to begin."
                return True
            else:
                for rect, city_index in self.scenario_rows:
                    if rect.collidepoint(event.pos):
                        self._start_scenario(city_index)
                        return True
        return True

    def _draw_menu(self) -> None:
        pygame.draw.rect(self.screen, CYAN, (0, 0, WIDTH, MENU_HEIGHT))
        menu_items = (("SYSTEM", 22), ("OPTIONS", 224), ("DISASTERS", 412), ("WINDOWS", 666))
        for key, x in menu_items:
            label = self._menu_label(key)
            rect = pygame.Rect(x - 4, 2, 118 if label != "WINDOWS" else 130, 24)
            if rect.collidepoint(pygame.mouse.get_pos()) or self.menu_open == key:
                pygame.draw.rect(self.screen, (5, 96, 145), rect)
            self._text(label, (x, 7), self.small_font, (0, 25, 117))

        status = f"{self.city.name}   {self._date()}   {'PAUSED' if self.paused else f'SPEED {self.speed}'}"
        rendered = self.font.render(status, True, INK)
        self.screen.blit(rendered, rendered.get_rect(topright=(WIDTH - 10, 6)))

    def _menu_label(self, key: str) -> str:
        if self.language == "Español":
            return {"SYSTEM": "SISTEMA", "OPTIONS": "OPCIONES", "DISASTERS": "DESASTRES", "WINDOWS": "VENTANAS"}[key]
        return key

    def _draw_top_menu_dropdown(self) -> None:
        if not self.menu_open:
            return
        internal_items = (("SYSTEM", 22), ("OPTIONS", 224), ("DISASTERS", 412), ("WINDOWS", 666))
        x = dict(internal_items)[self.menu_open]
        options = self._menu_options(self.menu_open)
        menu_rect = pygame.Rect(x - 4, 26, 210, 12 + len(options) * 27)
        pygame.draw.rect(self.screen, (224, 227, 214), menu_rect)
        pygame.draw.rect(self.screen, (20, 49, 58), menu_rect, 2)
        for index, (label, _action) in enumerate(options):
            rect = pygame.Rect(menu_rect.left + 4, menu_rect.top + 6 + index * 27, 202, 23)
            if rect.collidepoint(pygame.mouse.get_pos()):
                pygame.draw.rect(self.screen, (7, 105, 154), rect)
                text_color = (255, 255, 255)
            else:
                text_color = (18, 35, 42)
            self._text(label, (rect.left + 7, rect.top + 4), self.small_font, text_color)

    def _menu_options(self, menu: str) -> list[tuple[str, str]]:
        spanish = self.language == "Español"
        if menu == "SYSTEM":
            if spanish:
                return [("Nueva ciudad", "new"), ("Cargar ciudad...", "load"), ("Guardar ciudad", "save_quick"), ("Guardar como...", "save"), ("Presupuesto de servicios", "budget"), ("Volver al inicio", "start")]
            return [("New City", "new"), ("Load City...", "load"), ("Save City", "save_quick"), ("Save City As...", "save"), ("Service Budget", "budget"), ("Return to Start", "start")]
        if menu == "OPTIONS":
            if spanish:
                return [("Pausa / Reanudar", "pause"), ("Velocidad 1", "speed1"), ("Velocidad 2", "speed2"), ("Velocidad 3", "speed3"), *self._option_entries(), ("Idioma: Español", "language")]
            return [("Pause / Resume", "pause"), ("Speed 1", "speed1"), ("Speed 2", "speed2"), ("Speed 3", "speed3"), *self._option_entries(), ("Language: English", "language")]
        if menu == "DISASTERS":
            if spanish:
                return [("Monstruo", "monster"), ("Tornado", "tornado"), ("Explosión", "explosion"), ("Terremoto", "earthquake"), ("Incendio", "fire"), ("Inundación", "flood"), ("Meltdown", "meltdown")]
            return [("Monster", "monster"), ("Tornado", "tornado"), ("Explosion", "explosion"), ("Earthquake", "earthquake"), ("Fire", "fire"), ("Flood", "flood"), ("Meltdown", "meltdown")]
        if spanish:
            return [("Historial", "history"), ("Presupuesto", "budget"), ("Centrar ciudad", "center"), ("Mapa de zonas", "zones"), ("Mapa de cables", "wires"), ("Mapa de tráfico", "traffic"), ("Cobertura de bomberos", "fire_cover"), ("Cobertura de policía", "police_cover")]
        return [("City Statistics / History", "history"), ("Service Budget", "budget"), ("Center City", "center"), ("Zones Overlay", "zones"), ("Wires Overlay", "wires"), ("Traffic Overlay", "traffic"), ("Fire Cover Overlay", "fire_cover"), ("Police Cover Overlay", "police_cover")]

    def _option_entries(self) -> list[tuple[str, str]]:
        spanish = self.language == "Español"
        labels = {
            "auto_bulldoze": "Demolición automática" if spanish else "Auto-Bulldoze",
            "auto_goto": "Ir al suceso" if spanish else "Auto-Goto",
            "enable_disasters": "Desastres" if spanish else "Disasters",
            "enable_sound": "Sonido" if spanish else "Sound",
        }
        state = ("No", "Sí") if spanish else ("Off", "On")
        return [(f"{label}: {state[self.options[name]]}", name) for name, label in labels.items()]

    def _apply_options(self) -> None:
        for name, value in self.options.items():
            setattr(self.city, name, value)

    def _play_sounds(self) -> None:
        """Play what the simulation asked for; the game goes on silently without an audio device."""
        names = dict.fromkeys(self.city.pending_sounds)
        self.city.pending_sounds.clear()
        if not self.options["enable_sound"] or not pygame.mixer.get_init():
            return
        for name in names:
            if name not in self.sounds:
                try:
                    self.sounds[name] = pygame.mixer.Sound(str(self.assets / "sounds" / f"{name}.mp3"))
                except (pygame.error, OSError):
                    self.sounds[name] = None
            if self.sounds[name] is not None:
                self.sounds[name].play()

    def _handle_top_menu_click(self, position: tuple[int, int]) -> bool:
        for label, x in (("SYSTEM", 22), ("OPTIONS", 224), ("DISASTERS", 412), ("WINDOWS", 666)):
            if pygame.Rect(x - 4, 2, 118 if label != "WINDOWS" else 130, 24).collidepoint(position):
                self.menu_open = None if self.menu_open == label else label
                return True

        if self.menu_open:
            options = self._menu_options(self.menu_open)
            x = dict((("SYSTEM", 22), ("OPTIONS", 224), ("DISASTERS", 412), ("WINDOWS", 666)))[self.menu_open]
            menu_rect = pygame.Rect(x - 4, 26, 210, 12 + len(options) * 27)
            if menu_rect.collidepoint(position):
                for index, (_label, action) in enumerate(options):
                    rect = pygame.Rect(menu_rect.left + 4, menu_rect.top + 6 + index * 27, 202, 23)
                    if rect.collidepoint(position):
                        self._run_menu_action(action)
                        self.menu_open = None
                        return True
                return True
        self.menu_open = None
        return False

    def _show_city_message(self) -> None:
        """Show the latest city message now and consume its queued copies and view focus."""
        if self.city.pending_messages:
            self.message = self.city.pending_messages[-1]
            self.city.pending_messages.clear()
            self.message_time = 5.0
        self._follow_focus()

    def _follow_focus(self) -> None:
        """C doAutoGoto: jump to where something happened, if the option is on."""
        if self.city.focus_request is not None and self.options["auto_goto"]:
            self.camera_x, self.camera_y = self.city.focus_request
        self.city.focus_request = None

    def _cause_disaster(self, start, nothing: str) -> None:
        self.city.pending_messages.clear()
        start()
        if self.city.pending_messages:
            self._show_city_message()
        else:
            self.message, self.message_time = nothing, 5.0

    def _run_menu_action(self, action: str) -> None:
        if action == "new":
            self._start_new_city()
        elif action == "load":
            self._open_load_dialog()
        elif action == "save_quick":
            self._save_city()
        elif action == "save":
            self._open_save_dialog()
        elif action == "budget":
            self._toggle_budget()
        elif action == "start":
            self.screen_state = "main_menu"
            self._city = None
        elif action == "pause":
            self.paused = not self.paused
        elif action.startswith("speed"):
            self.speed = int(action[-1])
        elif action == "history":
            self.history_open = True
        elif action == "center":
            self.camera_x, self.camera_y = MAP_WIDTH / 2, MAP_HEIGHT / 2
        elif action == "zones":
            self.view_mode = "ZONES"
        elif action == "wires":
            self.view_mode = "WIRES"
        elif action in ("traffic", "fire_cover", "police_cover"):
            self.view_mode = action.upper()
        elif action in self.options:
            self.options[action] = not self.options[action]
            self._apply_options()
        elif action == "language":
            self.language = "Español" if self.language == "English" else "English"
        elif action == "mode":
            self._cycle_map_mode()
        elif action == "monster":
            self.city.sight_monster()
            self._show_city_message()
        elif action == "tornado":
            self.city.sight_tornado()
            self._show_city_message()
        elif action == "explosion":
            self.city.sprites.generate_explosion(int(self.camera_x), int(self.camera_y))
            self.message = "Explosion reported."
            self.message_time = 5.0
        elif action == "earthquake":
            self._cause_disaster(self.city._make_earthquake, "")
        elif action == "fire":
            self._cause_disaster(self.city.make_fire, "No fire could be started.")
        elif action == "flood":
            self._cause_disaster(self.city._make_flood, "No flooding reported.")
        elif action == "meltdown":
            self._cause_disaster(self.city._make_meltdown, "No nuclear plant found.")

    def _draw_sidebar(self) -> None:
        pygame.draw.rect(self.screen, GRAY, (0, MENU_HEIGHT, SIDEBAR_WIDTH, HEIGHT - MENU_HEIGHT))
        pygame.draw.line(self.screen, SHADOW, (SIDEBAR_WIDTH - 1, MENU_HEIGHT), (SIDEBAR_WIDTH - 1, HEIGHT))
        self._text("MICROPOLIS", (17, 43), pygame.font.SysFont("Georgia", 19, bold=True), (34, 48, 46))
        self._text(self.city.name[:26], (17, 68), self.bold_font, INK)

        self._inset(pygame.Rect(13, 94, 244, 115))
        self._stat("DATE", self._date(), 104)
        self._stat("FUNDS", f"${self.city.funds:,.0f}", 130)
        self._stat("TAX RATE", f"{self.city.tax_rate}%", 156)
        self._stat("POPULATION", f"~{self.city.city_pop:,}", 182)

        self._button(pygame.Rect(17, 222, 110, 30), "LOAD CITY", self._open_load_dialog)
        self._button(pygame.Rect(139, 222, 110, 30), "SAVE CITY", self._open_save_dialog)

        self._text("CITY MAP", (17, 272), self.bold_font, INK)
        self._inset(pygame.Rect(13, 294, 244, 210))
        self.screen.blit(pygame.transform.scale(self.minimap, (240, 200)), (15, 299))
        self._draw_minimap_viewport()

        self._button(pygame.Rect(17, 535, 53, 26), "CITY", lambda: self._set_view("CITY"))
        self._button(pygame.Rect(75, 535, 53, 26), "ZONES", lambda: self._set_view("ZONES"))
        self._button(pygame.Rect(133, 535, 53, 26), "WIRES", lambda: self._set_view("WIRES"))
        self._button(pygame.Rect(191, 535, 58, 26), "MAP +", self._cycle_map_mode)
        self._button(pygame.Rect(17, 573, 110, 28), "TAX  -", lambda: self._change_tax(-1))
        self._button(pygame.Rect(139, 573, 110, 28), "TAX  +", lambda: self._change_tax(1))
        self._button(pygame.Rect(17, 607, 232, 28), "SERVICE BUDGET", lambda: self._toggle_budget())

        self._inset(pygame.Rect(13, 645, 244, 113))
        self._text("CITY MESSAGE", (19, 652), self.small_font, (57, 73, 69))
        message_visible = self.message_time > 0 or self.power_alert_active
        message_color = (178, 24, 24) if self.power_alert_active else INK
        self._wrapped(self.message if message_visible else "Connect zones to roads and electricity.", pygame.Rect(20, 672, 228, 35), message_color)
        self._wrapped(self.query_message, pygame.Rect(20, 713, 228, 38), (52, 86, 102))
        self._text("SPACE: pause   1-3: speed   F3: maps", (17, 775), self.small_font, INK)

    def _draw_tools(self) -> None:
        pygame.draw.rect(self.screen, GRAY, (SIDEBAR_WIDTH, MENU_HEIGHT, TOOLBAR_WIDTH, HEIGHT - MENU_HEIGHT))
        pygame.draw.line(self.screen, SHADOW, (MAP_LEFT - 1, MENU_HEIGHT), (MAP_LEFT - 1, HEIGHT))
        self._text("TOOLS", (278, 30), self.small_font, (39, 62, 70))
        mouse = pygame.mouse.get_pos()
        for button in self.tool_buttons:
            selected = button.tool == self.selected_tool
            pygame.draw.rect(self.screen, (153, 188, 200) if selected else (198, 202, 198), button.rect)
            pygame.draw.line(self.screen, LIGHT, button.rect.topleft, button.rect.topright, 2)
            pygame.draw.line(self.screen, LIGHT, button.rect.topleft, button.rect.bottomleft, 2)
            pygame.draw.line(self.screen, SHADOW, button.rect.bottomleft, button.rect.bottomright, 2)
            pygame.draw.line(self.screen, SHADOW, button.rect.topright, button.rect.bottomright, 2)
            self.screen.blit(button.icon, button.icon.get_rect(center=button.rect.center))
            if button.rect.collidepoint(mouse):
                spec = TOOL_SPECS[button.tool]
                self._text(f"{spec.label} ${spec.cost}", (278, 792), self.small_font, INK)
        spec = TOOL_SPECS[self.selected_tool]
        self._inset(pygame.Rect(276, 426, 88, 65))
        self._text(spec.label.upper()[:13], (280, 433), self.small_font, INK)
        self._text(f"${spec.cost:,}", (280, 455), self.bold_font, (24, 55, 96))
        self._button(pygame.Rect(276, 500, 88, 30), "BUDGET", self._toggle_budget)

    def _draw_map(self) -> None:
        self.screen.set_clip(self.map_rect)
        self.screen.fill((5, 5, 9), self.map_rect)
        half_w = self.map_rect.width / (2 * self.tile_size)
        half_h = self.map_rect.height / (2 * self.tile_size)
        x0, x1 = max(0, int(self.camera_x - half_w) - 1), min(MAP_WIDTH, int(self.camera_x + half_w) + 2)
        y0, y1 = max(0, int(self.camera_y - half_h) - 1), min(MAP_HEIGHT, int(self.camera_y + half_h) + 2)
        center_x, center_y = self.map_rect.center
        bolt_on = (pygame.time.get_ticks() // 400) % 2 == 0
        if self._bolt_surface is None or self._bolt_surface.get_width() != self.tile_size:
            self._bolt_surface = self._make_bolt_surface(self.tile_size)
        for y in range(y0, y1):
            for x in range(x0, x1):
                value = self.city.grid[y][x]
                tile_id = value & TILE_MASK
                px = round(center_x + (x + 0.5 - self.camera_x) * self.tile_size)
                py = round(center_y + (y + 0.5 - self.camera_y) * self.tile_size)
                rect = pygame.Rect(px, py, self.tile_size, self.tile_size)
                self.screen.blit(self._tile_surface(tile_id), rect)
                if (
                    bolt_on
                    and self.view_mode == "CITY"
                    and tile_id >= 240
                    and value & ZONE_BIT
                    and not value & POWER_BIT
                ):
                    self.screen.blit(self._bolt_surface, rect)
                if self.view_mode == "WIRES" and value & CONDUCTIVE_BIT:
                    pygame.draw.rect(self.screen, (0, 245, 255), rect, 1)
                elif self.view_mode == "ZONES" and value & ZONE_BIT:
                    pygame.draw.rect(self.screen, (255, 247, 0), rect, 1)
                elif self.view_mode not in ("CITY", "WIRES", "ZONES"):
                    map_value = self._map_value_at(self.view_mode, x, y, value)
                    overlay = self._map_overlay_surface(self.view_mode, map_value, self.tile_size)
                    if overlay is not None:
                        self.screen.blit(overlay, rect)
        self._draw_sprites(center_x, center_y)
        self._draw_ghost(center_x, center_y, x0, x1, y0, y1)
        self._draw_query_panel()
        self.screen.set_clip(None)
        pygame.draw.rect(self.screen, (34, 38, 32), self.map_rect, 1)
        tile = self._mouse_tile(pygame.mouse.get_pos())
        if tile:
            x, y = tile
            self._text(
                f"Tile {self.city.tile_id(self.city.tile(x, y))}   X {x}  Y {y}   {TOOL_SPECS[self.selected_tool].label} ${TOOL_SPECS[self.selected_tool].cost}",
                (MAP_LEFT + 10, HEIGHT - 20), self.small_font, (225, 228, 210),
            )

    def _draw_query_panel(self) -> None:
        """C showZoneStatus: the ratings of the last place inspected with the query tool."""
        if self.query_status is None or self.selected_tool != CityTool.QUERY:
            return
        name, ratings = self.query_status
        panel = pygame.Rect(self.map_rect.x + 12, self.map_rect.y + 12, 214, 38 + len(ratings) * 19)
        pygame.draw.rect(self.screen, (224, 227, 214), panel)
        pygame.draw.rect(self.screen, (20, 49, 58), panel, 2)
        self._text(name, (panel.x + 12, panel.y + 9), self.bold_font, INK)
        for index, (label, value) in enumerate(ratings):
            y = panel.y + 32 + index * 19
            self._text(label, (panel.x + 12, y), self.small_font, (53, 65, 66))
            self._text(value, (panel.x + 100, y), self.small_font, INK)

    def _draw_sprites(self, center_x: int, center_y: int) -> None:
        if self._city is None:
            return
        for sprite in self.city.sprites.sprites:
            if sprite.kind not in self.sprite_sheets:
                continue
            sheet, frame_width, frame_height, frame_count = self.sprite_sheets[sprite.kind]
            frame_count = min(frame_count, sheet.get_width() // frame_width)
            picture = sprite.frame - 1
            if sprite.kind == "train":
                if sprite.frame not in TRAIN_PICTURES:
                    continue
                picture = TRAIN_PICTURES[sprite.frame]
            frame = max(0, min(frame_count - 1, picture))
            source = pygame.Rect(frame * frame_width, 0, frame_width, frame_height)
            cache_key = (sprite.kind, frame, self.tile_size)
            surface = self.sprite_cache.get(cache_key)
            if surface is None:
                surface = sheet.subsurface(source)
                if self.tile_size != 16:
                    scale = max(1, round(frame_width * self.tile_size / 16))
                    surface = pygame.transform.scale(surface, (scale, scale))
                self.sprite_cache[cache_key] = surface
            rect = self._sprite_rect(sprite, surface, center_x, center_y)
            self.screen.blit(surface, rect)

    def _sprite_rect(self, sprite, surface: pygame.Surface, center_x: int, center_y: int) -> pygame.Rect:
        offset_x, offset_y = SPRITE_DRAW_OFFSETS[sprite.kind]
        world_x = (sprite.x + offset_x) / 16
        world_y = (sprite.y + offset_y) / 16
        screen_x = round(center_x + (world_x - self.camera_x) * self.tile_size)
        screen_y = round(center_y + (world_y - self.camera_y) * self.tile_size)
        return surface.get_rect(topleft=(screen_x, screen_y))

    def _tile_surface(self, tile_id: int) -> pygame.Surface:
        key = tile_id, self.tile_size
        if key not in self.tile_cache:
            source = pygame.Rect((tile_id % 32) * 16, (tile_id // 32) * 16, 16, 16)
            tile = self.atlas.subsurface(source)
            if self.tile_size != 16:
                tile = pygame.transform.scale(tile, (self.tile_size, self.tile_size))
            self.tile_cache[key] = tile
        return self.tile_cache[key]

    @staticmethod
    def _make_bolt_surface(size: int) -> pygame.Surface:
        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        scale = size / 16
        points = [
            (9.5, 0.5), (4.5, 9.0), (8.0, 9.0),
            (6.0, 15.5), (12.0, 6.5), (8.0, 6.5),
            (11.0, 0.5),
        ]
        scaled = [(x * scale, y * scale) for x, y in points]
        pygame.draw.polygon(surface, (255, 224, 40), scaled)
        pygame.draw.polygon(surface, (120, 80, 0), scaled, 1)
        return surface

    def _draw_ghost(self, cx: int, cy: int, x0: int, x1: int, y0: int, y1: int) -> None:
        tile = self._mouse_tile(pygame.mouse.get_pos())
        spec = TOOL_SPECS[self.selected_tool]
        if tile is None:
            return
        x, y = tile
        if spec.size == 1:
            if x < x0 or x > x1 or y < y0 or y > y1:
                return
            rect = pygame.Rect(
                round(cx + (x + 0.5 - self.camera_x) * self.tile_size),
                round(cy + (y + 0.5 - self.camera_y) * self.tile_size),
                self.tile_size,
                self.tile_size,
            )
            pygame.draw.rect(self.screen, (241, 238, 56), rect, max(1, self.tile_size // 8))
            return
        left, top = x - 1, y - 1
        if left + spec.size < x0 or left > x1 or top + spec.size < y0 or top > y1:
            return
        rect = pygame.Rect(
            round(cx + (left + 0.5 - self.camera_x) * self.tile_size),
            round(cy + (top + 0.5 - self.camera_y) * self.tile_size),
            spec.size * self.tile_size,
            spec.size * self.tile_size,
        )
        pygame.draw.rect(self.screen, (241, 238, 56), rect, max(1, self.tile_size // 8))

    def _draw_minimap_viewport(self) -> None:
        left = max(0, self.camera_x - self.map_rect.width / (2 * self.tile_size))
        top = max(0, self.camera_y - self.map_rect.height / (2 * self.tile_size))
        width = min(MAP_WIDTH - left, self.map_rect.width / self.tile_size)
        height = min(MAP_HEIGHT - top, self.map_rect.height / self.tile_size)
        rect = pygame.Rect(15 + round(left * 2), 299 + round(top * 2), max(2, round(width * 2)), max(2, round(height * 2)))
        pygame.draw.rect(self.screen, (255, 255, 255), rect, 1)

    def _events(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if self.screen_state != "playing":
                if not self._handle_start_screen_event(event):
                    return False
                continue
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.history_open:
                        self.history_open = False
                        continue
                    if self.budget_open:
                        self.budget_open = False
                        if self.annual_budget_paused:
                            self.paused = False
                            self.annual_budget_paused = False
                        continue
                    return False
                if event.key == pygame.K_F4:
                    self._toggle_budget()
                if event.key == pygame.K_F6:
                    self.history_open = not self.history_open
                if event.key == pygame.K_SPACE or event.key == pygame.K_F5:
                    self.paused = not self.paused
                elif event.key == pygame.K_F3:
                    self._cycle_map_mode()
                elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    self.speed = event.key - pygame.K_0
                elif event.key == pygame.K_F2:
                    self._load_next_city()
                elif event.key == pygame.K_LEFT:
                    self.camera_x = max(0, self.camera_x - 2)
                elif event.key == pygame.K_RIGHT:
                    self.camera_x = min(MAP_WIDTH, self.camera_x + 2)
                elif event.key == pygame.K_UP:
                    self.camera_y = max(0, self.camera_y - 2)
                elif event.key == pygame.K_DOWN:
                    self.camera_y = min(MAP_HEIGHT, self.camera_y + 2)
                elif event.key == pygame.K_HOME:
                    self.camera_x, self.camera_y = MAP_WIDTH / 2, MAP_HEIGHT / 2
                elif pygame.key.get_mods() & pygame.KMOD_CTRL and event.key == pygame.K_s:
                    self._open_save_dialog()
                else:
                    for tool, key in TOOL_SHORTCUTS.items():
                        if event.key == key:
                            self.selected_tool = tool
                            break
            elif event.type == pygame.MOUSEWHEEL:
                self.tile_size = max(6, min(32, self.tile_size + event.y * 2))
                self.tile_cache.clear()
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1 and (event.pos[1] <= 28 or self.menu_open):
                    if self._handle_top_menu_click(event.pos):
                        continue
                keys = pygame.key.get_pressed()
                pan_modifier = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT] or keys[pygame.K_SPACE])
                if event.button in (2, 3) or (event.button == 1 and pan_modifier and self.map_rect.collidepoint(event.pos)):
                    self.dragging_map, self.drag_position = True, event.pos
                elif event.button == 1 and self.history_open:
                    if pygame.Rect(758, 512, 90, 32).collidepoint(event.pos):
                        self.history_open = False
                elif event.button == 1 and self.budget_open:
                    self._click_budget(event.pos)
                elif event.button == 1 and not self._click_controls(event.pos):
                    tile = self._mouse_tile(event.pos)
                    if tile:
                        self.painting = True
                        self.last_tile = None
                        if self.selected_tool in (CityTool.ROAD, CityTool.RAIL):
                            self.pending_road_rail_tile = tile
                        else:
                            self._use_tool(*tile)
            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button in (2, 3) or event.button == 1:
                    self.dragging_map = False
                if event.button == 1:
                    if self.pending_road_rail_tile is not None:
                        self._use_tool(*self.pending_road_rail_tile)
                        self.pending_road_rail_tile = None
                    self.painting, self.last_tile = False, None
            elif event.type == pygame.MOUSEMOTION:
                if self.dragging_map:
                    dx = event.pos[0] - self.drag_position[0]
                    dy = event.pos[1] - self.drag_position[1]
                    self.camera_x = max(0, min(MAP_WIDTH, self.camera_x - dx / self.tile_size))
                    self.camera_y = max(0, min(MAP_HEIGHT, self.camera_y - dy / self.tile_size))
                    self.drag_position = event.pos
                elif self.painting and self.selected_tool in (CityTool.ROAD, CityTool.WIRE, CityTool.BULLDOZER, CityTool.RAIL):
                    tile = self._mouse_tile(event.pos)
                    if tile:
                        if self.pending_road_rail_tile is not None and tile != self.pending_road_rail_tile:
                            start_x, start_y = self.pending_road_rail_tile
                            dx, dy = tile[0] - start_x, tile[1] - start_y
                            axis = "horizontal" if abs(dx) >= abs(dy) else "vertical"
                            self.pending_road_rail_tile = None
                            self._use_tool(start_x, start_y, axis=axis)
                            self._use_tool(*tile, axis=axis)
                        else:
                            self._use_tool(*tile)
        return True

    def _click_controls(self, position: tuple[int, int]) -> bool:
        for button in self.tool_buttons:
            if button.rect.collidepoint(position):
                self.selected_tool = button.tool
                return True
        actions = (
            (pygame.Rect(17, 222, 110, 30), self._open_load_dialog),
            (pygame.Rect(139, 222, 110, 30), self._open_save_dialog),
            (pygame.Rect(17, 535, 53, 26), lambda: self._set_view("CITY")),
            (pygame.Rect(75, 535, 53, 26), lambda: self._set_view("ZONES")),
            (pygame.Rect(133, 535, 53, 26), lambda: self._set_view("WIRES")),
            (pygame.Rect(191, 535, 58, 26), self._cycle_map_mode),
            (pygame.Rect(17, 573, 110, 28), lambda: self._change_tax(-1)),
            (pygame.Rect(139, 573, 110, 28), lambda: self._change_tax(1)),
            (pygame.Rect(17, 607, 232, 28), self._toggle_budget),
            (pygame.Rect(276, 500, 88, 30), self._toggle_budget),
        )
        for rect, action in actions:
            if rect.collidepoint(position):
                action()
                return True
        return False

    def _use_tool(self, x: int, y: int, axis: str | None = None) -> None:
        if self.last_tile == (x, y):
            return
        previous_tile = self.last_tile
        self.last_tile = x, y
        if axis is None and previous_tile is not None:
            dx, dy = x - previous_tile[0], y - previous_tile[1]
            if dx or dy:
                axis = "horizontal" if abs(dx) >= abs(dy) else "vertical"
        result = self.city.place_tool(self.selected_tool, x, y, axis=axis)
        self.message = result.message
        self.message_time = 3.0
        if self.selected_tool == CityTool.QUERY:
            self.query_message = result.message
            self.query_status = (result.message.split(" | ")[0], self.city.zone_status(x, y))
        if result.success and result.cost:
            self._refresh_minimap()
        self._play_sounds()
        self._sync_power_alert()

    def _mouse_tile(self, position: tuple[int, int]) -> tuple[int, int] | None:
        if not self.map_rect.collidepoint(position):
            return None
        x = math.floor(self.camera_x + (position[0] - self.map_rect.centerx) / self.tile_size)
        y = math.floor(self.camera_y + (position[1] - self.map_rect.centery) / self.tile_size)
        return (x, y) if self.city.in_bounds(x, y) else None

    def _animate(self, dt: float) -> None:
        # C animateTiles is called by the front end on its own timer (not by the simulation);
        # the engine does not fix the rate, so 0.2 s is used here.
        self.animation_accumulator += dt
        while self.animation_accumulator >= 0.2:
            self.animation_accumulator -= 0.2
            animate_tiles(self.city)

    def _simulate(self, dt: float) -> None:
        self.message_time = max(0, self.message_time - dt)
        if self.paused or self.budget_open:
            return
        interval = {1: 0.12, 2: 0.06, 3: 0.025}[self.speed]
        self.accumulator += dt
        while self.accumulator >= interval:
            self.accumulator -= interval
            self.city.advance_tick()
            if self.city.pending_messages:
                self.message = self.city.pending_messages.pop(0)
                self.message_time = 5.0
            elif self.city.minor_messages and self.message_time <= 0:
                self.message = self.city.minor_messages[-1]
                self.message_time = 5.0
            self.city.minor_messages.clear()
            self._follow_focus()
            self._play_sounds()
            self._sync_power_alert()
            self._check_annual_budget()
            if self.budget_open:
                break

    def _check_annual_budget(self) -> None:
        if self.city.month != 1 or self.city.city_time % 48 != 0:
            return
        if self.last_budget_prompt_year == self.city.year:
            return
        self.last_budget_prompt_year = self.city.year
        self.city.recalculate_budget_funds()
        self.budget_open = True
        self.annual_budget_paused = True
        self.paused = True

    def _open_load_dialog(self) -> None:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        initial_dir = self.saved_game_path.parent
        initial_dir.mkdir(parents=True, exist_ok=True)
        selected = filedialog.askopenfilename(
            parent=root,
            title="Load Micropolis City",
            initialdir=str(initial_dir),
            filetypes=(("Micropolis city", "*.cty"), ("All files", "*.*")),
        )
        root.destroy()
        if selected:
            try:
                self._enter_city(ClassicCity.load(Path(selected)))
                self._notify(f"Loaded {Path(selected).name}")
            except (OSError, ValueError) as error:
                self._notify(f"Could not load city: {error}")

    def _open_save_dialog(self) -> None:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        initial_dir = self.saved_game_path.parent
        initial_dir.mkdir(parents=True, exist_ok=True)
        selected = filedialog.asksaveasfilename(
            parent=root,
            title="Save Micropolis City",
            initialdir=str(initial_dir),
            initialfile=f"{self.city.name.lower().replace(' ', '_')}.cty",
            defaultextension=".cty",
            filetypes=(("Micropolis city", "*.cty"), ("All files", "*.*")),
        )
        root.destroy()
        if selected:
            try:
                path = Path(selected)
                self.city.save(path)
                self.saved_game_path = path
                self._notify(f"Saved to {path.name}")
            except OSError as error:
                self._notify(f"Could not save city: {error}")

    def _load_next_city(self) -> None:
        if not self.city_files:
            self._notify("No original city maps found.")
            return
        self.city_index = (self.city_index + 1) % len(self.city_files)
        try:
            self._enter_city(ClassicCity.load(self.city_files[self.city_index]))
            self._notify(f"Loaded {self.city.name}")
            self._sync_power_alert()
        except (OSError, ValueError) as error:
            self._notify(f"Could not load city: {error}")

    def _save_city(self) -> None:
        self._open_save_dialog()

    def _change_tax(self, amount: int) -> None:
        self.city.tax_rate = max(0, min(20, self.city.tax_rate + amount))
        self.city.recalculate_budget_funds()

    def _toggle_budget(self) -> None:
        self.budget_open = not self.budget_open
        if self.budget_open:
            self.city.recalculate_budget_funds()

    def _draw_budget_modal(self) -> None:
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 132))
        self.screen.blit(shade, (0, 0))

        panel = BUDGET_PANEL
        pygame.draw.rect(self.screen, GRAY, panel)
        pygame.draw.line(self.screen, LIGHT, panel.topleft, panel.topright, 3)
        pygame.draw.line(self.screen, LIGHT, panel.topleft, panel.bottomleft, 3)
        pygame.draw.line(self.screen, SHADOW, panel.bottomleft, panel.bottomright, 3)
        pygame.draw.line(self.screen, SHADOW, panel.topright, panel.bottomright, 3)
        left = panel.x + 22
        self._text("ANNUAL SERVICE BUDGET", (left, panel.y + 17), self.bold_font, INK)
        city = self.city
        self._text(
            f"Cash ${city.funds:,.0f}  +  taxes ${city.tax_fund:,.0f}  =  ${city.funds + city.tax_fund:,.0f}",
            (left, panel.y + 41), self.small_font, INK,
        )

        rows = [("TAX RATE", f"{city.tax_rate}%  collects ${city.tax_fund:,} a year")]
        expenses = 0
        for service, label, requested in (
            ("road", "ROADS", city.road_fund),
            ("fire", "FIRE DEPARTMENT", city.fire_fund),
            ("police", "POLICE DEPARTMENT", city.police_fund),
        ):
            percent = getattr(city, f"{service}_percent")
            spend = int(requested * percent)
            expenses += spend
            rows.append((label, f"${spend:,} of ${requested:,}  ({percent:.0%})"))
        for index, (label, detail) in enumerate(rows):
            minus, plus = self._budget_buttons(index)
            self._text(label, (left, minus.y + 2), self.bold_font, INK)
            self._text(detail, (left, minus.y + 22), self.small_font, (37, 63, 83))
            self._button(minus, "-", None)
            self._button(plus, "+", None)

        balance = city.tax_fund - expenses
        self._text(
            f"Taxes ${city.tax_fund:,}  -  expenses ${expenses:,}  =  "
            f"{'-' if balance < 0 else '+'}${abs(balance):,} a year",
            (left, panel.y + 292), self.bold_font, (150, 30, 30) if balance < 0 else INK,
        )
        self._text("Changes take effect at the next annual budget.", (left, panel.y + 318), self.small_font, INK)
        self._button(BUDGET_DONE, "DONE", None)

    @staticmethod
    def _budget_buttons(index: int) -> tuple[pygame.Rect, pygame.Rect]:
        """The - and + buttons of a budget row: 0 is the tax rate, then roads, fire and police."""
        y = BUDGET_PANEL.y + 80 + index * 52
        return pygame.Rect(722, y, 36, 34), pygame.Rect(812, y, 36, 34)

    def _click_budget(self, position: tuple[int, int]) -> None:
        if BUDGET_DONE.collidepoint(position):
            self.budget_open = False
            if self.annual_budget_paused:
                self.paused = False
                self.annual_budget_paused = False
            return
        for index, service in enumerate((None, "road", "fire", "police")):
            minus, plus = self._budget_buttons(index)
            step = 1 if plus.collidepoint(position) else -1 if minus.collidepoint(position) else 0
            if not step:
                continue
            if service is None:
                self._change_tax(step)
            else:
                percent = getattr(self.city, f"{service}_percent")
                self.city.set_service_budget(service, percent + step * 0.1)
                self.city.recalculate_budget_funds()
            return

    def _set_view(self, mode: str) -> None:
        self.view_mode = mode

    def _cycle_map_mode(self) -> None:
        index = MAP_MODES.index(self.view_mode)
        self.view_mode = MAP_MODES[(index + 1) % len(MAP_MODES)]

    def _map_value_at(self, mode: str, x: int, y: int, tile_value: int) -> int:
        if mode == "POWER":
            return 1 if tile_value & POWER_BIT else 2 if tile_value & CONDUCTIVE_BIT else 0
        if mode == "TERRAIN":
            return self.city.maps.value_at_world("terrain", x, y)
        if mode == "GROWTH":
            return self.city.maps.value_at_world("rate_of_growth", x, y) + 128
        layer = {
            "POLLUTION": "pollution",
            "LAND_VALUE": "land_value",
            "CRIME": "crime",
            "POPULATION": "population",
            "TRAFFIC": "traffic",
            "FIRE_COVER": "fire_coverage",
            "POLICE_COVER": "police_coverage",
        }[mode]
        return self.city.maps.value_at_world(layer, x, y)

    def _map_overlay_surface(self, mode: str, value: int, tile_size: int) -> pygame.Surface | None:
        if mode == "TERRAIN":
            palette_name = "terrain"
            index = 0 if value == 0 else 1 if value < 64 else 2
        elif mode == "GROWTH":
            palette_name = "rate"
            index = min(255, max(0, value))
        elif mode == "POWER":
            palette_name = "power"
            index = min(3, max(0, value))
        else:
            palette_name = "data"
            index = min(255, max(0, value))

        key = (palette_name, index, tile_size)
        if key not in self.overlay_cache:
            color = self.map_palettes[palette_name].get_at((index, 0))
            if color.a == 0:
                self.overlay_cache[key] = None
            else:
                surface = pygame.Surface((tile_size, tile_size), pygame.SRCALPHA)
                surface.fill(color)
                self.overlay_cache[key] = surface
        return self.overlay_cache[key]

    def _draw_history_modal(self) -> None:
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 132))
        self.screen.blit(shade, (0, 0))

        panel = pygame.Rect(310, 155, 660, 470)
        pygame.draw.rect(self.screen, GRAY, panel)
        pygame.draw.line(self.screen, LIGHT, panel.topleft, panel.topright, 3)
        pygame.draw.line(self.screen, LIGHT, panel.topleft, panel.bottomleft, 3)
        pygame.draw.line(self.screen, SHADOW, panel.bottomleft, panel.bottomright, 3)
        pygame.draw.line(self.screen, SHADOW, panel.topright, panel.bottomright, 3)
        self._text("MONTHLY / LONG-TERM HISTORY", (330, 174), self.bold_font, INK)
        city = self.city
        top_problems = [
            PROBLEM_NAMES[i]
            for i in city.problem_order
            if i != 7
        ]
        status = (
            f"{city.city_class.upper()}  POP {city.city_pop:,}  "
            f"SCORE {city.city_score}  APPROVAL {city.city_yes}%"
        )
        problems = "TOP PROBLEMS: " + (", ".join(top_problems).upper() if top_problems else "NONE")
        self._text(status, (330, 192), self.small_font, INK)
        self._text(problems, (330, 204), self.small_font, INK)

        colors = (
            ((46, 160, 67), "residential"),
            ((48, 91, 214), "commercial"),
            ((215, 145, 57), "industrial"),
            ((208, 58, 58), "crime"),
            ((132, 58, 205), "pollution"),
            ((43, 120, 76), "cash"),
        )
        graph_rect = pygame.Rect(330, 210, 620, 330)
        pygame.draw.rect(self.screen, (238, 238, 221), graph_rect)
        pygame.draw.rect(self.screen, (92, 99, 92), graph_rect, 1)

        for index, (color, name) in enumerate(colors):
            values = self.city.history_series(name)
            if not values:
                continue
            maximum = max(1, max(values))
            points = []
            for x, value in enumerate(values):
                px = graph_rect.left + int(x * graph_rect.width / max(1, len(values) - 1))
                py = graph_rect.bottom - int(max(0, value) * graph_rect.height / maximum)
                points.append((px, py))
            if len(points) > 1:
                pygame.draw.lines(self.screen, color, False, points, 2)
            legend_y = 548 + (index % 3) * 20
            legend_x = 330 + (index // 3) * 210
            pygame.draw.rect(self.screen, color, pygame.Rect(legend_x, legend_y, 10, 10))
            self._text(name.upper(), (legend_x + 14, legend_y - 2), self.small_font, INK)

        self._button(pygame.Rect(758, 512, 90, 32), "DONE", None)

    def _notify(self, message: str) -> None:
        if self.city.power_shortage:
            self.power_alert_active = True
            self.message = "NOT ENOUGH POWER! Build another power plant."
            self.message_time = 0.0
            return
        self.message, self.message_time = message, 5.0

    def _sync_power_alert(self) -> None:
        if self.city.power_shortage:
            self.power_alert_active = True
            self.message = "NOT ENOUGH POWER! Build another power plant."
            self.message_time = 0.0
        elif self.power_alert_active:
            self.power_alert_active = False
            self._notify("Power supply restored.")

    def _refresh_minimap(self) -> None:
        for y, row in enumerate(self.city.grid):
            for x, value in enumerate(row):
                self.minimap.set_at((x, y), self._minimap_color(value & TILE_MASK))

    @staticmethod
    def _minimap_color(tile_id: int) -> tuple[int, int, int]:
        if 2 <= tile_id <= 20:
            return 57, 96, 212
        if 21 <= tile_id <= 43:
            return 34, 105, 40
        if 64 <= tile_id <= 206:
            return 68, 67, 59
        if 208 <= tile_id <= 222:
            return 251, 227, 42
        if 240 <= tile_id <= 422 or 956 <= tile_id <= 1018:
            return 38, 180, 54
        if 423 <= tile_id <= 611:
            return 45, 95, 235
        if 612 <= tile_id <= 692:
            return 201, 140, 55
        if tile_id >= 693:
            return 148, 139, 119
        return 183, 120, 47

    def _date(self) -> str:
        months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
        return f"{months[self.city.month - 1]} {self.city.year}"

    def _stat(self, label: str, value: str, y: int) -> None:
        self._text(label, (23, y), self.small_font, (53, 65, 66))
        self._text(value, (123, y - 1), self.bold_font, (26, 34, 35))

    def _button(self, rect: pygame.Rect, label: str, action) -> None:
        pygame.draw.rect(self.screen, GRAY, rect)
        pygame.draw.line(self.screen, LIGHT, rect.topleft, rect.topright, 2)
        pygame.draw.line(self.screen, LIGHT, rect.topleft, rect.bottomleft, 2)
        pygame.draw.line(self.screen, SHADOW, rect.bottomleft, rect.bottomright, 2)
        pygame.draw.line(self.screen, SHADOW, rect.topright, rect.bottomright, 2)
        text = self.small_font.render(label, True, INK)
        self.screen.blit(text, text.get_rect(center=rect.center))

    def _inset(self, rect: pygame.Rect) -> None:
        pygame.draw.rect(self.screen, (155, 160, 157), rect)
        pygame.draw.line(self.screen, SHADOW, rect.topleft, rect.topright, 2)
        pygame.draw.line(self.screen, SHADOW, rect.topleft, rect.bottomleft, 2)
        pygame.draw.line(self.screen, LIGHT, rect.bottomleft, rect.bottomright, 2)
        pygame.draw.line(self.screen, LIGHT, rect.topright, rect.bottomright, 2)

    def _wrapped(self, text: str, rect: pygame.Rect, color: tuple[int, int, int]) -> None:
        words, line, y = text.split(), "", rect.top
        for word in words:
            candidate = f"{line} {word}".strip()
            if self.small_font.size(candidate)[0] > rect.width and line:
                self._text(line, (rect.left, y), self.small_font, color)
                y += self.small_font.get_linesize()
                line = word
                if y + self.small_font.get_linesize() > rect.bottom:
                    return
            else:
                line = candidate
        if line and y < rect.bottom:
            self._text(line, (rect.left, y), self.small_font, color)

    def _text(self, value: str, position: tuple[int, int], font: pygame.font.Font, color: tuple[int, int, int]) -> None:
        self.screen.blit(font.render(value, True, color), position)


def main() -> None:
    ClassicGame().run()