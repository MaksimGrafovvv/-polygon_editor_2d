from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable
import math


@dataclass
class Vertex:
    x: float
    y: float
    is_highlighted: bool = False
    is_selected: bool = False
    user_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "x": self.x,
            "y": self.y,
            "is_selected": self.is_selected,
            "user_text": self.user_text,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Vertex":
        return cls(
            x=float(data["x"]),
            y=float(data["y"]),
            is_selected=bool(data.get("is_selected", False)),
            user_text=str(data.get("user_text", "")),
        )


@dataclass
class Curve:
    vertices: list[Vertex] = field(default_factory=list)
    is_closed: bool = False
    is_highlighted: bool = False
    is_selected: bool = False
    user_text: str = ""

    def add_vertex(self, x: float, y: float) -> Vertex:
        vertex = Vertex(float(x), float(y))
        self.vertices.append(vertex)
        return vertex

    def segments(self) -> list[tuple[int, int]]:
        count = len(self.vertices)
        if count < 2:
            return []
        result = [(index, index + 1) for index in range(count - 1)]
        if self.is_closed and count > 2:
            result.append((count - 1, 0))
        return result

    def centroid(self) -> tuple[float, float]:
        if not self.vertices:
            return 0.0, 0.0
        return (
            sum(vertex.x for vertex in self.vertices) / len(self.vertices),
            sum(vertex.y for vertex in self.vertices) / len(self.vertices),
        )

    def translate(self, dx: float, dy: float) -> None:
        for vertex in self.vertices:
            vertex.x += dx
            vertex.y += dy

    def clone_positions(self) -> list[tuple[float, float]]:
        return [(vertex.x, vertex.y) for vertex in self.vertices]

    def set_positions(self, positions: Iterable[tuple[float, float]]) -> None:
        for vertex, (x, y) in zip(self.vertices, positions):
            vertex.x = float(x)
            vertex.y = float(y)

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_closed": self.is_closed,
            "is_selected": self.is_selected,
            "user_text": self.user_text,
            "vertices": [vertex.to_dict() for vertex in self.vertices],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Curve":
        vertices_data = data.get("vertices", [])
        if not isinstance(vertices_data, list):
            raise ValueError("У кривой поле 'vertices' должно быть списком.")
        curve = cls(
            vertices=[Vertex.from_dict(item) for item in vertices_data],
            is_closed=bool(data.get("is_closed", False)),
            is_selected=bool(data.get("is_selected", False)),
            user_text=str(data.get("user_text", "")),
        )
        if curve.is_closed and len(curve.vertices) < 3:
            curve.is_closed = False
        return curve


