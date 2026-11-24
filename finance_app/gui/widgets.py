"""Apple-style building blocks drawn on Canvas: rounded cards, pill buttons,
segmented controls, fields, progress bars, nav items and a few helpers."""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from finance_app.formatting import month_label

from . import theme
from .data import shift_month
from .theme import font, px

# ======================================================================
# Anti-aliased rounded rectangles (drawn with Pillow, 4x supersampled)
# ======================================================================
_SS = 4
_image_cache = {}


def rounded_pil(width, height, radius, layers, bg):
    """``layers`` = [(inset_px, colour), ...] drawn outside-in as rounded rects."""
    width, height = max(2, int(width)), max(2, int(height))
    key = (width, height, radius, tuple(layers), bg)
    cached = _image_cache.get(key)
    if cached is not None:
        return cached
    if len(_image_cache) > 400:
        _image_cache.clear()
    image = Image.new("RGB", (width * _SS, height * _SS), bg)
    draw = ImageDraw.Draw(image)
    for inset, colour in layers:
        x0, y0 = inset * _SS, inset * _SS
        x1, y1 = (width - inset) * _SS - 1, (height - inset) * _SS - 1
        if x1 <= x0 or y1 <= y0:
            continue
        r = max(0, min(radius - inset, (y1 - y0) / (2 * _SS), (x1 - x0) / (2 * _SS))) * _SS
        draw.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=colour)
    image = image.resize((width, height), Image.LANCZOS)
    _image_cache[key] = image
    return image


def photo(master, pil_image):
    return ImageTk.PhotoImage(pil_image, master=master)


def bg_of(widget):
    """Best-effort background colour of a tk or ttk widget."""
    try:
        return widget.cget("bg")
    except tk.TclError:
        pass
    try:
        name = widget.cget("style") or widget.winfo_class()
        return ttk.Style(widget).lookup(name, "background") or theme.BG
    except Exception:  # pragma: no cover - defensive
        return theme.BG


# ======================================================================
# Cards and headers
# ======================================================================
class Card(tk.Frame):
    """A white rounded panel with a hairline border. Put children in ``.inner``."""

    def __init__(self, parent, padding=16, bg=None, radius=12, **kw):
        outer = bg or bg_of(parent)
        super().__init__(parent, bg=outer, **kw)
        self._radius = radius
        self._outer = outer
        self._canvas = tk.Canvas(self, bg=outer, highlightthickness=0, bd=0)
        self._canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.inner = tk.Frame(self, bg=theme.CARD)
        self.inner.pack(fill="both", expand=True, padx=px(padding), pady=px(padding))
        tk.Misc.lower(self._canvas)
        self._img = None
        self._selected = False
        self._size = (0, 0)
        self.bind("<Configure>", self._on_configure)

    def set_selected(self, selected):
        self._selected = bool(selected)
        self._redraw(*self._size)

    def _on_configure(self, event):
        self._redraw(event.width, event.height)

    def _redraw(self, width, height):
        self._size = (width, height)
        if width < 4 or height < 4:
            return
        layers = [(0, theme.BORDER), (1, theme.CARD)]
        if self._selected:
            layers = [(0, theme.ACCENT), (px(2), theme.CARD)]
        image = rounded_pil(width, height, px(self._radius), layers, self._outer)
        self._img = photo(self._canvas, image)
        self._canvas.delete("bg")
        self._canvas.create_image(0, 0, image=self._img, anchor="nw", tags="bg")


class PageHeader(ttk.Frame):
    """Large title, subtitle and a slot for action buttons on the right."""

    def __init__(self, parent, title, subtitle=""):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        texts = ttk.Frame(self)
        texts.grid(row=0, column=0, sticky="w")
        ttk.Label(texts, text=title, style="Heading.TLabel").pack(anchor="w")
        self.subtitle = ttk.Label(texts, text=subtitle, style="Sub.TLabel")
        self.subtitle.pack(anchor="w")
        self.actions = ttk.Frame(self)
        self.actions.grid(row=0, column=1, sticky="e")

    def add_action(self, text, command, variant="secondary"):
        button = PillButton(self.actions, text, command, variant=variant)
        button.pack(side="left", padx=(px(8), 0))
        return button


