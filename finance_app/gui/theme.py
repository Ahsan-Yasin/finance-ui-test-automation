"""Apple-style (macOS HIG inspired) colours, fonts, DPI scaling and ttk styling."""
import tkinter.font as tkfont
from tkinter import ttk

# ----- surfaces -----
BG = "#F5F5F7"            # window background
CARD = "#FFFFFF"
SIDEBAR = "#EEEEF3"
BORDER = "#E5E5EA"        # hairline around cards
DIVIDER = "#D2D2D7"
GRID = "#ECECF0"          # chart gridlines
FILL = "#E9E9EE"          # secondary button / segmented track
FILL_HOVER = "#DEDEE4"
FILL_PRESSED = "#D2D2D8"
ZEBRA = "#FAFAFC"

# ----- text -----
TEXT = "#1D1D1F"
SECONDARY = "#6E6E73"
TERTIARY = "#8E8E93"
MUTED = SECONDARY

# ----- accent & semantic colours -----
ACCENT = "#007AFF"
ACCENT_HOVER = "#0A6CE0"
ACCENT_PRESSED = "#0058B8"
ACCENT_TINT = "#E3F0FF"
GREEN = "#34C759"
GREEN_TEXT = "#248A3D"
GREEN_TINT = "#E3F7E8"
RED = "#FF3B30"
RED_TEXT = "#D70015"
RED_TINT = "#FFE9E7"
RED_TINT_HOVER = "#FFD9D5"
ORANGE = "#FF9500"
ORANGE_TEXT = "#B25000"
ORANGE_TINT = "#FFF1DC"
INCOME = GREEN_TEXT       # text colour for money in
EXPENSE = RED_TEXT        # text colour for money out
INCOME_FILL = GREEN       # chart fills
EXPENSE_FILL = RED
SELECT = "#E3F0FF"

# categorical chart colours (Apple system colours); the grey one is "Other"
PALETTE = ["#007AFF", "#34C759", "#FF9500", "#FF2D55", "#AF52DE", "#5AC8FA", "#5856D6",
           "#FFCC00"]
OTHER_COLOUR = "#8E8E93"

BASE_FAMILY = "Segoe UI"
SEMI_FAMILY = "Segoe UI Semibold"
_semi_ok = True
_scale = 1.0


def init_theme(root):
    """Measure DPI scaling and pick the best installed fonts."""
    global _scale, _semi_ok, BASE_FAMILY, SEMI_FAMILY
    try:
        _scale = max(1.0, float(root.winfo_fpixels("1i")) / 96.0)
    except Exception:  # pragma: no cover - defensive
        _scale = 1.0
    try:
        families = set(tkfont.families(root))
    except Exception:  # pragma: no cover - defensive
        families = set()
    if families:
        if BASE_FAMILY not in families:
            BASE_FAMILY = "Helvetica"
        _semi_ok = SEMI_FAMILY in families
    return _scale


init_scaling = init_theme


def px(value):
    """Scale a 96-dpi pixel value to the current display."""
    return int(round(value * _scale))


def font(size=10, weight="normal"):
    """('Segoe UI', 10) style tuple; any bold-ish weight maps to semibold."""
    if weight in ("bold", "semibold"):
        if _semi_ok:
            return (SEMI_FAMILY, size)
        return (BASE_FAMILY, size, "bold")
    return (BASE_FAMILY, size)


