from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import pygame

from polygon_editor.dialogs import DialogService
from polygon_editor.geometry import Curve, Scene, Vertex
from polygon_editor.intents import Intent, IntentEdges, IntentObjs, IntentVerts
from polygon_editor.modes import (
    Mode, ModeCreate, ModeDel, ModeNav, ModeProps, ModeSelect, ModeSelMove,
)
from polygon_editor.tools import (
    Tool, ToolFreeDraw, ToolRotate, ToolScale, ToolSimplify,
    ToolSmooth, ToolStd, ToolSubdivide,
)
from polygon_editor.viewport import Viewport


mode = ModeNav()
intent = IntentVerts()
tool = ToolStd()


WINDOW_SIZE = (1280, 820)
HEADER_HEIGHT = 44
MODE_BAR_HEIGHT = 40
TOOL_BAR_HEIGHT = 40
TOP_UI_HEIGHT = HEADER_HEIGHT + MODE_BAR_HEIGHT + TOOL_BAR_HEIGHT
FOOTER_HEIGHT = 28
GRID_STEP_METERS = 1.0


class EditorApp:

    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Polygon2D")
        self.screen = pygame.display.set_mode(WINDOW_SIZE, pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.running = True
        self.dialogs = DialogService()

        self.font_path = pygame.font.match_font(
            ["SF Pro Display", "SF Pro Text", "Segoe UI", "Arial", "Liberation Sans"]
        )
        self.font_cache: dict[int, pygame.font.Font] = {}

        self.scene = Scene()
        self.canvas_rect = self._make_canvas_rect(self.screen.get_size())
        self.viewport = Viewport(self.canvas_rect)
        self.grid_step = GRID_STEP_METERS
        self.snap_enabled = False
        self.drawing_curve: Curve | None = None
        self.selection_rect: pygame.Rect | None = None
        self.mouse_pos = (0, 0)
        self.status_message = "Готово"
        self.mode = mode
        self.intent = intent
        self.tool = tool

        self.background_surface: pygame.Surface | None = None
        self.background_path: str | None = None
        self.background_scale = 1.0
        self.ui_buttons: list[tuple[pygame.Rect, str, str]] = []

    @staticmethod
    def _make_canvas_rect(size: tuple[int, int]) -> pygame.Rect:
        width, height = size
        return pygame.Rect(
            0,
            TOP_UI_HEIGHT,
            max(1, width),
            max(1, height - TOP_UI_HEIGHT - FOOTER_HEIGHT),
        )

    def font(self, size: int) -> pygame.font.Font:
        if size not in self.font_cache:
            self.font_cache[size] = pygame.font.Font(self.font_path, size)
        return self.font_cache[size]

    def set_mode(self, new_mode: Mode) -> None:
        global mode
        if self.drawing_curve is not None:
            self.finish_drawing(close=False)
        mode = new_mode
        self.mode = new_mode
        self.status_message = f"Режим: {new_mode.name}"

    def set_intent(self, new_intent: Intent) -> None:
        global intent
        intent = new_intent
        self.intent = new_intent
        self.status_message = f"Интент: {new_intent.name}"

    def set_tool(self, new_tool: Tool) -> None:
        global tool
        if isinstance(self.tool, ToolFreeDraw):
            self.tool.cancel()
        tool = new_tool
        self.tool = new_tool
        self.status_message = f"Инструмент: {new_tool.name}"

    def finish_drawing(self, close: bool = False) -> None:
        if self.drawing_curve is None:
            return
        curve = self.drawing_curve
        self.drawing_curve = None
        if close and len(curve.vertices) >= 3:
            curve.is_closed = True
        if len(curve.vertices) >= 2:
            self.scene.clear_selection()
            curve.is_selected = True
            self.scene.add_curve(curve)
            self.status_message = "Фигура добавлена" if curve.is_closed else "Линия добавлена"
        else:
            self.status_message = "Недостаточно вершин: нужно минимум две"

    def cancel_drawing(self) -> None:
        self.drawing_curve = None
        if isinstance(self.tool, ToolFreeDraw):
            self.tool.cancel()
        self.status_message = "Создание отменено"

    def save_scene(self) -> None:
        path = self.dialogs.save_json()
        if not path:
            return
        background_data = {
            "path": self.background_path,
            "scale": self.background_scale,
        }
        data = self.scene.to_dict(
            view=self.viewport.to_dict(),
            background=background_data,
        )
        data["settings"] = {
            "grid_step": self.grid_step,
            "snap_enabled": self.snap_enabled,
        }
        try:
            with open(path, "w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, indent=2)
            self.status_message = f"Сцена сохранена: {Path(path).name}"
        except (OSError, TypeError, ValueError) as error:
            self.dialogs.show_error("Ошибка сохранения", str(error))

    def load_scene(self) -> None:
        path = self.dialogs.open_json()
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as file:
                data = json.load(file)
            new_scene = Scene.from_dict(data)
            self.scene = new_scene
            self.drawing_curve = None
            self.viewport.load_dict(data.get("view", {}))
            settings = data.get("settings", {})
            self.grid_step = max(0.001, float(settings.get("grid_step", 1.0)))
            self.snap_enabled = bool(settings.get("snap_enabled", False))
            background = data.get("background", {})
            image_path = background.get("path") if isinstance(background, dict) else None
            self.background_scale = float(background.get("scale", 1.0)) if isinstance(background, dict) else 1.0
            self._set_background(image_path, show_error=False)
            self.status_message = f"Сцена загружена: {Path(path).name}"
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            self.dialogs.show_error("Ошибка загрузки", f"Не удалось загрузить сцену.\n{error}")

    def choose_background(self) -> None:
        path = self.dialogs.open_image()
        if not path:
            return
        scale = self.dialogs.ask_background_scale(self.background_scale)
        if scale is None:
            return
        self.background_scale = float(scale)
        self._set_background(path, show_error=True)

    def _set_background(self, path: str | None, show_error: bool) -> None:
        if not path:
            self.background_surface = None
            self.background_path = None
            return
        if not os.path.isfile(path):
            self.background_surface = None
            self.background_path = None
            if show_error:
                self.dialogs.show_error("подложка не найдена", f"Файл не существует:\n{path}")
            return
        try:
            image = pygame.image.load(path).convert_alpha()
            image.set_alpha(128)  # 50% transparency.
            self.background_surface = image
            self.background_path = path
            self.status_message = f"Подложка загружена: {Path(path).name}"
        except (pygame.error, OSError) as error:
            self.background_surface = None
            self.background_path = None
            if show_error:
                self.dialogs.show_error("Ошибка изображения", str(error))

    def edit_curve_properties(self, curve: Curve) -> None:
        value = self.dialogs.ask_text(
            "Свойства кривой", "Пользовательский текст:", curve.user_text
        )
        if value is not None:
            curve.user_text = value
            self.status_message = "свойства кривой обновлены"

    def edit_vertex_properties(self, curve: Curve, index: int) -> None:
        vertex = curve.vertices[index]
        value = self.dialogs.ask_text(
            "Свойства вершины", "пользовательский текст:", vertex.user_text
        )
        if value is not None:
            vertex.user_text = value
            self.status_message = "Свойства вершины обновлены"

    def edit_selected_vertex_coordinates(self) -> None:
        selected = self.scene.selected_vertices()
        if not selected:
            self.status_message = "сначала выделите вершину (интент «Вершины»)"
            return
        _, _, vertex = selected[0]
        value = self.dialogs.ask_text(
            "Координаты вершины",
            "Введите координаты в метрах в формате: X, Y",
            f"{vertex.x:g}, {vertex.y:g}",
        )
        if value is None:
            return
        try:
            if ";" in value:
                parts = value.split(";")
            else:
                parts = value.split(",")
            if len(parts) != 2:
                raise ValueError("Введите координаты в формате X, Y (пример: 1.5, 2.0).")
            vertex.x = float(parts[0].strip().replace(",", "."))
            vertex.y = float(parts[1].strip().replace(",", "."))
            self.status_message = "Координаты вершины обновлены"
        except ValueError as error:
            self.dialogs.show_error("Некорректные координаты", str(error))

    def delete_selection(self) -> None:
        if self.intent.name == "Вершины":
            selected = self.scene.selected_vertices()
            grouped: dict[int, tuple[Curve, list[int]]] = {}
            for curve, index, _ in selected:
                key = id(curve)
                if key not in grouped:
                    grouped[key] = (curve, [])
                grouped[key][1].append(index)
            for curve, indices in grouped.values():
                for index in sorted(indices, reverse=True):
                    if 0 <= index < len(curve.vertices):
                        del curve.vertices[index]
                if not curve.vertices:
                    self.scene.remove_curve(curve)
                elif len(curve.vertices) < 3:
                    curve.is_closed = False
        else:
            for curve in self.scene.selected_curves()[:]:
                self.scene.remove_curve(curve)
        self.status_message = "Выделенные элементы удалены"

    def _handle_ui_click(self, position: tuple[int, int]) -> bool:
        for rect, action, value in reversed(self.ui_buttons):
            if rect.collidepoint(position):
                self._activate_button(action, value)
                return True
        return False

    def _activate_button(self, action: str, value: str) -> None:
        if action == "save":
            self.save_scene()
        elif action == "load":
            self.load_scene()
        elif action == "background":
            self.choose_background()
        elif action == "snap":
            self.snap_enabled = not self.snap_enabled
            self.status_message = "Привязка к сетке включена" if self.snap_enabled else "Привязка к сетке выключена"
        elif action == "mode":
            modes = {
                "nav": ModeNav,
                "move": ModeSelMove,
                "create": ModeCreate,
                "delete": ModeDel,
                "select": ModeSelect,
                "props": ModeProps,
            }
            self.set_mode(modes[value]())
        elif action == "intent":
            intents = {"verts": IntentVerts, "edges": IntentEdges, "objs": IntentObjs}
            self.set_intent(intents[value]())
        elif action == "tool":
            tools = {
                "std": ToolStd,
                "free": ToolFreeDraw,
                "scale": ToolScale,
                "rotate": ToolRotate,
                "subdivide": ToolSubdivide,
                "smooth": ToolSmooth,
                "simplify": ToolSimplify,
            }
            self.set_tool(tools[value]())
        elif action == "finish":
            self.finish_drawing(close=False)

    def _draw_button(self, text: str, x: int, y: int, width: int,
                     height: int, action: str, value: str,
                     active: bool = False) -> None:
        rect = pygame.Rect(x, y, width, height)
        fill = (225, 235, 248) if active else (247, 248, 250)
        border = (66, 116, 175) if active else (205, 210, 218)
        pygame.draw.rect(self.screen, fill, rect, border_radius=6)
        pygame.draw.rect(self.screen, border, rect, width=1, border_radius=6)
        label = self.font(14).render(text, True, (38, 45, 54))
        self.screen.blit(label, label.get_rect(center=rect.center))
        self.ui_buttons.append((rect, action, value))

    def draw_ui(self) -> None:
        width, height = self.screen.get_size()
        self.ui_buttons.clear()
        self.screen.fill((242, 244, 247))

        pygame.draw.rect(self.screen, (255, 255, 255), (0, 0, width, HEADER_HEIGHT))
        pygame.draw.line(self.screen, (220, 224, 230), (0, HEADER_HEIGHT - 1),
                         (width, HEADER_HEIGHT - 1), 1)
        title = self.font(20).render("Polygon2D", True, (32, 39, 49))
        self.screen.blit(title, (16, 10))

        header_buttons = [
            ("Подложка  Z", "background", ""),
            ("Открыть  L", "load", ""),
            ("Сохранить  S", "save", ""),
            (("Снэп: вкл" if self.snap_enabled else "Снэп: выкл"), "snap", ""),
        ]
        button_width = 112
        x = width - 12 - button_width
        for text, action, value in reversed(header_buttons):
            self._draw_button(text, x, 6, button_width, 32, action, value,
                              active=(action == "snap" and self.snap_enabled))
            x -= button_width + 7

        mode_y = HEADER_HEIGHT
        pygame.draw.rect(self.screen, (248, 249, 251),
                         (0, mode_y, width, MODE_BAR_HEIGHT))
        pygame.draw.line(self.screen, (226, 229, 234), (0, mode_y + MODE_BAR_HEIGHT - 1),
                         (width, mode_y + MODE_BAR_HEIGHT - 1), 1)
        mode_options = [
            ("Навигация", "nav", ModeNav),
            ("Перемещение", "move", ModeSelMove),
            ("Создание", "create", ModeCreate),
            ("Удаление", "delete", ModeDel),
            ("Выделение", "select", ModeSelect),
            ("Свойства", "props", ModeProps),
        ]
        x = 12
        for label, key, mode_class in mode_options:
            active = isinstance(self.mode, mode_class)
            button_width = 112 if key != "move" else 128
            self._draw_button(label, x, mode_y + 5, button_width, 30,
                              "mode", key, active)
            x += button_width + 6
        self._draw_button("Завершить контур", x + 7, mode_y + 5, 136, 30,
                          "finish", "", active=False)

        tool_y = HEADER_HEIGHT + MODE_BAR_HEIGHT
        pygame.draw.rect(self.screen, (244, 246, 249),
                         (0, tool_y, width, TOOL_BAR_HEIGHT))
        pygame.draw.line(self.screen, (226, 229, 234), (0, tool_y + TOOL_BAR_HEIGHT - 1),
                         (width, tool_y + TOOL_BAR_HEIGHT - 1), 1)
        tool_options = [
            ("Стандарт", "std", ToolStd, 94),
            ("Свободно", "free", ToolFreeDraw, 100),
            ("Масштаб", "scale", ToolScale, 90),
            ("Поворот", "rotate", ToolRotate, 90),
            ("Разбиение", "subdivide", ToolSubdivide, 98),
            ("Сглаживание", "smooth", ToolSmooth, 108),
            ("Упрощение", "simplify", ToolSimplify, 108),
        ]
        x = 12
        for label, key, tool_class, button_width in tool_options:
            self._draw_button(label, x, tool_y + 5, button_width, 30,
                              "tool", key, isinstance(self.tool, tool_class))
            x += button_width + 5

        intent_options = [
            ("Вершины  1", "verts", IntentVerts),
            ("Рёбра  2", "edges", IntentEdges),
            ("Объекты  3", "objs", IntentObjs),
        ]
        right_x = width - 12 - (3 * 112 + 2 * 6)
        for label, key, intent_class in intent_options:
            self._draw_button(label, right_x, tool_y + 5, 112, 30,
                              "intent", key, isinstance(self.intent, intent_class))
            right_x += 118

    def draw_background(self) -> None:
        if self.background_surface is None:
            return
        origin = self.viewport.world_to_screen(0.0, 0.0)
        scale_factor = self.background_scale * self.viewport.pixels_per_meter / 100.0
        width = max(1, round(self.background_surface.get_width() * scale_factor))
        height = max(1, round(self.background_surface.get_height() * scale_factor))
        if width > 12000 or height > 12000:
            return
        image = pygame.transform.smoothscale(self.background_surface, (width, height))
        destination = image.get_rect(center=origin)
        self.screen.blit(image, destination)

    def draw_grid_and_axes(self) -> None:
        left, top, right, bottom = self.viewport.visible_world_bounds()
        scale = self.viewport.pixels_per_meter
        stride = max(1, math.ceil(18.0 / scale / self.grid_step))
        visible_step = self.grid_step * stride
        first_x = math.floor(left / visible_step) * visible_step
        last_x = math.ceil(right / visible_step) * visible_step
        first_y = math.floor(top / visible_step) * visible_step
        last_y = math.ceil(bottom / visible_step) * visible_step
        grid_color = (226, 229, 233)

        x_value = first_x
        while x_value <= last_x:
            sx, _ = self.viewport.world_to_screen(x_value, 0.0)
            pygame.draw.line(self.screen, grid_color,
                             (sx, self.canvas_rect.top), (sx, self.canvas_rect.bottom), 1)
            x_value += visible_step
        y_value = first_y
        while y_value <= last_y:
            _, sy = self.viewport.world_to_screen(0.0, y_value)
            pygame.draw.line(self.screen, grid_color,
                             (self.canvas_rect.left, sy), (self.canvas_rect.right, sy), 1)
            y_value += visible_step

        origin_x, origin_y = self.viewport.world_to_screen(0.0, 0.0)
        if self.canvas_rect.top <= origin_y <= self.canvas_rect.bottom:
            pygame.draw.line(self.screen, (210, 66, 66),
                             (self.canvas_rect.left, origin_y),
                             (self.canvas_rect.right, origin_y), 2)
            pygame.draw.polygon(self.screen, (210, 66, 66), [
                (self.canvas_rect.right - 1, origin_y),
                (self.canvas_rect.right - 10, origin_y - 4),
                (self.canvas_rect.right - 10, origin_y + 4),
            ])
        if self.canvas_rect.left <= origin_x <= self.canvas_rect.right:
            pygame.draw.line(self.screen, (55, 150, 93),
                             (origin_x, self.canvas_rect.top),
                             (origin_x, self.canvas_rect.bottom), 2)
            pygame.draw.polygon(self.screen, (55, 150, 93), [
                (origin_x, self.canvas_rect.bottom - 1),
                (origin_x - 4, self.canvas_rect.bottom - 10),
                (origin_x + 4, self.canvas_rect.bottom - 10),
            ])
        if self.canvas_rect.collidepoint(origin_x, origin_y):
            pygame.draw.circle(self.screen, (55, 60, 68), (origin_x, origin_y), 3)

        scale_label = self.font(13).render(
            f"1 м = {self.viewport.pixels_per_meter:.1f} px    Сетка: {visible_step:g} м",
            True, (80, 88, 98),
        )
        self.screen.blit(scale_label, (self.canvas_rect.left + 12, self.canvas_rect.top + 10))

    def update_highlight(self) -> None:
        for curve in self.scene.curves:
            curve.is_highlighted = False
            for vertex in curve.vertices:
                vertex.is_highlighted = False
        if not self.canvas_rect.collidepoint(self.mouse_pos):
            return
        if self.intent.name == "Вершины":
            hit = self.scene.hit_test_vertex(self.mouse_pos, self.viewport, radius=12)
            if hit:
                curve, index, _ = hit
                curve.is_highlighted = True
                curve.vertices[index].is_highlighted = True
        elif self.intent.name == "Рёбра":
            hit = self.scene.hit_test_edge(self.mouse_pos, self.viewport, radius=10)
            if hit:
                hit[0].is_highlighted = True
        else:
            curve = self.scene.hit_test_curve(self.mouse_pos, self.viewport, radius=10)
            if curve:
                curve.is_highlighted = True

    def draw_curve(self, curve: Curve, preview: bool = False) -> None:
        points = [self.viewport.world_to_screen(vertex.x, vertex.y)
                  for vertex in curve.vertices]
        if len(points) >= 2:
            # A selected curve gets a clear outer highlight.  The darker inner
            # stroke keeps the geometry readable against the light grid.
            if curve.is_selected and not preview:
                pygame.draw.lines(
                    self.screen, (133, 190, 245), curve.is_closed, points, 9
                )
                line_color = (35, 91, 166)
                line_width = 3
            elif curve.is_highlighted:
                line_color = (25, 143, 165)
                line_width = 3
            else:
                line_color = (35, 91, 166)
                line_width = 2
            pygame.draw.lines(self.screen, line_color, curve.is_closed, points, line_width)

        for vertex, point in zip(curve.vertices, points):
            if curve.is_selected and not preview:
                pygame.draw.circle(self.screen, (255, 255, 255), point, 9)
                pygame.draw.circle(self.screen, (76, 139, 218), point, 8, width=2)
            color = (238, 145, 45) if vertex.is_selected else (224, 40, 40)
            if vertex.is_highlighted and not vertex.is_selected:
                color = (20, 160, 170)
            radius = 5 if vertex.is_selected or vertex.is_highlighted else 4
            pygame.draw.circle(self.screen, (255, 255, 255), point, radius + 2)
            pygame.draw.circle(self.screen, color, point, radius)
            if vertex.user_text:
                label = self.font(11).render(vertex.user_text, True, (75, 78, 84))
                self.screen.blit(label, (point[0] + 8, point[1] + 5))
        if curve.user_text and points:
            center = curve.centroid()
            label_pos = self.viewport.world_to_screen(*center)
            label = self.font(13).render(curve.user_text, True, (55, 62, 72))
            self.screen.blit(label, (label_pos[0] + 8, label_pos[1] - 18))

    def draw_canvas(self) -> None:
        self.canvas_rect = self._make_canvas_rect(self.screen.get_size())
        self.viewport.set_canvas_rect(self.canvas_rect)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(self.canvas_rect)
        pygame.draw.rect(self.screen, (255, 255, 255), self.canvas_rect)
        self.draw_background()
        self.draw_grid_and_axes()
        self.update_highlight()
        for curve in self.scene.curves:
            self.draw_curve(curve)

        if self.drawing_curve is not None:
            preview = Curve(vertices=self.drawing_curve.vertices)
            self.draw_curve(preview, preview=True)
            if preview.vertices:
                mouse_world = self.viewport.screen_to_world(*self.mouse_pos)
                if self.snap_enabled:
                    mouse_world = self.viewport.snap(mouse_world, self.grid_step)
                last = preview.vertices[-1]
                start_px = self.viewport.world_to_screen(last.x, last.y)
                end_px = self.viewport.world_to_screen(*mouse_world)
                pygame.draw.line(self.screen, (110, 125, 145), start_px, end_px, 1)

        if isinstance(self.tool, ToolFreeDraw) and self.tool.active_curve is not None:
            self.draw_curve(self.tool.active_curve)

        if self.selection_rect is not None:
            pygame.draw.rect(self.screen, (56, 125, 202), self.selection_rect,
                             width=1, border_radius=2)
            overlay = pygame.Surface(self.selection_rect.size, pygame.SRCALPHA)
            overlay.fill((56, 125, 202, 25))
            self.screen.blit(overlay, self.selection_rect.topleft)
            pygame.draw.rect(self.screen, (56, 125, 202), self.selection_rect,
                             width=1, border_radius=2)

        if self.snap_enabled and self.canvas_rect.collidepoint(self.mouse_pos):
            world = self.viewport.screen_to_world(*self.mouse_pos)
            snapped = self.viewport.snap(world, self.grid_step)
            snapped_screen = self.viewport.world_to_screen(*snapped)
            pygame.draw.circle(self.screen, (75, 110, 160), snapped_screen, 6, 1)
        self.screen.set_clip(previous_clip)

    def draw_footer(self) -> None:
        width, height = self.screen.get_size()
        y = height - FOOTER_HEIGHT
        pygame.draw.rect(self.screen, (248, 249, 251), (0, y, width, FOOTER_HEIGHT))
        pygame.draw.line(self.screen, (220, 224, 230), (0, y), (width, y), 1)
        selected_count = len(self.scene.selected_curves())
        vertex_count = sum(len(curve.vertices) for curve in self.scene.curves)
        summary = (
            f"Фигур: {len(self.scene.curves)}   "
            f"Вершин: {vertex_count}   Выбрано: {selected_count}"
        )
        summary_surface = self.font(12).render(summary, True, (75, 82, 92))
        self.screen.blit(summary_surface, (12, y + 7))

        status = self.status_message
        status_surface = self.font(12).render(status, True, (92, 100, 111))
        available_width = max(40, width - summary_surface.get_width() - 36)
        while status and status_surface.get_width() > available_width:
            status = status[:-2] + "…"
            status_surface = self.font(12).render(status, True, (92, 100, 111))
        self.screen.blit(status_surface,
                         (max(width - status_surface.get_width() - 12,
                              summary_surface.get_width() + 24), y + 7))

    def draw(self) -> None:
        self.draw_ui()
        self.draw_canvas()
        self.draw_footer()
        pygame.display.flip()

    def handle_keydown(self, event: pygame.event.Event) -> None:
        key = event.key
        modifiers = pygame.key.get_mods()
        if key == pygame.K_ESCAPE:
            self.cancel_drawing()
        elif key == pygame.K_RETURN:
            self.finish_drawing(close=False)
        elif key == pygame.K_s:
            self.save_scene()
        elif key == pygame.K_l:
            self.load_scene()
        elif key == pygame.K_z:
            self.choose_background()
        elif key == pygame.K_g:
            self.snap_enabled = not self.snap_enabled
            self.status_message = "Привязка к сетке включена" if self.snap_enabled else "Привязка к сетке выключена"
        elif key == pygame.K_UP:
            self.viewport.zoom(1.1)
        elif key == pygame.K_DOWN:
            self.viewport.zoom(1.0 / 1.1)
        elif key == pygame.K_1:
            self.set_intent(IntentVerts())
        elif key == pygame.K_2:
            self.set_intent(IntentEdges())
        elif key == pygame.K_3:
            self.set_intent(IntentObjs())
        elif key == pygame.K_n:
            self.set_mode(ModeNav())
        elif key == pygame.K_m:
            self.set_mode(ModeSelMove())
        elif key == pygame.K_c:
            self.set_mode(ModeCreate())
        elif key == pygame.K_d:
            self.set_mode(ModeDel())
        elif key == pygame.K_v:
            self.set_mode(ModeSelect())
        elif key == pygame.K_p:
            self.set_mode(ModeProps())
        elif key == pygame.K_e:
            self.edit_selected_vertex_coordinates()
        elif key == pygame.K_DELETE or key == pygame.K_BACKSPACE:
            self.delete_selection()
        elif key == pygame.K_a and modifiers & pygame.KMOD_CTRL:
            for curve in self.scene.curves:
                curve.is_selected = True
        elif key == pygame.K_HOME:
            self.viewport.pan_x = 0.0
            self.viewport.pan_y = 0.0
            self.viewport.pixels_per_meter = 100.0

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.set_mode(event.size, pygame.RESIZABLE)
            self.canvas_rect = self._make_canvas_rect(event.size)
            self.viewport.set_canvas_rect(self.canvas_rect)
            return
        if event.type == pygame.KEYDOWN:
            self.handle_keydown(event)
            return
        if event.type == pygame.MOUSEMOTION:
            self.mouse_pos = event.pos
            # Continue active drags even when the pointer leaves the canvas.
            if self.tool.handle_event(self, event):
                return
            self.mode.handle_event(self, event)
            return
        if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            self.mouse_pos = event.pos
            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.pos[1] < TOP_UI_HEIGHT:
                    self._handle_ui_click(event.pos)
                    return
                if not self.canvas_rect.collidepoint(event.pos):
                    return
            if self.tool.handle_event(self, event):
                return
            self.mode.handle_event(self, event)

    def _sync_display_surface(self) -> None:
        """Refresh the screen reference if a modal dialog resized the window."""
        active_screen = pygame.display.get_surface()
        if active_screen is None:
            return
        if active_screen is not self.screen or active_screen.get_size() != self.screen.get_size():
            self.screen = active_screen
            self.canvas_rect = self._make_canvas_rect(self.screen.get_size())
            self.viewport.set_canvas_rect(self.canvas_rect)

    def run(self) -> None:
        while self.running:
            for event in pygame.event.get():
                self.handle_event(event)
                if self.dialogs.quit_requested:
                    self.running = False
                    break
            if self.running:
                self._sync_display_surface()
                self.draw()
                self.clock.tick(60)
        self.dialogs.close()
        pygame.quit()


def main() -> None:
    try:
        EditorApp().run()
    except Exception as error:
        pygame.quit()
        print(f"Ошибка запуска: {error}", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