class Scene:
    FORMAT_NAME = "polygon_editor_2d"
    FORMAT_VERSION = 1

    def __init__(self) -> None:
        self.curves: list[Curve] = []
    def add_curve(self, curve: Curve) -> None:
        if curve.vertices:
            self.curves.append(curve)
    def remove_curve(self, curve: Curve) -> None:
        if curve in self.curves:
            self.curves.remove(curve)
    def clear_selection(self) -> None:
        for curve in self.curves:
            curve.is_selected = False
            for vertex in curve.vertices:
                vertex.is_selected = False
    def selected_curves(self) -> list[Curve]:
        return [curve for curve in self.curves if curve.is_selected]
    def selected_vertices(self) -> list[tuple[Curve, int, Vertex]]:
        result: list[tuple[Curve, int, Vertex]] = []
        for curve in self.curves:
            for index, vertex in enumerate(curve.vertices):
                if vertex.is_selected:
                    result.append((curve, index, vertex))
        return result
    def to_dict(self, view: dict[str, Any] | None = None,
                background: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            "format": self.FORMAT_NAME,
            "version": self.FORMAT_VERSION,
            "curves": [curve.to_dict() for curve in self.curves],
            "view": view or {},
            "background": background or {},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Scene":
        if data.get("format") not in (None, cls.FORMAT_NAME):
            raise ValueError("файл не является проектом polygon_2d.")
        curves_data = data.get("curves", [])
        if not isinstance(curves_data, list):
            raise ValueError("Поле 'curves' должно быть списком.")
        scene = cls()
        for item in curves_data:
            if not isinstance(item, dict):
                raise ValueError("Некорректная запись кривой в JSON.")
            curve = Curve.from_dict(item)
            if curve.vertices:
                scene.curves.append(curve)
        return scene

    def hit_test_vertex(self, point: tuple[int, int], viewport: Any,
                        radius: float = 10.0) -> tuple[Curve, int, float] | None:
        best: tuple[Curve, int, float] | None = None
        for curve in reversed(self.curves):
            for index, vertex in enumerate(curve.vertices):
                sx, sy = viewport.world_to_screen(vertex.x, vertex.y)
                distance = math.hypot(sx - point[0], sy - point[1])
                if distance <= radius and (best is None or distance < best[2]):
                    best = (curve, index, distance)
        return best

    def hit_test_edge(self, point: tuple[int, int], viewport: Any,
                      radius: float = 9.0) -> tuple[Curve, int, float] | None:
        best: tuple[Curve, int, float] | None = None
        for curve in reversed(self.curves):
            for edge_index, (start_index, end_index) in enumerate(curve.segments()):
                a = curve.vertices[start_index]
                b = curve.vertices[end_index]
                a_screen = viewport.world_to_screen(a.x, a.y)
                b_screen = viewport.world_to_screen(b.x, b.y)
                distance = point_segment_distance(point, a_screen, b_screen)
                if distance <= radius and (best is None or distance < best[2]):
                    best = (curve, edge_index, distance)
        return best

    def hit_test_curve(self, point: tuple[int, int], viewport: Any,
                       radius: float = 9.0) -> Curve | None:
        for curve in reversed(self.curves):
            screen_points = [viewport.world_to_screen(v.x, v.y) for v in curve.vertices]
            if len(screen_points) >= 3 and curve.is_closed and point_in_polygon(point, screen_points):
                return curve
            for start_index, end_index in curve.segments():
                if point_segment_distance(point, screen_points[start_index],
                                          screen_points[end_index]) <= radius:
                    return curve
            if len(screen_points) == 1:
                if math.dist(point, screen_points[0]) <= radius:
                    return curve
        return None

    def delete_edge(self, curve: Curve, edge_index: int) -> None:
        segments = curve.segments()
        if not 0 <= edge_index < len(segments):
            return
        start_index, end_index = segments[edge_index]

        if curve.is_closed:
            if len(curve.vertices) <= 3:
                curve.is_closed = False
                if start_index == len(curve.vertices) - 1:
                    curve.vertices = curve.vertices[:]
                else:
                    curve.vertices = curve.vertices[end_index:] + curve.vertices[:end_index]
                return
            curve.vertices = curve.vertices[end_index:] + curve.vertices[:end_index]
            curve.is_closed = False
            return

        left = curve.vertices[:start_index + 1]
        right = curve.vertices[end_index:]
        curve.vertices = left
        if len(right) >= 2:
            new_curve = Curve(vertices=right, is_closed=False)
            self.curves.insert(self.curves.index(curve) + 1, new_curve)
        elif len(left) < 2 and right:
            curve.vertices = right


def point_segment_distance(point: tuple[float, float],
                           start: tuple[float, float],
                           end: tuple[float, float]) -> float:
    px, py = point
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_squared))
    closest_x = ax + t * dx
    closest_y = ay + t * dy
    return math.hypot(px - closest_x, py - closest_y)


def point_in_polygon(point: tuple[float, float],
                     polygon: list[tuple[float, float]]) -> bool:
    x, y = point
    inside = False
    count = len(polygon)
    if count < 3:
        return False
    previous = count - 1
    for current in range(count):
        x1, y1 = polygon[current]
        x2, y2 = polygon[previous]
        crosses = ((y1 > y) != (y2 > y)) and (
            x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1
        )
        if crosses:
            inside = not inside
        previous = current
    return inside
