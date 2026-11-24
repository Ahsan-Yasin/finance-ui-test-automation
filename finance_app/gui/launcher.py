"""Command-line entry point shared by ``python app.py`` and ``python -m finance_app.gui``."""
import argparse
import os
import shutil
import sys
import tempfile
import time

from finance_app.models import FinanceError

SCREENSHOT_PAGES = ("dashboard", "transactions", "accounts", "budgets", "recurring")


def enable_dpi_awareness():
    """Ask Windows for crisp (non-bitmap-scaled) rendering; harmless elsewhere."""
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001 - older Windows
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001 - not Windows
        pass


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="app.py", description="Finance Manager desktop app")
    parser.add_argument("--data", metavar="FILE", help="use this JSON data file")
    parser.add_argument("--demo", action="store_true",
                        help="load realistic sample data (your real data is never touched)")
    parser.add_argument("--smoke", action="store_true",
                        help="open the window, visit every page, then exit (for automated checks)")
    parser.add_argument("--screenshots", metavar="DIR",
                        help="save a PNG of every page (and a dialog) into DIR, then exit")
    return parser.parse_args(argv)


def build_controller(args):
    """Return ``(controller, cleanup_callable)``. May raise FinanceError."""
    from finance_app.controller import AppController

    if args.demo:
        from finance_app.demo_data import build_demo_manager

        folder = tempfile.mkdtemp(prefix="finance_demo_")
        controller = AppController(path=os.path.join(folder, "demo.json"), manager=build_demo_manager())
        return controller, lambda: shutil.rmtree(folder, ignore_errors=True)
    return AppController(path=args.data), (lambda: None)


def _report_startup_error(exc, headless):
    message = (f"Finance Manager could not open your data file.\n\n{exc}\n\n"
               "Fix or move the file, or start with a different one using --data FILE.")
    if headless:
        print(message, file=sys.stderr)
        return
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("Finance Manager", message, parent=root)
    root.destroy()


def settle(window, seconds=0.35):
    """Let Tk finish drawing (and any pending idle callbacks) before a capture."""
    end = time.time() + seconds
    while time.time() < end:
        window.update()
        time.sleep(0.02)


def run_smoke(window):
    """Visit every page and build every dialog once; return an exit code."""
    from . import dialogs

    window.visit_all_pages()
    manager = window.controller.manager
    names = list(manager.accounts)
    window.show_page("dashboard")
    made = [
        dialogs.AddTransactionDialog(window, window.controller, "expense"),
        dialogs.AddTransactionDialog(window, window.controller, "income"),
        dialogs.TransferDialog(window, window.controller),
        dialogs.AddAccountDialog(window, window.controller),
        dialogs.BudgetDialog(window, window.controller),
        dialogs.RecurringDialog(window, window.controller),
        dialogs.ConvertDialog(window, window.controller, names[0] if names else None),
        dialogs.AboutDialog(window),
        dialogs.ShortcutsDialog(window),
        dialogs.ConfirmDialog(window, "Delete Transaction?", "Test", "Delete Transaction"),
        dialogs.WelcomeDialog(window, lambda: None),
        dialogs.ResultDialog(window, "Result", "Heading", "Summary", [("line", "ok"), ("bad", "error")]),
    ]
    window.update()
    for dialog in made:
        dialog.close()
    window.update()
    return 1 if window.callback_errors else 0


def work_area(window):
    """Usable screen rectangle (excludes the taskbar) in physical pixels."""
    try:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:  # noqa: BLE001
        pass
    return 0, 0, window.winfo_screenwidth(), window.winfo_screenheight() - 60


def capture_rect(window):
    """Physical-pixel rectangle of the whole window including its title bar."""
    window.update_idletasks()
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        rect = wintypes.RECT()
        # DWMWA_EXTENDED_FRAME_BOUNDS = 9: the visible frame without the invisible resize border
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(
                wintypes.HWND(hwnd), 9, ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:  # noqa: BLE001 - fall back to the client area
        pass
    x, y = window.winfo_rootx(), window.winfo_rooty()
    return x, y, x + window.winfo_width(), y + window.winfo_height()


def grab(window, path):
    from PIL import ImageGrab

    settle(window)
    for _ in range(8):  # another program may minimise us; restore and try again
        if window.state() == "iconic":
            window.deiconify()
            window.lift()
            window.attributes("-topmost", True)
        left, top, right, bottom = capture_rect(window)
        if right - left > 400 and bottom - top > 300:
            break
        settle(window, 0.4)
    for _ in range(6):
        image = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True)
        small = image.convert("L").resize((40, 40))
        if sum(small.tobytes()) / 1600 > 120:  # the app is light; a dark grab means it was not painted yet
            break
        settle(window, 0.5)
        left, top, right, bottom = capture_rect(window)
    image.save(path)
    return path


def take_screenshots(window, folder):
    """Save one PNG per page plus an open Add Expense dialog."""
    from . import dialogs

    os.makedirs(folder, exist_ok=True)
    from .theme import px

    # a taller window so the whole dashboard fits without scrolling
    left, top, right, bottom = work_area(window)
    height = min(px(900), bottom - top - px(80))
    width = min(px(1200), right - left - px(60))
    window.geometry(f"{width}x{height}+{left + px(30)}+{top + px(10)}")
    window.protocol("WM_DELETE_WINDOW", lambda: None)  # a stray click must not end the run
    window.attributes("-topmost", True)
    window.lift()
    window.focus_force()
    settle(window, 0.6)
    saved = []
    for key in SCREENSHOT_PAGES:
        window.show_page(key)
        saved.append(grab(window, os.path.join(folder, f"{key}.png")))
    window.show_page("transactions")
    account = next(iter(window.controller.manager.accounts), None)
    dialog = dialogs.AddTransactionDialog(window, window.controller, "expense", account=account)
    dialog.amount_var.set("42.50")
    dialog.category_var.set("Groceries")
    dialog.description_var.set("Weekly shop")
    dialog.attributes("-topmost", True)
    dialog.lift()
    saved.append(grab(window, os.path.join(folder, "add_expense_dialog.png")))
    dialog.close()
    window.attributes("-topmost", False)
    return saved


def main(argv=None):
    args = parse_args(argv)
    headless = bool(args.smoke or args.screenshots)
    enable_dpi_awareness()
    try:
        controller, cleanup = build_controller(args)
    except FinanceError as exc:
        _report_startup_error(exc, headless)
        return 1

    from .main_window import MainWindow

    code = 0
    window = None
    try:
        window = MainWindow(controller, interactive=not headless)
        if args.smoke:
            code = run_smoke(window)
        elif args.screenshots:
            for path in take_screenshots(window, args.screenshots):
                print(path)
        else:
            window.after(300, window.apply_recurring)
            window.mainloop()
    finally:
        try:
            if window is not None and window.winfo_exists():
                window.destroy()
        except Exception:  # noqa: BLE001
            pass
        cleanup()
    return code