def apply_style(root):
    """Restyle ttk ("clam") with a flat, light, Apple-like look."""
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=BG)
    # NOTE: do not use "*Font": it would override the ttk style fonts below.
    for cls in ("Label", "Entry", "Text", "Listbox", "Button"):
        root.option_add(f"*{cls}.font", font(11))
    root.option_add("*TCombobox*Listbox.font", font(11))
    root.option_add("*TCombobox*Listbox.background", CARD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
    root.option_add("*Menu.font", font(10))

    style.configure(".", font=font(11), background=BG, foreground=TEXT,
                    bordercolor=BORDER, focuscolor=BG)

    # ----- frames & labels -----
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Card.TLabel", background=CARD, foreground=TEXT)
    style.configure("Muted.TLabel", background=BG, foreground=SECONDARY)
    style.configure("CardMuted.TLabel", background=CARD, foreground=SECONDARY)
    style.configure("Heading.TLabel", background=BG, foreground=TEXT, font=font(24, "bold"))
    style.configure("Sub.TLabel", background=BG, foreground=SECONDARY, font=font(11))
    style.configure("CardTitle.TLabel", background=CARD, foreground=TEXT, font=font(14, "bold"))
    style.configure("Section.TLabel", background=BG, foreground=TEXT, font=font(15, "bold"))
    style.configure("Caption.TLabel", background=CARD, foreground=SECONDARY, font=font(10))
    style.configure("Value.TLabel", background=CARD, foreground=TEXT, font=font(15, "bold"))
    style.configure("Error.TLabel", background=CARD, foreground=RED_TEXT, font=font(10))
    style.configure("Success.TLabel", background=CARD, foreground=GREEN_TEXT, font=font(11, "bold"))
    style.configure("Field.TLabel", background=CARD, foreground=SECONDARY, font=font(10))
    style.configure("Filter.TLabel", background=CARD, foreground=SECONDARY, font=font(10))
    style.configure("Status.TLabel", background=BG, foreground=SECONDARY, font=font(10))

    # ----- text inputs: borderless, the rounded wrapper draws the outline -----
    flat = {"bordercolor": CARD, "lightcolor": CARD, "darkcolor": CARD}
    style.configure("Plain.TEntry", fieldbackground=CARD, foreground=TEXT, borderwidth=0,
                    padding=(px(2), px(5)), insertcolor=TEXT, **flat)
    style.map("Plain.TEntry", fieldbackground=[("disabled", CARD)],
              foreground=[("disabled", TERTIARY)],
              bordercolor=[("focus", CARD)], lightcolor=[("focus", CARD)],
              darkcolor=[("focus", CARD)])
    style.configure("Plain.TCombobox", fieldbackground=CARD, background=CARD, foreground=TEXT,
                    arrowcolor=SECONDARY, borderwidth=0, padding=(px(2), px(5)),
                    arrowsize=px(14), selectbackground=CARD, selectforeground=TEXT, **flat)
    style.map("Plain.TCombobox",
              fieldbackground=[("readonly", CARD), ("disabled", CARD)],
              foreground=[("disabled", TERTIARY)],
              background=[("active", CARD), ("readonly", CARD)],
              selectbackground=[("readonly", CARD)],
              selectforeground=[("readonly", TEXT)],
              bordercolor=[("focus", CARD)], lightcolor=[("focus", CARD)],
              darkcolor=[("focus", CARD)], arrowcolor=[("active", ACCENT)])
    style.configure("Plain.TSpinbox", fieldbackground=CARD, arrowcolor=SECONDARY, borderwidth=0,
                    padding=(px(2), px(5)), **flat)
    style.map("Plain.TSpinbox", bordercolor=[("focus", CARD)], lightcolor=[("focus", CARD)],
              darkcolor=[("focus", CARD)])

    # ----- treeview -----
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure("Treeview", rowheight=px(34), background=CARD, fieldbackground=CARD,
                    foreground=TEXT, borderwidth=0, relief="flat", font=font(11))
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", TEXT)])
    style.configure("Treeview.Heading", background=CARD, foreground=SECONDARY,
                    font=font(10), relief="flat", padding=(px(12), px(9)), borderwidth=0)
    style.map("Treeview.Heading", background=[("active", ZEBRA)])

    # ----- scrollbars -----
    for orient in ("Vertical", "Horizontal"):
        name = f"{orient}.TScrollbar"
        style.configure(name, background="#C7C7CC", troughcolor=CARD, bordercolor=CARD,
                        lightcolor="#C7C7CC", darkcolor="#C7C7CC", arrowcolor=CARD,
                        gripcount=0, relief="flat", arrowsize=px(10))
        style.map(name, background=[("active", TERTIARY), ("pressed", SECONDARY)],
                  lightcolor=[("active", TERTIARY)], darkcolor=[("active", TERTIARY)])

    style.configure("TSeparator", background=DIVIDER)
    return style