# ======================================================================
# Buttons and segmented controls
# ======================================================================
class PillButton(tk.Canvas):
    """A fully rounded button with hover / pressed / keyboard-focus feedback."""

    VARIANTS = {
        # fill, hover, pressed, text, disabled-fill, disabled-text
        "primary": (theme.ACCENT, theme.ACCENT_HOVER, theme.ACCENT_PRESSED, "#FFFFFF",
                    "#A8CEFF", "#FFFFFF"),
        "secondary": (theme.FILL, theme.FILL_HOVER, theme.FILL_PRESSED, theme.TEXT,
                      "#F0F0F4", theme.TERTIARY),
        "danger": (theme.RED_TINT, theme.RED_TINT_HOVER, "#FFC7C1", theme.RED_TEXT,
                   "#F7F0F0", "#C9A9A6"),
        "plain": (None, theme.ACCENT_TINT, "#CFE4FF", theme.ACCENT, None, theme.TERTIARY),
    }

    def __init__(self, parent, text, command=None, variant="secondary", small=False, bg=None):
        self._bg = bg or bg_of(parent)
        self._margin = px(3)
        self._text = text
        self.command = command
        self.variant = variant
        self._small = small
        self._hover = self._pressed = self._focused = False
        self._disabled = False
        self._font = font(10 if small else 11, "bold" if variant == "primary" else "normal")
        self._img = None
        super().__init__(parent, bg=self._bg, highlightthickness=0, bd=0, takefocus=1)
        self._resize()
        self.bind("<Enter>", lambda _e: self._set(hover=True))
        self.bind("<Leave>", lambda _e: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda _e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda _e: self._set(focused=True))
        self.bind("<FocusOut>", lambda _e: self._set(focused=False))
        self.bind("<space>", lambda _e: self.invoke())
        self.bind("<Return>", self._return)

    # ----- geometry & drawing -----
    def _resize(self):
        measure = tkfont.Font(font=self._font).measure(self._text)
        padx = px(12 if self._small else 18)
        self._bw = measure + 2 * padx + 2 * self._margin
        self._h = px(28 if self._small else 34) + 2 * self._margin
        tk.Canvas.configure(self, width=self._bw, height=self._h)
        self._draw()

    def _draw(self):
        fill, hover, pressed, text_colour, dis_fill, dis_text = self.VARIANTS[self.variant]
        if self._disabled:
            fill, colour = dis_fill, dis_text
        else:
            colour = text_colour
            if self._pressed:
                fill = pressed
            elif self._hover:
                fill = hover
        m = self._margin
        layers = []
        if self._focused and not self._disabled:
            layers += [(0, theme.ACCENT), (px(2), self._bg)]
        if fill is not None:
            layers.append((m, fill))
        self.delete("all")
        if layers:
            self._img = photo(self, rounded_pil(self._bw, self._h, self._h // 2, layers, self._bg))
            self.create_image(0, 0, image=self._img, anchor="nw")
        self.create_text(self._bw / 2, self._h / 2, text=self._text, fill=colour, font=self._font)

    def _set(self, **flags):
        for name, value in flags.items():
            setattr(self, f"_{name}", value)
        if self.winfo_exists():
            self._draw()

    # ----- behaviour -----
    def _release(self, event):
        was_pressed = self._pressed
        self._set(pressed=False)
        if was_pressed and 0 <= event.x <= self._bw and 0 <= event.y <= self._h:
            self.invoke()

    def _return(self, _event):
        self.invoke()
        return "break"

    def invoke(self):
        if not self._disabled and self.command:
            return self.command()
        return None

    def state(self, spec=None):
        if spec is None:
            return ("disabled",) if self._disabled else ()
        for item in spec:
            if item == "disabled":
                self._disabled = True
            elif item == "!disabled":
                self._disabled = False
        self._draw()
        return None

    def configure(self, cnf=None, **kw):
        if cnf:
            kw.update(cnf)
        if "text" in kw:
            self._text = kw.pop("text")
            self._resize()
        if "command" in kw:
            self.command = kw.pop("command")
        if "state" in kw:
            self._disabled = kw.pop("state") == "disabled"
            self._draw()
        if kw:
            return tk.Canvas.configure(self, **kw)
        return None

    config = configure


class SegmentedControl(tk.Canvas):
    """iOS-style segmented control bound to an optional StringVar."""

    def __init__(self, parent, options, variable=None, command=None, bg=None, min_width=64):
        self._bg = bg or bg_of(parent)
        self.options = list(options)
        self.command = command
        self._font = font(10)
        self._font_sel = font(10, "bold")
        meas = tkfont.Font(font=self._font_sel)
        self._seg_w = max(px(min_width), max(meas.measure(o) for o in self.options) + px(28))
        self._h = px(32)
        self._pad = px(2)
        super().__init__(parent, bg=self._bg, highlightthickness=0, bd=0, takefocus=1,
                         width=self._seg_w * len(self.options) + 2 * self._pad + 2 * px(2),
                         height=self._h + 2 * px(2))
        self._focused = False
        self.var = variable or tk.StringVar(value=self.options[0])
        if self.var.get() not in self.options:
            self.var.set(self.options[0])
        self._trace = self.var.trace_add("write", lambda *_a: self._draw())
        self._img = self._img_sel = None
        self.bind("<Button-1>", self._click)
        self.bind("<Destroy>", self._destroyed)
        self.bind("<FocusIn>", lambda _e: self._focus(True))
        self.bind("<FocusOut>", lambda _e: self._focus(False))
        self.bind("<Left>", lambda _e: self._move(-1))
        self.bind("<Right>", lambda _e: self._move(1))
        self._draw()

    def _focus(self, value):
        self._focused = value
        self._draw()

    def _move(self, delta):
        index = self.options.index(self.var.get()) + delta
        if 0 <= index < len(self.options):
            self.var.set(self.options[index])
            if self.command:
                self.command(self.options[index])

    def _destroyed(self, event):
        if event.widget is self:
            try:
                self.var.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass

    @property
    def value(self):
        return self.var.get()

    def set(self, value):
        self.var.set(value)

    def _draw(self):
        self.delete("all")
        total_w = self._seg_w * len(self.options) + 2 * self._pad
        ring = px(2)
        layers = [(ring, theme.FILL)]
        if self._focused:
            layers = [(0, theme.ACCENT), (px(2), self._bg), (ring, theme.FILL)]
        self._img = photo(self, rounded_pil(total_w + 2 * ring, self._h + 2 * ring, (self._h + 2 * ring) // 2,
                                            layers, self._bg))
        self.create_image(0, 0, image=self._img, anchor="nw")
        current = self.var.get()
        for i, option in enumerate(self.options):
            x0 = ring + self._pad + i * self._seg_w
            cx = x0 + self._seg_w / 2
            if option == current:
                pill = rounded_pil(self._seg_w, self._h - 2 * self._pad, (self._h - 2 * self._pad) // 2,
                                   [(0, "#D6D6DB"), (1, "#FFFFFF")], theme.FILL)
                self._img_sel = photo(self, pill)
                self.create_image(x0, ring + self._pad, image=self._img_sel, anchor="nw")
            self.create_text(cx, ring + self._h / 2, text=option, font=self._font_sel if option == current else self._font,
                             fill=theme.TEXT if option == current else theme.SECONDARY)

    def _click(self, event):
        index = int((event.x - px(2) - self._pad) // self._seg_w)
        if 0 <= index < len(self.options) and self.options[index] != self.var.get():
            self.var.set(self.options[index])
            if self.command:
                self.command(self.options[index])


class MonthSelector(tk.Canvas):
    """A pill with previous / next arrows around a "March 2026" label."""

    def __init__(self, parent, year, month, on_change, bg=None):
        self._bg = bg or bg_of(parent)
        self.on_change = on_change
        self._bw, self._h = px(236), px(34)
        super().__init__(parent, bg=self._bg, highlightthickness=0, bd=0, takefocus=1,
                         width=self._bw, height=self._h)
        self._focused = False
        self.bind("<FocusIn>", lambda _e: self._focus(True))
        self.bind("<FocusOut>", lambda _e: self._focus(False))
        self.bind("<Left>", lambda _e: self.step(-1))
        self.bind("<Right>", lambda _e: self.step(1))
        self.year, self.month = year, month
        self._hover = None
        self._img = None
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self._draw()

    def set(self, year, month):
        self.year, self.month = year, month
        self._draw()

    def step(self, delta):
        year, month = shift_month(self.year, self.month, delta)
        self.set(year, month)
        self.on_change(year, month)

    def _focus(self, value):
        self._focused = value
        self._draw()

    def _zone(self, x):
        if x < px(44):
            return -1
        if x > self._bw - px(44):
            return 1
        return 0

    def _motion(self, event):
        self._set_hover(self._zone(event.x) or None)

    def _set_hover(self, zone):
        if zone != self._hover:
            self._hover = zone
            self._draw()

    def _click(self, event):
        zone = self._zone(event.x)
        if zone:
            self.step(zone)

    def _draw(self):
        self.delete("all")
        layers = [(0, theme.FILL)]
        if self._focused:
            layers = [(0, theme.ACCENT), (px(2), self._bg), (px(3), theme.FILL)]
        self._img = photo(self, rounded_pil(self._bw, self._h, self._h // 2, layers, self._bg))
        self.create_image(0, 0, image=self._img, anchor="nw")
        for zone, x, glyph in ((-1, px(22), "‹"), (1, self._bw - px(22), "›")):
            colour = theme.ACCENT if self._hover == zone else theme.SECONDARY
            self.create_text(x, self._h / 2 - px(2), text=glyph, fill=colour, font=font(18, "bold"))
        self.create_text(self._bw / 2, self._h / 2, text=month_label(self.year, self.month),
                         fill=theme.TEXT, font=font(11, "bold"))


# ======================================================================
# Text fields
# ======================================================================
class Field(tk.Frame):
    """A rounded text field (Entry, Combobox or Spinbox) with a blue focus ring.

    The real ttk widget is ``.widget``; use it for ``bind`` / ``configure``.
    """

    def __init__(self, parent, variable=None, values=None, readonly=False, width=30,
                 spin=None, bg=None, justify="left"):
        self._bg = bg or bg_of(parent)
        super().__init__(parent, bg=self._bg)
        self._focused = False
        self._disabled = False
        self._canvas = tk.Canvas(self, bg=self._bg, highlightthickness=0, bd=0)
        self._canvas.place(x=0, y=0, relwidth=1, relheight=1)
        if values is not None:
            self.widget = ttk.Combobox(self, textvariable=variable, values=list(values),
                                       state="readonly" if readonly else "normal",
                                       style="Plain.TCombobox", width=width, font=font(11))
        elif spin is not None:
            self.widget = ttk.Spinbox(self, textvariable=variable, from_=spin[0], to=spin[1],
                                      style="Plain.TSpinbox", width=width, font=font(11))
        else:
            self.widget = ttk.Entry(self, textvariable=variable, style="Plain.TEntry",
                                    width=width, font=font(11), justify=justify)
        self.widget.pack(fill="x", padx=px(11), pady=px(3))
        tk.Misc.lower(self._canvas)
        self._img = None
        self.widget.bind("<FocusIn>", lambda _e: self._focus(True), add="+")
        self.widget.bind("<FocusOut>", lambda _e: self._focus(False), add="+")
        self.bind("<Configure>", lambda _e: self._draw())

    def _focus(self, value):
        self._focused = value
        self._draw()

    def set_enabled(self, enabled):
        self._disabled = not enabled
        self.widget.configure(state="normal" if enabled else "disabled")
        self._draw()

    def focus_set(self):
        self.widget.focus_set()

    def focus_force(self):
        self.widget.focus_force()

    def _draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        if self._focused:
            layers = [(0, theme.ACCENT), (px(2), theme.CARD)]
        else:
            layers = [(0, theme.DIVIDER), (1, "#F2F2F5" if self._disabled else theme.CARD)]
        self._img = photo(self._canvas, rounded_pil(w, h, px(8), layers, self._bg))
        self._canvas.delete("bg")
        self._canvas.create_image(0, 0, image=self._img, anchor="nw", tags="bg")


# ======================================================================
# Stats, progress, empty states
# ======================================================================
class Badge(tk.Canvas):
    """A tinted circle holding a short glyph."""

    def __init__(self, parent, glyph, fg, tint, size=34, bg=theme.CARD):
        s = px(size)
        super().__init__(parent, width=s, height=s, bg=bg, highlightthickness=0, bd=0)
        self._img = photo(self, rounded_pil(s, s, s // 2, [(0, tint)], bg))
        self.create_image(0, 0, image=self._img, anchor="nw")
        self.create_text(s / 2, s / 2 - px(1), text=glyph, fill=fg, font=font(13, "bold"))


class StatCard(Card):
    """A KPI tile: caption + badge, big value(s) and a coloured sub-line."""

    def __init__(self, parent, title, glyph="", fg=theme.ACCENT, tint=theme.ACCENT_TINT):
        super().__init__(parent, padding=14)
        top = tk.Frame(self.inner, bg=theme.CARD)
        top.pack(fill="x")
        tk.Label(top, text=title, bg=theme.CARD, fg=theme.SECONDARY, font=font(11)).pack(side="left")
        if glyph:
            Badge(top, glyph, fg, tint, size=30).pack(side="right")
        self.value_box = tk.Frame(self.inner, bg=theme.CARD)
        self.value_box.pack(anchor="w", fill="x", pady=(px(2), px(0)))
        self.sub = tk.Label(self.inner, text="", bg=theme.CARD, fg=theme.SECONDARY,
                            font=font(10), anchor="w")
        self.sub.pack(anchor="w", fill="x", pady=(px(2), 0))
        self._values = []
        self._big = True
        self.value_box.bind("<Configure>", self._fit)

    def set(self, values, sub="", sub_colour=theme.SECONDARY, value_colour=theme.TEXT):
        """``values`` is a list of strings (one per line; a single line is shown big)."""
        for widget in self._values:
            widget.destroy()
        self._values = []
        big = len(values) <= 1
        for text in values or ["-"]:
            label = tk.Label(self.value_box, text=text, bg=theme.CARD, fg=value_colour,
                             font=font(26 if big else 15, "bold"), anchor="w")
            label.pack(anchor="w")
            self._values.append(label)
        self._big = big
        self.sub.configure(text=sub, fg=sub_colour)
        self._fit()

    def _fit(self, _event=None):
        """Shrink the big number until it fits the card width."""
        available = self.value_box.winfo_width() - px(4)
        if available < px(40):
            return
        top = 26 if self._big else 15
        for label in self._values:
            size = top
            while size > 14 and tkfont.Font(font=font(size, "bold")).measure(label.cget("text")) > available:
                size -= 1
            label.configure(font=font(size, "bold"))


class ProgressBar(tk.Canvas):
    """A thin rounded progress bar (green / orange / red by state)."""

    COLOURS = {"ok": theme.GREEN, "warn": theme.ORANGE, "over": theme.RED}

    def __init__(self, parent, height=8, bg=theme.CARD, **kw):
        super().__init__(parent, height=px(height), bg=bg, highlightthickness=0, **kw)
        self._thick = px(height)
        self.ratio = 0.0
        self.state = "ok"
        self.bind("<Configure>", lambda _e: self.redraw())

    def set(self, ratio, state="ok"):
        self.ratio, self.state = ratio, state
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        t = self._thick
        y = h / 2
        self.create_line(t / 2, y, w - t / 2, y, width=t, capstyle="round", fill=theme.FILL)
        if self.ratio > 0:
            end = max(t / 2 + 1, min(self.ratio, 1.0) * (w - t / 2))
            self.create_line(t / 2, y, end, y, width=t, capstyle="round",
                             fill=self.COLOURS.get(self.state, theme.GREEN))


class EmptyState(ttk.Frame):
    """A friendly centered message with an optional call-to-action."""

    def __init__(self, parent, title, message, button_text=None, command=None, glyph="✦"):
        super().__init__(parent, style="Card.TFrame")
        inner = ttk.Frame(self, style="Card.TFrame")
        inner.pack(expand=True, pady=px(40))
        Badge(inner, glyph, theme.ACCENT, theme.ACCENT_TINT, size=56).pack(pady=(0, px(10)))
        ttk.Label(inner, text=title, style="CardTitle.TLabel").pack()
        ttk.Label(inner, text=message, style="CardMuted.TLabel", justify="center",
                  wraplength=px(420)).pack(pady=(px(4), px(14)))
        if button_text:
            PillButton(inner, button_text, command, variant="primary").pack()


# ======================================================================
# Scrolling and tables
# ======================================================================
class ScrollFrame(ttk.Frame):
    """A vertically scrolling frame; the scrollbar only shows when needed."""

    def __init__(self, parent, bg=theme.BG):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.body = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._on_body)
        self.canvas.bind("<Configure>", self._on_canvas)
        self.bind("<Enter>", self._bind_wheel)
        self.bind("<Leave>", self._unbind_wheel)
        self._scroll_visible = False

    def _on_body(self, _event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._update_scrollbar()

    def _on_canvas(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)
        self._update_scrollbar()

    def _update_scrollbar(self):
        needed = self.body.winfo_reqheight() > self.canvas.winfo_height() + 1
        if needed and not self._scroll_visible:
            self.scroll.grid(row=0, column=1, sticky="ns")
            self._scroll_visible = True
        elif not needed and self._scroll_visible:
            self.scroll.grid_remove()
            self._scroll_visible = False
            self.canvas.yview_moveto(0)

    def _bind_wheel(self, _event):
        self.canvas.bind_all("<MouseWheel>", self._wheel)

    def _unbind_wheel(self, _event):
        self.canvas.unbind_all("<MouseWheel>")

    def _wheel(self, event):
        if self._scroll_visible:
            self.canvas.yview_scroll(int(-event.delta / 120) * 2, "units")


class DataTree(ttk.Frame):
    """A Treeview with a scrollbar, soft zebra stripes and money-coloured tags."""

    def __init__(self, parent, columns, selectmode="extended"):
        """``columns`` is a list of (key, heading, width, anchor, stretch)."""
        super().__init__(parent, style="Card.TFrame")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        keys = [c[0] for c in columns]
        self.tree = ttk.Treeview(self, columns=keys, show="headings", selectmode=selectmode)
        for key, heading, width, anchor, stretch in columns:
            self.tree.heading(key, text=heading, anchor=anchor)
            self.tree.column(key, width=px(width), minwidth=px(50), anchor=anchor, stretch=stretch)
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.scroll.grid(row=0, column=1, sticky="ns")
        self.tree.tag_configure("even", background=theme.CARD)
        self.tree.tag_configure("odd", background=theme.ZEBRA)
        self.tree.tag_configure("income", foreground=theme.INCOME)
        self.tree.tag_configure("expense", foreground=theme.TEXT)
        self.tree.tag_configure("transfer", foreground=theme.SECONDARY)

    def clear(self):
        self.tree.delete(*self.tree.get_children())

    def add(self, iid, values, tag=None):
        count = len(self.tree.get_children())
        tags = ("odd" if count % 2 else "even",)
        if tag:
            tags += (tag,)
        self.tree.insert("", "end", iid=iid, values=values, tags=tags)

    def selection(self):
        return list(self.tree.selection())


# ======================================================================
# Sidebar navigation
# ======================================================================
def draw_icon(canvas, name, cx, cy, colour, tag="icon"):
    """Small hand-drawn line icons (18x18) so no icon font is needed."""
    s = px(9)
    w = max(2, px(2))
    kw = {"tags": tag}
    if name == "dashboard":
        g = px(2)
        for dx in (-1, 1):
            for dy in (-1, 1):
                x0 = cx + (0 if dx > 0 else -s) + (g if dx > 0 else 0)
                y0 = cy + (0 if dy > 0 else -s) + (g if dy > 0 else 0)
                x1 = x0 + s - g
                y1 = y0 + s - g
                canvas.create_rectangle(x0, y0, x1, y1, fill=colour, outline=colour, **kw)
    elif name == "transactions":
        canvas.create_line(cx - s, cy - px(3), cx + s, cy - px(3), width=w, fill=colour,
                           arrow="last", arrowshape=(px(6), px(7), px(3)), **kw)
        canvas.create_line(cx + s, cy + px(4), cx - s, cy + px(4), width=w, fill=colour,
                           arrow="last", arrowshape=(px(6), px(7), px(3)), **kw)
    elif name == "accounts":
        canvas.create_rectangle(cx - s, cy - px(6), cx + s, cy + px(6), outline=colour, width=w, **kw)
        canvas.create_line(cx - s, cy - px(2), cx + s, cy - px(2), width=w, fill=colour, **kw)
        canvas.create_line(cx - px(5), cy + px(3), cx - px(1), cy + px(3), width=w, fill=colour, **kw)
    elif name == "budgets":
        canvas.create_oval(cx - s, cy - s, cx + s, cy + s, outline=colour, width=w, **kw)
        canvas.create_arc(cx - s + w, cy - s + w, cx + s - w, cy + s - w, start=90, extent=-210,
                          style="pieslice", fill=colour, outline=colour, **kw)
    elif name == "recurring":
        canvas.create_arc(cx - s + 1, cy - s + 1, cx + s - 1, cy + s - 1, start=60, extent=280,
                          style="arc", outline=colour, width=w, **kw)
        canvas.create_polygon(cx + px(4), cy - s - px(1), cx + px(10), cy - px(2), cx + px(1), cy - px(3),
                              fill=colour, outline=colour, **kw)
    else:  # pragma: no cover - unknown icon
        canvas.create_oval(cx - s, cy - s, cx + s, cy + s, outline=colour, width=w, **kw)


class NavItem(tk.Canvas):
    """A sidebar row; the active one gets a light-blue rounded pill."""

    def __init__(self, parent, text, icon, hint, command):
        self._h = px(40)
        super().__init__(parent, bg=theme.SIDEBAR, highlightthickness=0, bd=0, height=self._h,
                         width=px(200), cursor="hand2", takefocus=1)
        self._focused = False
        self.bind("<FocusIn>", lambda _e: self._focus(True))
        self.bind("<FocusOut>", lambda _e: self._focus(False))
        self.bind("<Return>", lambda _e: self.command())
        self.bind("<space>", lambda _e: self.command())
        self.text, self.icon, self.hint, self.command = text, icon, hint, command
        self.active = False
        self._hover = False
        self._img = None
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", lambda _e: self.command())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))

    def set_active(self, active):
        self.active = active
        self._draw()

    def _focus(self, value):
        self._focused = value
        self._draw()

    def _set_hover(self, value):
        self._hover = value
        self._draw()

    def _draw(self):
        w = self.winfo_width()
        if w < 10:
            return
        self.delete("all")
        if self.active or self._hover or self._focused:
            tint = theme.ACCENT_TINT if self.active else "#E2E2E8"
            layers = [(0, tint)]
            if self._focused:
                layers = [(0, theme.ACCENT), (px(2), tint)]
            self._img = photo(self, rounded_pil(w - 2 * px(10), self._h - px(4), px(10),
                                                layers, theme.SIDEBAR))
            self.create_image(px(10), px(2), image=self._img, anchor="nw")
        colour = theme.ACCENT if self.active else theme.TEXT
        draw_icon(self, self.icon, px(34), self._h / 2, theme.ACCENT if self.active else theme.SECONDARY)
        self.create_text(px(54), self._h / 2, text=self.text, anchor="w", fill=colour,
                         font=font(11, "bold" if self.active else "normal"))
        self.create_text(w - px(22), self._h / 2, text=self.hint, anchor="e",
                         fill=theme.ACCENT if self.active else theme.SECONDARY, font=font(10))
