"""Canvas charts. The geometry maths is in pure functions (no Tk needed)."""
import math
import tkinter as tk
import tkinter.font as tkfont
from collections import namedtuple

from finance_app.formatting import format_money

from . import theme
from .theme import px

# ======================================================================
# Pure geometry helpers
# ======================================================================
BarRect = namedtuple("BarRect", "index kind x0 y0 x1 y1 value")


def donut_slices(items, max_slices=8, palette=None):
    """Turn ``[(label, value), ...]`` into ``[(label, value, start, extent, colour)]``.

    Angles are in degrees, Tk style (counter-clockwise from 3 o'clock). The first
    (largest) slice starts at 12 o'clock and the rest follow clockwise. Values
    that are not positive are dropped and anything beyond ``max_slices`` is
    merged into a grey "Other" slice. The extents always add up to 360.
    """
    palette = palette or theme.PALETTE
    cleaned = [(str(label), float(value)) for label, value in items if value and value > 0]
    cleaned.sort(key=lambda item: -item[1])
    total = sum(value for _, value in cleaned)
    if total <= 0:
        return []
    if len(cleaned) > max_slices:
        head = cleaned[: max_slices - 1]
        other = round(sum(value for _, value in cleaned[max_slices - 1:]), 2)
        cleaned = head + [("Other", other)]
    slices = []
    cumulative = 0.0
    for index, (label, value) in enumerate(cleaned):
        extent = value / total * 360.0
        is_last = index == len(cleaned) - 1
        if is_last:
            extent = 360.0 - cumulative
        start = 90.0 - cumulative - extent
        colour = theme.OTHER_COLOUR if label == "Other" and is_last and len(cleaned) > 1 \
            else palette[index % len(palette)]
        slices.append((label, value, start, extent, colour))
        cumulative += extent
    return slices


def nice_scale(max_value, intervals=4):
    """Return ``(ceiling, step)`` with a round step so ``ceiling`` >= max_value."""
    if not max_value or max_value <= 0 or not math.isfinite(max_value):
        return 1.0, 1.0 / intervals
    raw = max_value / intervals
    exponent = math.floor(math.log10(raw))
    base = 10.0 ** exponent
    fraction = raw / base
    for candidate in (1, 2, 2.5, 5, 10):
        if fraction <= candidate + 1e-9:
            step = candidate * base
            break
    ceiling = math.ceil(max_value / step - 1e-9) * step
    return round(ceiling, 6), round(step, 6)


def short_number(value):
    """Compact axis label: 0, 950, 1.2k, 3M."""
    value = float(value)
    magnitude = abs(value)
    if magnitude >= 1_000_000:
        text = f"{value / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    elif magnitude >= 1_000:
        text = f"{value / 1_000:.1f}".rstrip("0").rstrip(".") + "k"
    else:
        text = f"{value:.0f}"
    return text


def rounded_top_points(x0, y0, x1, y1, radius=4.0, steps=4):
    """Polygon points for a bar with rounded top corners (flat bottom)."""
    height, width = y1 - y0, x1 - x0
    r = max(0.0, min(radius, width / 2.0, height))
    if r < 1.0:
        return [x0, y1, x0, y0, x1, y0, x1, y1]
    pts = [x0, y1, x0, y0 + r]
    for i in range(1, steps + 1):  # top-left corner
        a = math.pi / 2 * i / steps
        pts += [x0 + r - r * math.cos(a), y0 + r - r * math.sin(a)]
    for i in range(0, steps):  # top-right corner
        a = math.pi / 2 * i / steps
        pts += [x1 - r + r * math.sin(a), y0 + r - r * math.cos(a)]
    pts += [x1, y0 + r, x1, y1]
    return pts


