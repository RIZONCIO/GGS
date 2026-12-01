"""Scrollable container with wheel routing for nested and dynamically added widgets."""

import weakref
import tkinter as tk
from tkinter import TclError

import ttkbootstrap as ttkb


class ScrollableFrame(ttkb.Frame):
    _instances = weakref.WeakSet()
    _wheel_events = ("<MouseWheel>", "<Button-4>", "<Button-5>")

    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)

        self.canvas = tk.Canvas(self, borderwidth=0, highlightthickness=0)
        self.scrollbar = ttkb.Scrollbar(
            self, orient="vertical", command=self.canvas.yview, bootstyle="round"
        )
        self.content = ttkb.Frame(self.canvas)
        self.content_id = self.canvas.create_window(
            (0, 0), window=self.content, anchor="nw"
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.content.bind("<Configure>", self._on_content_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        self._root_window = self.winfo_toplevel()
        self._wheel_bindings = [
            (
                sequence,
                self._root_window.bind_all(
                    sequence, self._on_mousewheel, add="+"
                ),
            )
            for sequence in self._wheel_events
        ]
        self._map_binding = self._root_window.bind_all(
            "<Map>", self._on_widget_mapped, add="+"
        )
        self._instances.add(self)
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_content_configure(self, event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfig(self.content_id, width=event.width)

    def _on_widget_mapped(self, event):
        widget = event.widget
        if not isinstance(widget, tk.Misc) or widget is self:
            return
        if self._content_distance(widget) is None:
            return
        scroll_region = self.canvas.bbox("all")
        if scroll_region is not None:
            self.canvas.configure(scrollregion=scroll_region)

    def _content_distance(self, widget):
        if not isinstance(widget, tk.Misc):
            return None
        distance = 0
        current = widget
        while current is not None:
            if current is self.content:
                return distance
            parent_name = current.winfo_parent()
            if not parent_name:
                return None
            try:
                current = self._root_window.nametowidget(parent_name)
            except KeyError:
                return None
            distance += 1
        return None

    def _is_innermost_container(self, widget):
        own_distance = self._content_distance(widget)
        if own_distance is None:
            return False
        for other in tuple(self._instances):
            if other is self:
                continue
            distance = other._content_distance(widget)
            if distance is not None and distance < own_distance:
                return False
        return True

    @staticmethod
    def _wheel_units(event):
        if getattr(event, "num", None) == 4:
            return -1
        if getattr(event, "num", None) == 5:
            return 1
        delta = getattr(event, "delta", 0)
        if not delta:
            return 0
        units = int(-delta / 120)
        return units if units else (-1 if delta > 0 else 1)

    @staticmethod
    def _scroll_target(widget, units):
        current = widget
        while current is not None:
            if current.winfo_class() in ("Canvas", "Text", "Listbox", "Treeview"):
                try:
                    first, last = current.yview()
                    if (units < 0 and first > 0) or (units > 0 and last < 1):
                        current.yview_scroll(units, "units")
                        return True
                except (TclError, AttributeError):
                    pass
            parent_name = current.winfo_parent()
            if not parent_name:
                break
            try:
                current = current.nametowidget(parent_name)
            except KeyError:
                break
        return False

    def _on_mousewheel(self, event):
        units = self._wheel_units(event)
        if not units or not self._is_innermost_container(event.widget):
            return None
        if self._scroll_target(event.widget, units):
            return "break"

        bbox = self.canvas.bbox("all")
        if not bbox or bbox[3] - bbox[1] <= self.canvas.winfo_height():
            return None
        first, last = self.canvas.yview()
        if (units < 0 and first <= 0) or (units > 0 and last >= 1):
            return None
        self.canvas.yview_scroll(units, "units")
        return "break"

    def _on_destroy(self, event):
        if event.widget is not self:
            return
        self._instances.discard(self)
        for sequence, binding_id in self._wheel_bindings:
            if binding_id:
                self._root_window._unbind(("bind", "all", sequence), binding_id)
        if self._map_binding:
            self._root_window._unbind(("bind", "all", "<Map>"), self._map_binding)

    def bind_child_mousewheel(self, child_widget):
        """Kept for compatibility; wheel events are routed globally by pointer."""
        if self._content_distance(child_widget) is None:
            raise ValueError("O widget informado não pertence ao conteúdo rolável.")
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
