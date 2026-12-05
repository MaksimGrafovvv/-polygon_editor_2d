from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pygame


class DialogService:

    BG = (246, 248, 251)
    PANEL = (255, 255, 255)
    TEXT = (37, 45, 56)
    MUTED = (112, 121, 133)
    BORDER = (211, 217, 225)
    ACCENT = (56, 116, 190)
    ACCENT_LIGHT = (229, 239, 251)
    HOVER = (241, 245, 250)
    ERROR = (190, 62, 62)

    def __init__(self) -> None:
        self.quit_requested = False
        self._font_cache: dict[int, pygame.font.Font] = {}
        self._font_path = pygame.font.match_font(
            ["SF Pro Display", "SF Pro Text", "Segoe UI", "Arial", "Liberation Sans"]
        )
        self._last_directory = Path.cwd()

    def _font(self, size: int) -> pygame.font.Font:
        if size not in self._font_cache:
            self._font_cache[size] = pygame.font.Font(self._font_path, size)
        return self._font_cache[size]

    @staticmethod
    def _screen() -> pygame.Surface:
        screen = pygame.display.get_surface()
        if screen is None:
            raise RuntimeError("перед открытием диалога необходимо создать окно Pygame.")
        return screen

    def _draw_text(
        self,
        screen: pygame.Surface,
        text: str,
        position: tuple[int, int],
        size: int = 14,
        color: tuple[int, int, int] | None = None,
    ) -> pygame.Rect:
        rendered = self._font(size).render(text, True, color or self.TEXT)
        return screen.blit(rendered, position)

    def _draw_button(
        self,
        screen: pygame.Surface,
        rect: pygame.Rect,
        label: str,
        *,
        primary: bool = False,
        hovered: bool = False,
    ) -> None:
        if primary:
            fill = (self.ACCENT if not hovered else (43, 101, 170))
            border = fill
            text_color = (255, 255, 255)
        else:
            fill = self.HOVER if hovered else (250, 251, 253)
            border = self.BORDER
            text_color = self.TEXT
        pygame.draw.rect(screen, fill, rect, border_radius=7)
        pygame.draw.rect(screen, border, rect, width=1, border_radius=7)
        label_surface = self._font(14).render(label, True, text_color)
        screen.blit(label_surface, label_surface.get_rect(center=rect.center))

    def _draw_modal_background(self, screen: pygame.Surface, panel: pygame.Rect) -> None:
        shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        shade.fill((24, 31, 42, 125))
        screen.blit(shade, (0, 0))
        pygame.draw.rect(screen, self.PANEL, panel, border_radius=12)
        pygame.draw.rect(screen, self.BORDER, panel, width=1, border_radius=12)

    def open_json(self) -> str | None:
        return self._file_dialog(
            "Открыть сцену",
            extensions={".json"},
            save=False,
        )

    def save_json(self) -> str | None:
        return self._file_dialog(
            "Сохранить сцену",
            extensions={".json"},
            save=True,
            default_name="scene.json",
        )

    def open_image(self) -> str | None:
        return self._file_dialog(
            "Выбрать изображение подложки",
            extensions={".png", ".jpg", ".jpeg", ".bmp", ".webp"},
            save=False,
        )

    def _file_dialog(
        self,
        title: str,
        *,
        extensions: set[str],
        save: bool,
        default_name: str = "",
    ) -> str | None:
        current_dir = self._last_directory
        if not current_dir.is_dir():
            current_dir = Path.cwd()
        selected: Path | None = None
        filename = default_name
        scroll_offset = 0
        last_clicked: Path | None = None
        last_click_time = 0
        clock = pygame.time.Clock()

        while True:
            screen = self._screen()
            width, height = screen.get_size()
            panel_width = min(900, max(440, width - 48))
            panel_height = min(660, max(360, height - 48))
            panel = pygame.Rect(0, 0, panel_width, panel_height)
            panel.center = (width // 2, height // 2)

            title_y = panel.top + 17
            path_rect = pygame.Rect(panel.left + 20, panel.top + 52,
                                    panel.width - 112, 32)
            up_rect = pygame.Rect(path_rect.right + 8, path_rect.top, 64, 32)
            list_top = path_rect.bottom + 12
            bottom_area = 116 if save else 72
            list_rect = pygame.Rect(panel.left + 20, list_top,
                                    panel.width - 40,
                                    max(100, panel.bottom - list_top - bottom_area))
            filename_rect = pygame.Rect(panel.left + 20, list_rect.bottom + 12,
                                        panel.width - 40, 32) if save else None
            button_y = panel.bottom - 48
            cancel_rect = pygame.Rect(panel.right - 218, button_y, 92, 32)
            accept_rect = pygame.Rect(panel.right - 116, button_y, 96, 32)

            try:
                entries = list(current_dir.iterdir())
            except OSError:
                entries = []
            directories = sorted(
                (item for item in entries if self._is_directory(item)),
                key=lambda item: item.name.casefold(),
            )
            files = sorted(
                (
                    item for item in entries
                    if item.is_file() and item.suffix.casefold() in extensions
                ),
                key=lambda item: item.name.casefold(),
            )
            visible_entries = directories + files
            row_height = 27
            visible_count = max(1, list_rect.height // row_height)
            max_scroll = max(0, len(visible_entries) - visible_count)
            scroll_offset = max(0, min(scroll_offset, max_scroll))

            screen.fill((self.BG))
            self._draw_modal_background(screen, panel)
            self._draw_text(screen, title, (panel.left + 20, title_y), 19)
            pygame.draw.rect(screen, (250, 251, 253), path_rect, border_radius=6)
            pygame.draw.rect(screen, self.BORDER, path_rect, width=1, border_radius=6)
            # Redraw the path after its background so it remains visible.
            self._draw_text(screen, self._ellipsize(str(current_dir), path_rect.width - 18, 12),
                            (path_rect.x + 9, path_rect.y + 8), 12, self.MUTED)
            mouse_position = pygame.mouse.get_pos()
            self._draw_button(screen, up_rect, "Вверх", hovered=up_rect.collidepoint(mouse_position))

            pygame.draw.rect(screen, (252, 253, 254), list_rect, border_radius=6)
            pygame.draw.rect(screen, self.BORDER, list_rect, width=1, border_radius=6)
            old_clip = screen.get_clip()
            screen.set_clip(list_rect)
            visible_slice = visible_entries[scroll_offset:scroll_offset + visible_count]
            for row_index, entry in enumerate(visible_slice):
                row_rect = pygame.Rect(
                    list_rect.x + 1,
                    list_rect.y + row_index * row_height,
                    list_rect.width - 2,
                    row_height,
                )
                is_selected = entry == selected
                if is_selected:
                    pygame.draw.rect(screen, self.ACCENT_LIGHT, row_rect)
                elif row_rect.collidepoint(mouse_position):
                    pygame.draw.rect(screen, self.HOVER, row_rect)
                is_dir = entry in directories
                prefix = "[ПАПКА] " if is_dir else ""
                color = self.ACCENT if is_dir else self.TEXT
                self._draw_text(
                    screen,
                    self._ellipsize(prefix + entry.name, row_rect.width - 18, 13),
                    (row_rect.x + 9, row_rect.y + 6),
                    13,
                    color,
                )
            screen.set_clip(old_clip)
            if not visible_entries:
                self._draw_text(screen, "В этой папке нет подходящих файлов",
                                (list_rect.x + 12, list_rect.y + 12), 13, self.MUTED)

            if save and filename_rect is not None:
                self._draw_text(screen, "Имя файла:",
                                (filename_rect.x, filename_rect.y - 17), 12, self.MUTED)
                pygame.draw.rect(screen, (255, 255, 255), filename_rect, border_radius=6)
                pygame.draw.rect(screen, self.ACCENT, filename_rect, width=1, border_radius=6)
                visible_filename = self._ellipsize(filename, filename_rect.width - 18, 14)
                self._draw_text(screen, visible_filename,
                                (filename_rect.x + 9, filename_rect.y + 8), 14)
                caret_x = filename_rect.x + 9 + self._font(14).size(visible_filename)[0] + 1
                if pygame.time.get_ticks() % 1000 < 500 and caret_x < filename_rect.right - 7:
                    pygame.draw.line(screen, self.TEXT,
                                     (caret_x, filename_rect.y + 7),
                                     (caret_x, filename_rect.bottom - 7), 1)

            self._draw_button(screen, cancel_rect, "Отмена",
                              hovered=cancel_rect.collidepoint(mouse_position))
            self._draw_button(screen, accept_rect, "Сохранить" if save else "Открыть",
                              primary=True, hovered=accept_rect.collidepoint(mouse_position))
            pygame.display.flip()

            for event in pygame.event.get():
                if event.type == pygame.VIDEORESIZE:
                    pygame.display.set_mode(event.size, pygame.RESIZABLE)
                    continue
                if event.type == pygame.QUIT:
                    self.quit_requested = True
                    return None
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        return None
                    if save:
                        if event.key == pygame.K_BACKSPACE:
                            filename = filename[:-1]
                        elif event.key == pygame.K_RETURN:
                            result = self._build_save_path(current_dir, filename, extensions)
                            if result is not None:
                                self._last_directory = result.parent
                                return str(result)
                        elif event.unicode and event.unicode.isprintable() and event.unicode not in "\\/:*?\"<>|":
                            filename += event.unicode
                    elif event.key == pygame.K_RETURN and selected is not None:
                        if selected.is_dir():
                            current_dir = selected
                            selected = None
                            scroll_offset = 0
                        elif selected.is_file():
                            self._last_directory = selected.parent
                            return str(selected)
                    elif event.key == pygame.K_BACKSPACE and current_dir.parent != current_dir:
                        current_dir = current_dir.parent
                        selected = None
                        scroll_offset = 0
                elif event.type == pygame.MOUSEWHEEL:
                    if list_rect.collidepoint(mouse_position):
                        scroll_offset = max(0, min(max_scroll, scroll_offset - event.y * 3))
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if cancel_rect.collidepoint(event.pos):
                        return None
                    if accept_rect.collidepoint(event.pos):
                        if save:
                            result = self._build_save_path(current_dir, filename, extensions)
                            if result is not None:
                                self._last_directory = result.parent
                                return str(result)
                        elif selected is not None:
                            if selected.is_dir():
                                current_dir = selected
                                selected = None
                                scroll_offset = 0
                            elif selected.is_file():
                                self._last_directory = selected.parent
                                return str(selected)
                    elif up_rect.collidepoint(event.pos):
                        if current_dir.parent != current_dir:
                            current_dir = current_dir.parent
                            selected = None
                            scroll_offset = 0
                    elif list_rect.collidepoint(event.pos):
                        row = (event.pos[1] - list_rect.y) // row_height
                        index = scroll_offset + row
                        if 0 <= index < len(visible_entries):
                            clicked = visible_entries[index]
                            if clicked == last_clicked and pygame.time.get_ticks() - last_click_time < 450:
                                if clicked.is_dir():
                                    current_dir = clicked
                                    selected = None
                                    scroll_offset = 0
                                elif clicked.is_file() and not save:
                                    self._last_directory = clicked.parent
                                    return str(clicked)
                            else:
                                selected = clicked
                                if save and clicked.is_file():
                                    filename = clicked.name
                            last_clicked = clicked
                            last_click_time = pygame.time.get_ticks()
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (4, 5):
                    if list_rect.collidepoint(event.pos):
                        direction = -1 if event.button == 4 else 1
                        scroll_offset = max(0, min(max_scroll, scroll_offset + direction * 3))
            clock.tick(60)

    @staticmethod
    def _is_directory(path: Path) -> bool:
        try:
            return path.is_dir()
        except OSError:
            return False

    def _build_save_path(
        self,
        current_dir: Path,
        filename: str,
        extensions: Iterable[str],
    ) -> Path | None:
        filename = filename.strip()
        if not filename:
            return None
        path = Path(filename).expanduser()
        if not path.is_absolute():
            path = current_dir / path
        extension_set = set(extensions)
        if extension_set and path.suffix.casefold() not in extension_set:
            if len(extension_set) == 1:
                path = path.with_suffix(next(iter(extension_set)))
        try:
            path.parent.mkdir(parents=False, exist_ok=True)
        except OSError:
            return None
        return path.resolve()

    def ask_background_scale(self, initial: float = 1.0) -> float | None:
        value = self.ask_text(
            "Масштаб подложки",
            "Коэффициент масштаба изображения (например: 1.0):",
            f"{initial:g}",
        )
        if value is None:
            return None
        try:
            parsed = float(value.strip().replace(",", "."))
        except ValueError:
            self.show_error("Некорректное значение", "Введите число, например 1.0.")
            return None
        if not 0.01 <= parsed <= 100.0:
            self.show_error("Некорректное значение", "Допустимый диапазон: от 0.01 до 100.")
            return None
        return parsed

    def ask_text(self, title: str, prompt: str, initial: str = "") -> str | None:
        screen = self._screen()
        clock = pygame.time.Clock()
        value = initial
        active = True

        while active:
            screen = self._screen()
            width, height = screen.get_size()
            panel = pygame.Rect(0, 0, min(620, width - 40), 230)
            panel.center = (width // 2, height // 2)
            input_rect = pygame.Rect(panel.left + 22, panel.top + 100,
                                    panel.width - 44, 38)
            cancel_rect = pygame.Rect(panel.right - 218, panel.bottom - 49, 92, 32)
            accept_rect = pygame.Rect(panel.right - 116, panel.bottom - 49, 94, 32)

            screen.fill(self.BG)
            self._draw_modal_background(screen, panel)
            self._draw_text(screen, title, (panel.left + 22, panel.top + 18), 19)
            self._draw_text(screen, prompt, (panel.left + 22, panel.top + 62), 13, self.MUTED)
            pygame.draw.rect(screen, (255, 255, 255), input_rect, border_radius=6)
            pygame.draw.rect(screen, self.ACCENT, input_rect, width=1, border_radius=6)
            shown_value = self._ellipsize(value, input_rect.width - 24, 15)
            self._draw_text(screen, shown_value, (input_rect.x + 10, input_rect.y + 10), 15)
            text_width = self._font(15).size(shown_value)[0]
            caret_x = min(input_rect.right - 10, input_rect.x + 10 + text_width + 1)
            if pygame.time.get_ticks() % 1000 < 500:
                pygame.draw.line(screen, self.TEXT,
                                 (caret_x, input_rect.y + 8),
                                 (caret_x, input_rect.bottom - 8), 1)
            mouse_position = pygame.mouse.get_pos()
            self._draw_button(screen, cancel_rect, "Отмена",
                              hovered=cancel_rect.collidepoint(mouse_position))
            self._draw_button(screen, accept_rect, "Готово", primary=True,
                              hovered=accept_rect.collidepoint(mouse_position))
            pygame.display.flip()

            for event in pygame.event.get():
                if event.type == pygame.VIDEORESIZE:
                    pygame.display.set_mode(event.size, pygame.RESIZABLE)
                    continue
                if event.type == pygame.QUIT:
                    self.quit_requested = True
                    return None
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        return None
                    if event.key == pygame.K_RETURN:
                        return value
                    if event.key == pygame.K_BACKSPACE:
                        value = value[:-1]
                    elif event.unicode and event.unicode.isprintable():
                        value += event.unicode
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if cancel_rect.collidepoint(event.pos):
                        return None
                    if accept_rect.collidepoint(event.pos):
                        return value
            clock.tick(60)
        return None

    def show_error(self, title: str, message: str) -> None:
        self._show_message(title, message, is_error=True)

    def show_info(self, title: str, message: str) -> None:
        self._show_message(title, message, is_error=False)

    def _show_message(self, title: str, message: str, *, is_error: bool) -> None:
        clock = pygame.time.Clock()
        lines = self._wrap_text(str(message), 78)
        while True:
            screen = self._screen()
            width, height = screen.get_size()
            panel_height = min(160 + len(lines) * 20, height - 40)
            panel = pygame.Rect(0, 0, min(620, width - 40), panel_height)
            panel.center = (width // 2, height // 2)
            button = pygame.Rect(panel.right - 116, panel.bottom - 48, 94, 32)
            screen.fill(self.BG)
            self._draw_modal_background(screen, panel)
            title_color = self.ERROR if is_error else self.TEXT
            self._draw_text(screen, title, (panel.left + 22, panel.top + 18), 19, title_color)
            for index, line in enumerate(lines):
                self._draw_text(screen, line,
                                (panel.left + 22, panel.top + 60 + index * 20), 13)
            mouse_position = pygame.mouse.get_pos()
            self._draw_button(screen, button, "Закрыть", primary=True,
                              hovered=button.collidepoint(mouse_position))
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.VIDEORESIZE:
                    pygame.display.set_mode(event.size, pygame.RESIZABLE)
                    continue
                if event.type == pygame.QUIT:
                    self.quit_requested = True
                    return
                if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                    return
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if button.collidepoint(event.pos):
                        return
            clock.tick(60)

    def _ellipsize(self, text: str, max_width: int, size: int) -> str:
        font = self._font(size)
        if font.size(text)[0] <= max_width:
            return text
        suffix = "…"
        result = text
        while result and font.size(result + suffix)[0] > max_width:
            result = result[:-1]
        return result + suffix

    @staticmethod
    def _wrap_text(text: str, max_characters: int) -> list[str]:
        result: list[str] = []
        for paragraph in text.splitlines() or [""]:
            words = paragraph.split()
            line = ""
            for word in words:
                candidate = f"{line} {word}".strip()
                while len(candidate) > max_characters:
                    result.append(candidate[:max_characters])
                    candidate = candidate[max_characters:]
                line = candidate
            result.append(line)
        return result

    def close(self) -> None:
        self._font_cache.clear()
