"""Pygame presentation and input handling for the city simulation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pygame

from .core import City, TileKind, ZONE_KINDS
from .persistence import default_save_path, load_city, save_city


WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 820
TILE_SIZE = 18
MAP_LEFT = 24
MAP_TOP = 116
PANEL_LEFT = MAP_LEFT + 48 * TILE_SIZE + 26

INK = (28, 43, 42)
MUTED = (105, 121, 112)
PAPER = (242, 240, 222)
PANEL = (250, 248, 235)
LINE = (211, 216, 195)
GREEN = (69, 133, 82)
HIGHLIGHT = (215, 236, 113)

TILE_COLORS = {
    TileKind.GRASS: (113, 158, 95),
    TileKind.WATER: (75, 145, 183),
    TileKind.TREE: (47, 105, 70),
    TileKind.ROAD: (89, 92, 83),
    TileKind.WIRE: (210, 178, 69),
    TileKind.PARK: (102, 177, 105),
    TileKind.RESIDENTIAL: (111, 178, 118),
    TileKind.COMMERCIAL: (104, 162, 210),
    TileKind.INDUSTRIAL: (207, 165, 91),
    TileKind.COAL: (103, 91, 83),
}

TOOL_LABELS = {
    TileKind.RESIDENTIAL: ("Residential", "R"),
    TileKind.COMMERCIAL: ("Commercial", "C"),
    TileKind.INDUSTRIAL: ("Industrial", "I"),
    TileKind.ROAD: ("Road", "D"),
    TileKind.WIRE: ("Power line", "W"),
    TileKind.COAL: ("Coal plant", "P"),
    TileKind.PARK: ("Park", "K"),
    TileKind.BULLDOZER: ("Bulldozer", "X"),
}


@dataclass(slots=True)
class Button:
    rect: pygame.Rect
    label: str
    action: str
    tool: TileKind | None = None


class CityGame:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("MySimCity | A Python city-building game")
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 22)
        self.small_font = pygame.font.Font(None, 17)
        self.title_font = pygame.font.Font(None, 34)
        self.city = City()
        self.selected_tool = TileKind.RESIDENTIAL
        self.paused = False
        self.speed = 1
        self.elapsed = 0.0
        self.message = "Build roads, zones, a coal plant and connecting wires."
        self.message_timer = 5.0
        self.buttons = self._make_buttons()
        self.map_rect = pygame.Rect(
            MAP_LEFT, MAP_TOP, self.city.width * TILE_SIZE, self.city.height * TILE_SIZE
        )

    def run(self) -> None:
        running = True
        while running:
            dt = min(self.clock.tick(60) / 1000, 0.1)
            running = self._handle_events()
            self._advance_simulation(dt)
            self._draw()
        pygame.quit()

    def _make_buttons(self) -> list[Button]:
        buttons: list[Button] = []
        tools = list(TOOL_LABELS)
        button_width = 139
        button_height = 37
        gap = 8
        start_x = PANEL_LEFT + 18
        start_y = 332
        for index, tool in enumerate(tools):
            column = index % 2
            row = index // 2
            rect = pygame.Rect(
                start_x + column * (button_width + gap),
                start_y + row * (button_height + gap),
                button_width,
                button_height,
            )
            label, shortcut = TOOL_LABELS[tool]
            buttons.append(Button(rect, f"{label}  [{shortcut}]", "tool", tool))

        y = 521
        buttons.extend(
            [
                Button(pygame.Rect(start_x, y, 139, 34), "Save city", "save"),
                Button(pygame.Rect(start_x + 147, y, 139, 34), "Load city", "load"),
                Button(pygame.Rect(start_x, y + 44, 139, 34), "Tax  -", "tax_down"),
                Button(pygame.Rect(start_x + 147, y + 44, 139, 34), "Tax  +", "tax_up"),
            ]
        )
        return buttons

    def _handle_events(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                if event.key == pygame.K_SPACE:
                    self.paused = not self.paused
                elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    self.speed = event.key - pygame.K_0
                elif event.key == pygame.K_s and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    self._save()
                elif event.key == pygame.K_l and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    self._load()
                else:
                    for tool, (_, shortcut) in TOOL_LABELS.items():
                        if event.unicode.lower() == shortcut.lower():
                            self.selected_tool = tool
                            break
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self._click_button(event.pos):
                    continue
                self._place_at(event.pos)
            if event.type == pygame.MOUSEMOTION and pygame.mouse.get_pressed()[0]:
                if self.selected_tool in (TileKind.ROAD, TileKind.WIRE, TileKind.BULLDOZER):
                    self._place_at(event.pos)
        return True

    def _click_button(self, position: tuple[int, int]) -> bool:
        for button in self.buttons:
            if not button.rect.collidepoint(position):
                continue
            if button.action == "tool" and button.tool:
                self.selected_tool = button.tool
            elif button.action == "save":
                self._save()
            elif button.action == "load":
                self._load()
            elif button.action == "tax_down":
                self.city.tax_rate = max(0, self.city.tax_rate - 1)
            elif button.action == "tax_up":
                self.city.tax_rate = min(20, self.city.tax_rate + 1)
            return True
        return False

    def _place_at(self, position: tuple[int, int]) -> None:
        if not self.map_rect.collidepoint(position):
            return
        x = (position[0] - MAP_LEFT) // TILE_SIZE
        y = (position[1] - MAP_TOP) // TILE_SIZE
        success, message = self.city.place(self.selected_tool, x, y)
        self.message = message
        self.message_timer = 2.4

    def _advance_simulation(self, dt: float) -> None:
        if self.paused:
            return
        intervals = {1: 0.85, 2: 0.42, 3: 0.18}
        self.elapsed += dt
        while self.elapsed >= intervals[self.speed]:
            self.elapsed -= intervals[self.speed]
            self.city.step()
        self.message_timer = max(0, self.message_timer - dt)

    def _save(self) -> None:
        path = save_city(self.city)
        self._notify(f"City saved to {path}")

    def _load(self) -> None:
        path: Path = default_save_path()
        try:
            self.city = load_city(path)
            self._notify(f"Loaded {path.name}")
        except FileNotFoundError:
            self._notify("No saved city yet. Use Save city first.")
        except (ValueError, KeyError, TypeError) as error:
            self._notify(f"Could not load city: {error}")

    def _notify(self, message: str) -> None:
        self.message = message
        self.message_timer = 4.0

    def _draw(self) -> None:
        self.screen.fill(PAPER)
        self._draw_header()
        self._draw_map()
        self._draw_sidebar()
        pygame.display.flip()

    def _draw_header(self) -> None:
        pygame.draw.rect(self.screen, (36, 76, 57), (0, 0, WINDOW_WIDTH, 92))
        self._text("MY SIMCITY", (24, 16), self.title_font, (242, 242, 215))
        self._text(
            "A Python city-builder inspired by the open Micropolis simulation",
            (25, 55),
            self.small_font,
            (198, 218, 183),
        )
        status = "PAUSED" if self.paused else f"RUNNING  ·  SPEED {self.speed}"
        self._text(status, (WINDOW_WIDTH - 230, 29), self.font, HIGHLIGHT)

    def _draw_map(self) -> None:
        pygame.draw.rect(self.screen, INK, self.map_rect.inflate(4, 4), border_radius=3)
        for y, row in enumerate(self.city.tiles):
            for x, tile in enumerate(row):
                rect = pygame.Rect(
                    MAP_LEFT + x * TILE_SIZE,
                    MAP_TOP + y * TILE_SIZE,
                    TILE_SIZE,
                    TILE_SIZE,
                )
                self._draw_tile(rect, tile.kind, tile.population, tile.powered)
        pygame.draw.rect(self.screen, (23, 57, 48), self.map_rect, 2)

    def _draw_tile(
        self, rect: pygame.Rect, kind: TileKind, population: int, powered: bool
    ) -> None:
        color = TILE_COLORS[kind]
        pygame.draw.rect(self.screen, color, rect)
        if kind == TileKind.WATER:
            pygame.draw.line(self.screen, (133, 193, 214), rect.topleft, rect.bottomright, 1)
        elif kind == TileKind.TREE:
            pygame.draw.circle(self.screen, (31, 82, 54), rect.center, 6)
            pygame.draw.rect(self.screen, (99, 73, 49), (rect.centerx - 1, rect.centery + 2, 3, 5))
        elif kind == TileKind.ROAD:
            pygame.draw.line(self.screen, (191, 183, 142), (rect.left, rect.centery), (rect.right, rect.centery), 1)
        elif kind == TileKind.WIRE:
            pygame.draw.line(self.screen, (93, 79, 45), (rect.left + 2, rect.centery), (rect.right - 2, rect.centery), 2)
            pygame.draw.circle(self.screen, (249, 218, 101), rect.center, 2)
        elif kind == TileKind.PARK:
            pygame.draw.circle(self.screen, (35, 101, 55), rect.center, 5)
        elif kind in ZONE_KINDS:
            border = (40, 78, 51) if kind == TileKind.RESIDENTIAL else (45, 70, 91)
            pygame.draw.rect(self.screen, border, rect, 1)
            if population:
                height = min(7, population)
                pygame.draw.rect(
                    self.screen,
                    (245, 240, 198) if powered else (184, 87, 72),
                    (rect.left + 5, rect.bottom - height - 2, 7, height),
                )
        elif kind == TileKind.COAL:
            pygame.draw.rect(self.screen, (64, 59, 54), rect.inflate(-5, -5), border_radius=2)
            if powered:
                pygame.draw.circle(self.screen, HIGHLIGHT, rect.center, 2)

    def _draw_sidebar(self) -> None:
        panel = pygame.Rect(PANEL_LEFT, MAP_TOP, 316, 622)
        pygame.draw.rect(self.screen, PANEL, panel, border_radius=5)
        pygame.draw.rect(self.screen, LINE, panel, 1, border_radius=5)
        self._text("CITY STATUS", (PANEL_LEFT + 18, 132), self.font, INK)
        self._draw_stat("DATE", f"{self._month_name()} {self.city.year}", 164)
        self._draw_stat("TREASURY", f"${self.city.funds:,.0f}", 196, GREEN)
        self._draw_stat("POPULATION", f"{self.city.population:,}", 228)
        self._draw_stat("TAX RATE", f"{self.city.tax_rate}%", 260)
        self._text("TOOLS", (PANEL_LEFT + 18, 305), self.font, INK)

        mouse = pygame.mouse.get_pos()
        for button in self.buttons:
            hovered = button.rect.collidepoint(mouse)
            active = button.tool == self.selected_tool
            fill = (63, 117, 75) if active else ((232, 237, 214) if hovered else (240, 240, 224))
            text = (255, 255, 238) if active else INK
            pygame.draw.rect(self.screen, fill, button.rect, border_radius=4)
            pygame.draw.rect(self.screen, LINE if not active else fill, button.rect, 1, border_radius=4)
            label = button.label
            if button.action == "tax_down":
                label = "Tax  -"
            elif button.action == "tax_up":
                label = "Tax  +"
            self._text(label, (button.rect.x + 9, button.rect.y + 10), self.small_font, text)

        speed_label = "Paused" if self.paused else f"Speed {self.speed}"
        self._text(speed_label, (PANEL_LEFT + 18, 625), self.font, INK)
        self._text("Space: pause   1-3: speed", (PANEL_LEFT + 18, 650), self.small_font, MUTED)
        self._text("Ctrl+S save   Ctrl+L load", (PANEL_LEFT + 18, 672), self.small_font, MUTED)
        self._text("Population grows with roads + power.", (PANEL_LEFT + 18, 704), self.small_font, MUTED)

        footer = self.message if self.message_timer > 0 else "Click a tool, then build on the map."
        self._text(footer[:48], (MAP_LEFT, 720), self.small_font, INK)
        self._text("ESC: quit", (WINDOW_WIDTH - 91, 785), self.small_font, MUTED)

    def _draw_stat(self, label: str, value: str, y: int, color: tuple[int, int, int] = INK) -> None:
        self._text(label, (PANEL_LEFT + 18, y), self.small_font, MUTED)
        rendered = self.font.render(value, True, color)
        self.screen.blit(rendered, (PANEL_LEFT + 132, y - 2))

    def _text(
        self,
        value: str,
        position: tuple[int, int],
        font: pygame.font.Font,
        color: tuple[int, int, int],
    ) -> None:
        self.screen.blit(font.render(value, True, color), position)

    def _month_name(self) -> str:
        return (
            "Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
        )[self.city.month - 1]


def main() -> None:
    CityGame().run()