def bar_layout(series, width, height, margins=(52, 14, 12, 28), group_fill=0.62):
    """Compute rectangles for a grouped income/expense bar chart.

    ``series`` is a list of dicts with ``income``, ``expenses`` and ``label``.
    Returns a dict with ``plot`` (x0, y0, x1, y1), ``ceiling``, ``step``,
    ``ticks`` [(value, y)], ``bars`` [BarRect] and ``labels`` [(x, label)].
    """
    left, top, right, bottom = margins
    x0, y0 = left, top
    x1, y1 = max(left + 1, width - right), max(top + 1, height - bottom)
    plot_w, plot_h = x1 - x0, y1 - y0
    peak = max([max(s["income"], s["expenses"]) for s in series] or [0])
    ceiling, step = nice_scale(peak)

    def y_of(value):
        return y1 - (value / ceiling) * plot_h

    ticks = []
    count = int(round(ceiling / step))
    for i in range(count + 1):
        value = i * step
        ticks.append((value, y_of(value)))

    bars, labels = [], []
    n = len(series)
    if n:
        group_w = plot_w / n
        bar_w = min(group_w * group_fill / 2.0, 34.0)
        gap = max(2.0, bar_w * 0.12)
        for i, item in enumerate(series):
            centre = x0 + group_w * (i + 0.5)
            labels.append((centre, item.get("label", "")))
            for kind, offset in (("income", -bar_w - gap / 2.0), ("expenses", gap / 2.0)):
                value = item[kind]
                top_y = y_of(value)
                if value > 0:
                    top_y = min(top_y, y1 - 2)
                bars.append(BarRect(i, kind, centre + offset, top_y,
                                    centre + offset + bar_w, y1, value))
    return {"plot": (x0, y0, x1, y1), "ceiling": ceiling, "step": step,
            "ticks": ticks, "bars": bars, "labels": labels}


# ======================================================================
# Canvas widgets
# ======================================================================
def fit_text(fnt, text, max_width):
    """Shorten ``text`` with an ellipsis so it is at most ``max_width`` pixels wide."""
    if max_width <= 0 or fnt.measure(text) <= max_width:
        return text
    while len(text) > 1 and fnt.measure(text + "…") > max_width:
        text = text[:-1]
    return text + "…"


class _BaseChart(tk.Canvas):
    def __init__(self, parent, height=230, **kw):
        super().__init__(parent, height=px(height), bg=theme.CARD, highlightthickness=0, **kw)
        self.bind("<Configure>", lambda _e: self.redraw())

    def redraw(self):  # pragma: no cover - overridden
        raise NotImplementedError

    def _empty(self, title, hint=""):
        w, h = self.winfo_width(), self.winfo_height()
        self.create_text(w / 2, h / 2 - (px(10) if hint else 0), text=title,
                         fill=theme.MUTED, font=theme.font(11, "bold"))
        if hint:
            self.create_text(w / 2, h / 2 + px(12), text=hint, fill=theme.MUTED,
                             font=theme.font(10))


class DonutChart(_BaseChart):
    """A ring chart with a legend on the right."""

    def __init__(self, parent, **kw):
        super().__init__(parent, **kw)
        self.items = []
        self.currency = "USD"
        self.slices = []

    def set_data(self, items, currency="USD"):
        self.items = list(items)
        self.currency = currency
        self.slices = donut_slices(self.items)
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 20:
            return
        if not self.slices:
            self._empty("No expenses this month", "Add an expense to see the breakdown")
            return
        total = sum(s[1] for s in self.slices)
        pad = px(10)
        diameter = min(h - 2 * pad, int(w * 0.37), px(200))
        cx0 = pad + px(6)
        cy0 = (h - diameter) / 2
        ring = max(px(10), int(diameter * 0.09))
        inset = ring / 2.0
        box = (cx0 + inset, cy0 + inset, cx0 + diameter - inset, cy0 + diameter - inset)
        for i, (label, value, start, extent, colour) in enumerate(self.slices):
            tag = f"slice{i}"
            if len(self.slices) == 1:
                self.create_oval(*box, outline=colour, width=ring, tags=(tag,))
            else:
                # a hairline gap between slices keeps the ring crisp
                gap = 0.8 if extent > 3 else 0
                self.create_arc(*box, start=start + gap / 2, extent=max(extent - gap, 0.2),
                                style=tk.ARC, outline=colour, width=ring, tags=(tag,))
            self.tag_bind(tag, "<Enter>", lambda _e, i=i: self._focus(i))
            self.tag_bind(tag, "<Leave>", lambda _e: self._focus(None))
        self._cx = cx0 + diameter / 2
        self._cy = cy0 + diameter / 2
        self._total = total
        self._centre = self.create_text(self._cx, self._cy - px(9), text=format_money(total, self.currency),
                                        fill=theme.TEXT, font=theme.font(13, "bold"))
        self._caption = self.create_text(self._cx, self._cy + px(11), text="this month",
                                         fill=theme.MUTED, font=theme.font(10))
        # legend: dot, label (truncated to fit), amount and share
        lx = cx0 + diameter + px(20)
        row_h = px(23)
        rows = len(self.slices)
        ly = max(pad, (h - rows * row_h) / 2)
        right = w - px(12)
        pct_w = 0
        amount_font = tkfont.Font(font=theme.font(10, "bold"))
        label_font = tkfont.Font(font=theme.font(10))
        amount_w = max(amount_font.measure(format_money(s[1], self.currency)) for s in self.slices)
        label_x = lx + px(16)
        label_room = right - pct_w - amount_w - px(10) - label_x
        for i, (label, value, _s, _e, colour) in enumerate(self.slices):
            y = ly + i * row_h + row_h / 2
            dot = px(5)
            self.create_oval(lx, y - dot, lx + 2 * dot, y + dot, fill=colour, outline=colour)
            self.create_text(label_x, y, text=fit_text(label_font, label.title(), label_room),
                             anchor="w", fill=theme.TEXT, font=theme.font(10))
            self.create_text(right - pct_w, y, text=format_money(value, self.currency),
                             anchor="e", fill=theme.TEXT, font=theme.font(10, "bold"))

    def _focus(self, index):
        if not self.slices or not hasattr(self, "_centre"):
            return
        if index is None:
            self.itemconfigure(self._centre, text=format_money(self._total, self.currency),
                               fill=theme.TEXT)
            self.itemconfigure(self._caption, text="this month")
            return
        label, value, _s, _e, colour = self.slices[index]
        self.itemconfigure(self._centre, text=format_money(value, self.currency), fill=colour)
        self.itemconfigure(self._caption, text=f"{label.title()}  {value / self._total * 100:.0f}%")


