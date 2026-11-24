"""Tkinter GUI for the Finance Manager.

Importing this package is cheap and does not need a display: the heavy
modules (``main_window`` etc.) are only loaded by :func:`run`.
"""

APP_NAME = "Finance Manager"
APP_VERSION = "1.0.0"


def run(argv=None):
    """Start the GUI (same as ``python app.py``). Returns the exit code."""
    from .launcher import main

    return main(argv)


__all__ = ["APP_NAME", "APP_VERSION", "run"]
