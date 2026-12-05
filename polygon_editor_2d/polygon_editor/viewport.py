from __future__ import annotations

import math
import pygame


class Viewport:
    def __init__(self, canvas_rect: pygame.Rect) -> None:
        self.canvas_rect = canvas_rect.copy()
        self.pixels_per_meter = 100.0  # 1 метр - 100пикселей
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.min_scale = 5.0
        self.max_scale = 2000.0

    def set_canvas_rect(self, rect: pygame.Rect) -> None:
        self.canvas_rect = rect.copy()

    def world_to_screen(self, x: float, y: float) -> tuple[int, int]:
        center_x = self.canvas_rect.centerx + self.pan_x
        center_y = self.canvas_rect.centery + self.pan_y
        return (
            round(center_x + x * self.pixels_per_meter),
            round(center_y + y * self.pixels_per_meter),
        )

    def screen_to_world(self, x: float, y: float) -> tuple[float, float]:
        center_x = self.canvas_rect.centerx + self.pan_x
        center_y = self.canvas_rect.centery + self.pan_y
        return (
            (x - center_x) / self.pixels_per_meter,
            (y - center_y) / self.pixels_per_meter,
        )

    def pan(self, dx: float, dy: float) -> None:
        self.pan_x += dx
        self.pan_y += dy

    def zoom(self, factor: float, anchor: tuple[int, int] | None = None) -> None:
        if factor <= 0:
            return
        if anchor is None:
            anchor = self.canvas_rect.center
        world_x, world_y = self.screen_to_world(*anchor)
        self.pixels_per_meter = max(
            self.min_scale, min(self.max_scale, self.pixels_per_meter * factor)
        )
        new_screen_x, new_screen_y = self.world_to_screen(world_x, world_y)
        self.pan_x += anchor[0] - new_screen_x
        self.pan_y += anchor[1] - new_screen_y

    def snap(self, world_point: tuple[float, float], grid_step: float = 1.0
             ) -> tuple[float, float]:
        if grid_step <= 0:
            return world_point
        x, y = world_point
        return (
            round(x / grid_step) * grid_step,
            round(y / grid_step) * grid_step,
        )

    def visible_world_bounds(self) -> tuple[float, float, float, float]:
        left, top = self.screen_to_world(self.canvas_rect.left, self.canvas_rect.top)
        right, bottom = self.screen_to_world(self.canvas_rect.right, self.canvas_rect.bottom)
        return min(left, right), min(top, bottom), max(left, right), max(top, bottom)

    def to_dict(self) -> dict[str, float]:
        return {
            "pixels_per_meter": self.pixels_per_meter,
            "pan_x": self.pan_x,
            "pan_y": self.pan_y,
        }

    def load_dict(self, data: dict[str, float]) -> None:
        scale = float(data.get("pixels_per_meter", 100.0))
        self.pixels_per_meter = max(self.min_scale, min(self.max_scale, scale))
        self.pan_x = float(data.get("pan_x", 0.0))
        self.pan_y = float(data.get("pan_y", 0.0))