"""FortiCore Sentinel's Windows-era inspired glass header."""

import tkinter as tk
import ttkbootstrap as ttkb

from ui.theme_manager import ThemeManager


class HeaderComponent:
    def __init__(self, parent):
        self.parent = parent
        self.tm = ThemeManager.get_instance()

    def create(self):
        self.header_frame = ttkb.Frame(self.parent)
        self.header_frame.pack(fill="x", padx=12, pady=(10, 5))

        self.canvas = tk.Canvas(
            self.header_frame,
            height=82,
            borderwidth=0,
            highlightthickness=0,
        )
        self.canvas._aero_header_canvas = True
        self.canvas.pack(fill="x", expand=True)
        self.canvas.bind("<Configure>", self._on_resize, add="+")
        self.tm.add_theme_listener(self.on_theme_changed)
        self._draw()

    def _on_resize(self, _event=None):
        self._draw()

    def _draw(self):
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        colors = self.tm.get_colors()
        visual_style = self.tm.get_visual_style()
        dark = self.tm.is_dark()

        if visual_style == "windows_classic":
            top = "#585858" if dark else "#ffffff"
            bottom = colors["bg"]
        elif visual_style == "windows_7_basic":
            top = colors["light"] if dark else "#f7faff"
            bottom = self._mix(colors["light"], colors["primary"], 0.22)
        elif visual_style == "frutiger_aero":
            top = self._mix(colors["light"], colors["info"], 0.12)
            bottom = self._mix(colors["bg"], colors["primary"], 0.38)
        else:
            top = self._mix(colors["light"], "#ffffff", 0.22)
            bottom = self._mix(colors["bg"], colors["primary"], 0.42)

        self.canvas.delete("all")
        for y in range(height):
            ratio = y / max(1, height - 1)
            color = self._mix(top, bottom, ratio)
            self.canvas.create_line(0, y, width, y, fill=color)

        if visual_style != "windows_classic":
            self.canvas.create_polygon(
                1,
                1,
                width - 1,
                1,
                width - 1,
                height * 0.3,
                width * 0.58,
                height * 0.39,
                1,
                height * 0.28,
                fill="#ffffff",
                stipple="gray25",
                outline="",
            )
            self.canvas.create_line(
                1, 1, width - 1, 1, fill="#ffffff", stipple="gray50"
            )
            self.canvas.create_line(
                1, 2, 1, height - 2, fill=self._mix("#ffffff", colors["border"], 0.4)
            )
            self.canvas.create_line(
                1,
                height - 2,
                width - 1,
                height - 2,
                fill=self._mix(colors["primary"], colors["border"], 0.35),
            )
        else:
            self.canvas.create_line(1, 1, width - 1, 1, fill="#ffffff")
            self.canvas.create_line(1, 1, 1, height - 2, fill="#ffffff")
            self.canvas.create_line(
                1, height - 2, width - 1, height - 2, fill=colors["border"]
            )
            self.canvas.create_line(
                width - 2, 1, width - 2, height - 2, fill=colors["border"]
            )

        title_color = "#ffffff" if dark else colors["fg"]
        shadow_color = "#000000" if dark else "#ffffff"
        title = "FortiCore Sentinel 1.0 Beta"
        subtitle = "Cofre KeePass • Segurança digital • 2FA"
        self.canvas.create_text(
            20,
            36,
            text="🛡",
            fill=title_color,
            anchor="w",
            font=("Segoe UI Emoji", 20),
        )
        self.canvas.create_text(
            55,
            37,
            text=title,
            fill=shadow_color,
            anchor="w",
            font=("Segoe UI", 18, "bold"),
        )
        self.canvas.create_text(
            53,
            35,
            text=title,
            fill=title_color,
            anchor="w",
            font=("Segoe UI", 18, "bold"),
        )
        self.canvas.create_text(
            20,
            63,
            text=subtitle,
            fill=colors["fg"],
            anchor="w",
            font=("Segoe UI", 9),
        )

        badges = (
            ("✓ HMAC", colors["success"]),
            ("▣ KeePass", colors["info"]),
            ("🔒 2FA", colors["primary"]),
        )
        cursor = width - 18
        for text, color in badges:
            item = self.canvas.create_text(
                cursor,
                45,
                text=text,
                fill=color,
                anchor="e",
                font=("Segoe UI", 9, "bold"),
            )
            bounds = self.canvas.bbox(item)
            cursor = bounds[0] - 14 if bounds else cursor - 78

    @staticmethod
    def _mix(first, second, ratio):
        first_rgb = tuple(int(first[index : index + 2], 16) for index in (1, 3, 5))
        second_rgb = tuple(int(second[index : index + 2], 16) for index in (1, 3, 5))
        mixed = tuple(
            round(left + (right - left) * ratio)
            for left, right in zip(first_rgb, second_rgb)
        )
        return "#" + "".join(f"{channel:02x}" for channel in mixed)

    def update_colors(self, _theme_name=None):
        self._draw()

    def on_theme_changed(self, theme_name):
        self.update_colors(theme_name)
