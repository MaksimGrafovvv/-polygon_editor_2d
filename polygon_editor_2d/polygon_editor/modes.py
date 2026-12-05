from __future__ import annotations

import pygame
from .geometry import Curve


class Mode:
    name = "Режим"

    def handle_event(self, app, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.on_mouse_down(app, event)
        elif event.type == pygame.MOUSEMOTION:
            self.on_mouse_motion(app, event)
        elif event.type == pygame.MOUSEBUTTONUP:
            self.on_mouse_up(app, event)

    def on_mouse_down(self, app, event) -> None:
        pass

    def on_mouse_motion(self, app, event) -> None:
        pass

    def on_mouse_up(self, app, event) -> None:
        pass


class ModeNav(Mode):
    name = "Навигация"

    def __init__(self) -> None:
        self.dragging = False
        self.last_pos = (0, 0)

    def on_mouse_down(self, app, event) -> None:
        if event.button in (1, 2):
            self.dragging = True
            self.last_pos = event.pos

    def on_mouse_motion(self, app, event) -> None:
        if self.dragging:
            dx, dy = event.pos[0] - self.last_pos[0], event.pos[1] - self.last_pos[1]
            app.viewport.pan(dx, dy)
            self.last_pos = event.pos

    def on_mouse_up(self, app, event) -> None:
        if event.button in (1, 2):
            self.dragging = False


class ModeSelMove(Mode):
    name = "Перемещение"

    def __init__(self) -> None:
        self.drag_kind: str | None = None
        self.target_curve: Curve | None = None
        self.vertex_indices: tuple[int, ...] = ()
        self.start_world = (0.0, 0.0)
        self.original_positions: list[tuple[float, float]] = []

    def on_mouse_down(self, app, event) -> None:
        if event.button != 1:
            return
        self.drag_kind = None
        self.target_curve = None
        intent_name = app.intent.name
        ctrl = bool(pygame.key.get_mods() & pygame.KMOD_CTRL)

        if intent_name == "Вершины":
            hit = app.scene.hit_test_vertex(event.pos, app.viewport)
            if hit is None:
                if not ctrl:
                    app.scene.clear_selection()
                return
            curve, vertex_index, _ = hit
            if not ctrl:
                app.scene.clear_selection()
            curve.is_selected = True
            curve.vertices[vertex_index].is_selected = True
            self.drag_kind = "vertex"
            self.target_curve = curve
            self.vertex_indices = (vertex_index,)
        elif intent_name == "Рёбра":
            hit = app.scene.hit_test_edge(event.pos, app.viewport)
            if hit is None:
                if not ctrl:
                    app.scene.clear_selection()
                return
            curve, edge_index, _ = hit
            if not ctrl:
                app.scene.clear_selection()
            curve.is_selected = True
            self.drag_kind = "edge"
            self.target_curve = curve
            self.vertex_indices = curve.segments()[edge_index]
        else:
            curve = app.scene.hit_test_curve(event.pos, app.viewport)
            if curve is None:
                if not ctrl:
                    app.scene.clear_selection()
                return
            if ctrl and curve.is_selected:
                curve.is_selected = False
                return
            if not ctrl:
                app.scene.clear_selection()
            curve.is_selected = True
            self.drag_kind = "curve"
            self.target_curve = curve
            self.vertex_indices = tuple(range(len(curve.vertices)))

        if self.target_curve is not None:
            self.start_world = app.viewport.screen_to_world(*event.pos)
            self.original_positions = [
                (self.target_curve.vertices[index].x,
                 self.target_curve.vertices[index].y)
                for index in self.vertex_indices
            ]

    def on_mouse_motion(self, app, event) -> None:
        if self.drag_kind is None or self.target_curve is None:
            return
        current_world = app.viewport.screen_to_world(*event.pos)
        dx = current_world[0] - self.start_world[0]
        dy = current_world[1] - self.start_world[1]
        for index, (original_x, original_y) in zip(self.vertex_indices, self.original_positions):
            target = (original_x + dx, original_y + dy)
            if app.snap_enabled:
                target = app.viewport.snap(target, app.grid_step)
            self.target_curve.vertices[index].x = target[0]
            self.target_curve.vertices[index].y = target[1]

    def on_mouse_up(self, app, event) -> None:
        if event.button == 1:
            self.drag_kind = None
            self.target_curve = None
            self.vertex_indices = ()
            self.original_positions = []


class ModeCreate(Mode):
    name = "Создание"

    def on_mouse_down(self, app, event) -> None:
        if event.button == 3:
            app.finish_drawing(close=False)
            return
        if event.button != 1:
            return
        world = app.viewport.screen_to_world(*event.pos)
        if app.snap_enabled:
            world = app.viewport.snap(world, app.grid_step)

        current = app.drawing_curve
        if current is None:
            current = Curve()
            app.drawing_curve = current
        elif len(current.vertices) >= 3:
            first = current.vertices[0]
            first_screen = app.viewport.world_to_screen(first.x, first.y)
            if pygame.Vector2(first_screen).distance_to(event.pos) <= 11:
                app.finish_drawing(close=True)
                return
        current.add_vertex(*world)

    def on_mouse_motion(self, app, event) -> None:
        pass

    def on_mouse_up(self, app, event) -> None:
        pass


class ModeDel(Mode):
    name = "Удаление"

    def on_mouse_down(self, app, event) -> None:
        if event.button != 1:
            return
        if app.intent.name == "Вершины":
            hit = app.scene.hit_test_vertex(event.pos, app.viewport)
            if hit is None:
                return
            curve, index, _ = hit
            del curve.vertices[index]
            if not curve.vertices:
                app.scene.remove_curve(curve)
            elif len(curve.vertices) < 3:
                curve.is_closed = False
        elif app.intent.name == "Рёбра":
            hit = app.scene.hit_test_edge(event.pos, app.viewport)
            if hit is not None:
                curve, edge_index, _ = hit
                app.scene.delete_edge(curve, edge_index)
        else:
            curve = app.scene.hit_test_curve(event.pos, app.viewport)
            if curve is not None:
                app.scene.remove_curve(curve)


class ModeSelect(Mode):
    name = "Выделение"

    def __init__(self) -> None:
        self.drag_start: tuple[int, int] | None = None
        self.drag_current: tuple[int, int] | None = None
        self.additive = False

    def on_mouse_down(self, app, event) -> None:
        if event.button != 1:
            return
        self.additive = bool(pygame.key.get_mods() & pygame.KMOD_CTRL)
        self.drag_start = event.pos
        self.drag_current = event.pos
        if not self.additive:
            app.scene.clear_selection()

        if app.intent.name == "Вершины":
            hit = app.scene.hit_test_vertex(event.pos, app.viewport)
            if hit is not None:
                curve, index, _ = hit
                vertex = curve.vertices[index]
                vertex.is_selected = not vertex.is_selected if self.additive else True
                curve.is_selected = any(item.is_selected for item in curve.vertices)
                self.drag_start = None
                return
        elif app.intent.name == "Рёбра":
            hit = app.scene.hit_test_edge(event.pos, app.viewport)
            if hit is not None:
                curve, _, _ = hit
                curve.is_selected = not curve.is_selected if self.additive else True
                self.drag_start = None
                return
        else:
            curve = app.scene.hit_test_curve(event.pos, app.viewport)
            if curve is not None:
                curve.is_selected = not curve.is_selected if self.additive else True
                self.drag_start = None
                return

    def on_mouse_motion(self, app, event) -> None:
        if self.drag_start is not None:
            self.drag_current = event.pos
            selection_rect = pygame.Rect(self.drag_start, self.drag_current)
            selection_rect.normalize()
            app.selection_rect = selection_rect

    def on_mouse_up(self, app, event) -> None:
        if event.button != 1 or self.drag_start is None:
            app.selection_rect = None
            self.drag_start = None
            self.drag_current = None
            return
        rect = pygame.Rect(self.drag_start, event.pos)
        rect.normalize()
        if rect.width >= 4 or rect.height >= 4:
            for curve in app.scene.curves:
                if app.intent.name == "Вершины":
                    for vertex in curve.vertices:
                        sx, sy = app.viewport.world_to_screen(vertex.x, vertex.y)
                        if rect.collidepoint(sx, sy):
                            vertex.is_selected = True
                    curve.is_selected = any(vertex.is_selected for vertex in curve.vertices)
                else:
                    points = [app.viewport.world_to_screen(v.x, v.y) for v in curve.vertices]
                    contains_vertex = any(rect.collidepoint(point) for point in points)
                    intersects_edge = any(
                        rect.clipline(points[start_index], points[end_index])
                        for start_index, end_index in curve.segments()
                    )
                    if contains_vertex or intersects_edge:
                        curve.is_selected = True
        app.selection_rect = None
        self.drag_start = None
        self.drag_current = None


class ModeProps(Mode):
    name = "Свойства"

    def on_mouse_down(self, app, event) -> None:
        if event.button != 3:
            return
        vertex_hit = app.scene.hit_test_vertex(event.pos, app.viewport)
        if vertex_hit is not None and app.intent.name == "Вершины":
            curve, index, _ = vertex_hit
            app.edit_vertex_properties(curve, index)
            return
        curve = app.scene.hit_test_curve(event.pos, app.viewport)
        if curve is not None:
            app.edit_curve_properties(curve)
