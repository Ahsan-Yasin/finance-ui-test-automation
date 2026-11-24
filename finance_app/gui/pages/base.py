"""Base class shared by all pages."""
from tkinter import ttk


class Page(ttk.Frame):
    """A page shows one area of the app. ``refresh()`` re-reads the controller."""

    key = ""
    title = ""
    subtitle = ""
    nav_icon = "dashboard"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app

    @property
    def controller(self):
        return self.app.controller

    @property
    def manager(self):
        return self.app.controller.manager

    def refresh(self):  # pragma: no cover - overridden
        pass

    def on_show(self):
        self.refresh()

    # hooks used by the Edit menu; pages override what applies to them
    def can_delete(self):
        return False

    def delete_selected(self):
        return None

    def can_edit(self):
        return False

    def edit_selected(self):
        return None