class BarChart(_BaseChart):
    """Grouped income (green) vs expenses (red) bars per month."""

    def __init__(self, parent, **kw):
        super().__init__(parent, **kw)
        self.series = []
        self.currency = "USD"
        self.layout = None

    def set_data(self, series, currency="USD"):
        self.series = list(series)
        self.currency = currency
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 20:
            return
        if not self.series or not any(s["income"] or s["expenses"] for s in self.series):
            self._empty("No activity yet", "Income and expenses will appear here")
            return
        margins = (px(50), px(30), px(12), px(26))
        layout = bar_layout(self.series, w, h, margins=margins)
        self.layout = layout
        x0, y0, x1, y1 = layout["plot"]
        for value, y in layout["ticks"]:
            self.create_line(x0, y, x1, y, fill=theme.GRID if value else theme.DIVIDER)
            self.create_text(x0 - px(8), y, text=short_number(value), anchor="e",
                             fill=theme.MUTED, font=theme.font(10))
        for rect in layout["bars"]:
            colour = theme.INCOME_FILL if rect.kind == "income" else theme.EXPENSE_FILL
            tag = f"bar{rect.index}{rect.kind}"
            if rect.value > 0:
                self.create_polygon(rounded_top_points(rect.x0, rect.y0, rect.x1, rect.y1, px(5)),
                                    fill=colour, outline=colour, tags=(tag,))
            self.tag_bind(tag, "<Enter>", lambda _e, r=rect: self._tip(r))
            self.tag_bind(tag, "<Leave>", lambda _e: self.delete("tip"))
        for x, label in layout["labels"]:
            self.create_text(x, y1 + px(14), text=label, fill=theme.MUTED, font=theme.font(10))
        # legend (top right)
        lx = x1
        for name, colour in (("Expenses", theme.EXPENSE_FILL), ("Income", theme.INCOME_FILL)):
            tw = px(8) * len(name) * 0.8
            lx -= tw + px(18)
            self.create_text(lx + px(14), px(12), text=name, anchor="w",
                             fill=theme.MUTED, font=theme.font(10))
            self.create_oval(lx, px(8), lx + px(10), px(18), fill=colour, outline=colour)
            lx -= px(10)

    def _tip(self, rect):
        self.delete("tip")
        text = f"{format_money(rect.value, self.currency)}"
        x = (rect.x0 + rect.x1) / 2
        y = max(rect.y0 - px(14), px(30))
        item = self.create_text(x, y, text=text, fill="#FFFFFF", font=theme.font(10, "bold"),
                                tags=("tip",))
        bx0, by0, bx1, by1 = self.bbox(item)
        bg = self.create_rectangle(bx0 - px(6), by0 - px(3), bx1 + px(6), by1 + px(3),
                                   fill=theme.TEXT, outline=theme.TEXT, tags=("tip",))
        self.tag_lower(bg, item)
