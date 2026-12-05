from __future__ import annotations

import math
import pygame
from .geometry import Curve, Vertex, point_segment_distance


class Tool:
    name = "Стандарт"

    def handle_event(self, app, event: pygame.event.Event) -> bool:
        """Route an event to a specialized hook. Return True if consumed."""
        if event.type == pygame.MOUSEBUTTONDOWN:
            return bool(self.on_mouse_down(app, event))
        if event.type == pygame.MOUSEMOTION:
            return bool(self.on_mouse_motion(app, event))
        if event.type == pygame.MOUSEBUTTONUP:
            return bool(self.on_mouse_up(app, event))
        return False

    def on_mouse_down(self, app, event) -> bool:
        return False

    def on_mouse_motion(self, app, event) -> bool:
        return False

    def on_mouse_up(self, app, event) -> bool:
        return False

    @staticmethod
    def target_curve(app, position: tuple[int, int] | None = None) -> Curve | None:
        selected = app.scene.selected_curves()
        if selected:
            return selected[0]
        if position is not None:
            curve = app.scene.hit_test_curve(position, app.viewport)
            if curve is not None:
                app.scene.clear_selection()
                curve.is_selected = True
                return curve
        return None


class ToolStd(Tool):
    name = "Стандарт"


class ToolFreeDraw(Tool):
    name = "Свободное рисование"

    def __init__(self) -> None:
        self.active_curve: Curve | None = None
        self.last_screen: tuple[int, int] | None = None

    def on_mouse_down(self, app, event) -> bool:
        if event.button != 1:
            return False
        self.active_curve = Curve()
        world = app.viewport.screen_to_world(*event.pos)
        if app.snap_enabled:
            world = app.viewport.snap(world, app.grid_step)
        self.active_curve.add_vertex(*world)
        self.last_screen = event.pos
        return True

    def on_mouse_motion(self, app, event) -> bool:
        if self.active_curve is None or self.last_screen is None:
            return False
        if math.dist(event.pos, self.last_screen) >= 10.0:
            world = app.viewport.screen_to_world(*event.pos)
            if app.snap_enabled:
                world = app.viewport.snap(world, app.grid_step)
            self.active_curve.add_vertex(*world)
            self.last_screen = event.pos
        return True

    def on_mouse_up(self, app, event) -> bool:
        if event.button != 1 or self.active_curve is None:
            return False
        if len(self.active_curve.vertices) >= 2:
            app.scene.add_curve(self.active_curve)
            app.scene.clear_selection()
            self.active_curve.is_selected = True
            app.status_message = "Свободная линия добавлена"
        self.active_curve = None
        self.last_screen = None
        return True

    def cancel(self) -> None:
        self.active_curve = None
        self.last_screen = None


class _TransformTool(Tool):
    def __init__(self) -> None:
        self.curve: Curve | None = None
        self.pivot = (0.0, 0.0)
        self.initial_positions: list[tuple[float, float]] = []
        self.start_mouse_world = (0.0, 0.0)
        self.active = False

    def begin(self, app, event) -> bool:
        self.curve = self.target_curve(app, event.pos)
        if self.curve is None or not self.curve.vertices:
            return False
        self.pivot = self.curve.centroid()
        self.initial_positions = self.curve.clone_positions()
        self.start_mouse_world = app.viewport.screen_to_world(*event.pos)
        self.active = True
        return True

    def finish(self) -> None:
        self.curve = None
        self.initial_positions = []
        self.active = False


class ToolScale(_TransformTool):
    name = "Масштаб"

    def on_mouse_down(self, app, event) -> bool:
        return event.button == 1 and self.begin(app, event)

    def on_mouse_motion(self, app, event) -> bool:
        if not self.active or self.curve is None:
            return False
        current = app.viewport.screen_to_world(*event.pos)
        initial_distance = math.dist(self.start_mouse_world, self.pivot)
        current_distance = math.dist(current, self.pivot)
        if initial_distance < 1e-8:
            factor = 1.0
        else:
            factor = max(0.02, min(50.0, current_distance / initial_distance))
        self._apply_scale(factor)
        return True

    def _apply_scale(self, factor: float) -> None:
        assert self.curve is not None
        px, py = self.pivot
        positions = [(px + (x - px) * factor, py + (y - py) * factor)
                     for x, y in self.initial_positions]
        self.curve.set_positions(positions)

    def on_mouse_up(self, app, event) -> bool:
        if event.button == 1 and self.active:
            self.finish()
            return True
        return False


class ToolRotate(_TransformTool):
    name = "Поворот"

    def on_mouse_down(self, app, event) -> bool:
        return event.button == 1 and self.begin(app, event)

    def on_mouse_motion(self, app, event) -> bool:
        if not self.active or self.curve is None:
            return False
        current = app.viewport.screen_to_world(*event.pos)
        start_angle = math.atan2(self.start_mouse_world[1] - self.pivot[1],
                                 self.start_mouse_world[0] - self.pivot[0])
        current_angle = math.atan2(current[1] - self.pivot[1],
                                   current[0] - self.pivot[0])
        angle = current_angle - start_angle
        cosine, sine = math.cos(angle), math.sin(angle)
        px, py = self.pivot
        positions = []
        for x, y in self.initial_positions:
            dx, dy = x - px, y - py
            positions.append((px + dx * cosine - dy * sine,
                              py + dx * sine + dy * cosine))
        self.curve.set_positions(positions)
        return True

    def on_mouse_up(self, app, event) -> bool:
        if event.button == 1 and self.active:
            self.finish()
            return True
        return False


class ToolSubdivide(Tool):
    name = "Разбиение"
    def on_mouse_down(self, app, event) -> bool:
        if event.button != 1:
            return False
        curve = self.target_curve(app, event.pos)
        if curve is None or len(curve.vertices) < 2:
            return True
        original = curve.clone_positions()
        segments = curve.segments()
        new_positions: list[tuple[float, float]] = []
        for start_index, end_index in segments:
            ax, ay = original[start_index]
            bx, by = original[end_index]
            new_positions.append((ax, ay))
            new_positions.append(((ax + bx) / 2.0, (ay + by) / 2.0))
        if not curve.is_closed:
            new_positions.append(original[-1])
        curve.vertices = [Vertex(x, y) for x, y in new_positions]
        app.status_message = "Сегменты разделены пополам"
        return True


class ToolSmooth(Tool):
    name = "Сглаживание"
    def on_mouse_down(self, app, event) -> bool:
        if event.button != 1:
            return False
        curve = self.target_curve(app, event.pos)
        if curve is None or len(curve.vertices) < 3:
            return True
        points = curve.clone_positions()
        smoothed: list[tuple[float, float]] = []
        if curve.is_closed:
            for index, point_a in enumerate(points):
                point_b = points[(index + 1) % len(points)]
                smoothed.append((0.75 * point_a[0] + 0.25 * point_b[0],
                                 0.75 * point_a[1] + 0.25 * point_b[1]))
                smoothed.append((0.25 * point_a[0] + 0.75 * point_b[0],
                                 0.25 * point_a[1] + 0.75 * point_b[1]))
        else:
            smoothed.append(points[0])
            for point_a, point_b in zip(points[:-1], points[1:]):
                smoothed.append((0.75 * point_a[0] + 0.25 * point_b[0],
                                  0.75 * point_a[1] + 0.25 * point_b[1]))
                smoothed.append((0.25 * point_a[0] + 0.75 * point_b[0],
                                  0.25 * point_a[1] + 0.75 * point_b[1]))
            smoothed.append(points[-1])
        curve.vertices = [Vertex(x, y) for x, y in smoothed]
        app.status_message = "Контур сглажен (алгоритм Chaikin)"
        return True


class ToolSimplify(Tool):
    name = "Упрощение"

    def on_mouse_down(self, app, event) -> bool:
        if event.button != 1:
            return False
        curve = self.target_curve(app, event.pos)
        if curve is None or len(curve.vertices) <= (3 if curve.is_closed else 2):
            return True
        tolerance = 4.0 / app.viewport.pixels_per_meter
        points = curve.clone_positions()
        if curve.is_closed:
            simplified = ramer_douglas_peucker(points + [points[0]], tolerance)[:-1]
            if len(simplified) < 3:
                simplified = points[:3]
        else:
            simplified = ramer_douglas_peucker(points, tolerance)
            if len(simplified) < 2:
                simplified = [points[0], points[-1]]
        curve.vertices = [Vertex(x, y) for x, y in simplified]
        app.status_message = "Контур упрощён (алгоритм RDP)"
        return True


def ramer_douglas_peucker(points: list[tuple[float, float]],
                          tolerance: float) -> list[tuple[float, float]]:
    if len(points) <= 2:
        return points[:]
    first, last = points[0], points[-1]
    max_distance = -1.0
    max_index = 0
    for index in range(1, len(points) - 1):
        distance = point_segment_distance(points[index], first, last)
        if distance > max_distance:
            max_distance = distance
            max_index = index
    if max_distance > tolerance:
        left = ramer_douglas_peucker(points[:max_index + 1], tolerance)
        right = ramer_douglas_peucker(points[max_index:], tolerance)
        return left[:-1] + right
    return [first, last]
