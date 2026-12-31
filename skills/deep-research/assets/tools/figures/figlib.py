#!/usr/bin/env python3
"""
Shared drawing helpers for the site's own figures.

Every figure in `content/**/img/` that we draw ourselves is produced by a
script in this directory that imports this module. The rules the module
enforces:

* **Deterministic output.** Coordinates are rounded through `n()`, no
  timestamps or random ids are emitted, and dictionaries are written in
  insertion order. Two runs produce identical bytes.
* **Theme-aware.** Colours are CSS custom properties, never literals. The
  build inlines these SVGs into the page, so `var(--fig-ink)` resolves
  against the reader's current theme and the figure follows the theme
  toggle. A figure must never fill its own background: it sits on the page.
* **Legible without colour.** Colour may reinforce a distinction but must
  never carry it alone. Use a dash pattern, a label or a shape as well.
* **Accessible.** Every figure carries a `<title>` and a `<desc>`; the
  caption in the Markdown states the finding, and the `<desc>` describes the
  drawing for a reader who cannot see it.

Typical use:

    from figlib import Figure, n

    f = Figure(width=680, height=320,
               title="The fundamental plane",
               desc="A cross-section through the shadow cones ...")
    f.line(0, 160, 680, 160, cls="axis")
    f.text(340, 150, "shadow axis", anchor="middle", cls="label")
    f.save(__file__, "../../content/10-raw/01-foundations/img/plane.svg")
"""

from __future__ import annotations

import html as _html
import math
from pathlib import Path

__all__ = ["Figure", "HtmlFigure", "change", "n", "polar", "shift", "shown", "turn"]


def n(value: float) -> str:
    """Format a number for SVG: fixed precision, no trailing zeros, no -0."""
    r = round(float(value), 2)
    if r == 0:
        r = 0.0
    text = f"{r:.2f}".rstrip("0").rstrip(".")
    return text if text else "0"


def polar(cx: float, cy: float, radius: float, degrees: float) -> tuple[float, float]:
    """Point at an angle measured clockwise from north, for limb-style plots."""
    rad = math.radians(degrees - 90.0)
    return cx + radius * math.cos(rad), cy + radius * math.sin(rad)


# ---------------------------------------------------------------- animation
# Motion in an SVG figure (ANIM-1). Each helper returns one animation element
# for Figure.animate(). None starts by itself: the page starts them all
# together when the figure is on screen, so give every animation of a figure
# the same `dur`. Without motion the reader sees the shapes as drawn, so draw
# the state that tells the story.

def _times(count: int, times: list[float] | None) -> str:
    if times is None:
        times = [i / (count - 1) for i in range(count)]
    if len(times) != count:
        raise ValueError(f"{count} values need {count} times, not {len(times)}")
    if times[0] != 0 or times[-1] != 1 or list(times) != sorted(times):
        raise ValueError("times run from 0 to 1, in order")
    return ";".join(f"{round(t, 4):g}" for t in times)


def _loop(dur: float) -> str:
    return f'dur="{n(dur)}s" begin="indefinite" repeatCount="indefinite"'


def change(attribute: str, values: list, dur: float,
           times: list[float] | None = None) -> str:
    """Move an attribute (x, width, r, d, opacity) through its values.

    `times` gives the moment of each value as a share of `dur`, 0 to 1.
    """
    vals = ";".join(v if isinstance(v, str) else n(v) for v in values)
    return (f'<animate attributeName="{attribute}" values="{vals}"'
            f' keyTimes="{_times(len(values), times)}" {_loop(dur)}/>')


def _transform(kind: str, values: list[str], dur: float, times: list[float] | None) -> str:
    return (f'<animateTransform attributeName="transform" type="{kind}"'
            f' values="{";".join(values)}" keyTimes="{_times(len(values), times)}"'
            f' {_loop(dur)}/>')


def turn(cx: float, cy: float, degrees, dur: float, times: list[float] | None = None) -> str:
    """Turn about a point: from 0 to `degrees`, or through a list of angles."""
    angles = degrees if isinstance(degrees, (list, tuple)) else [0, degrees]
    return _transform("rotate", [f"{n(a)} {n(cx)} {n(cy)}" for a in angles], dur, times)


def shift(points: list[tuple[float, float]], dur: float,
          times: list[float] | None = None) -> str:
    """Move a shape by each (dx, dy) in turn."""
    return _transform("translate", [f"{n(x)} {n(y)}" for x, y in points], dur, times)


def shown(spans: list[tuple[float, float]], dur: float) -> str:
    """Show a shape only between the given seconds, for step-by-step labels."""
    keys: dict[float, int] = {0: 0}
    for start, end in spans:
        keys[start / dur] = 1
        if end < dur:
            keys[end / dur] = 0
    order = sorted(keys)
    return (f'<animate attributeName="opacity" calcMode="discrete"'
            f' values="{";".join(str(keys[k]) for k in order)}"'
            f' keyTimes="{";".join(f"{round(k, 4):g}" for k in order)}" {_loop(dur)}/>')


class Figure:
    """A single SVG figure, drawn in user units and scaled by the viewBox.

    A `compact` figure can be read on a phone (FIG-1): at most 480 units
    wide, with larger text from the stylesheet. Use it for every figure of a
    lesson. A wide drawing for the reference part may leave it out.
    """

    def __init__(self, width: float, height: float, title: str, desc: str,
                 compact: bool = False):
        if compact and width > 480:
            raise ValueError("a compact figure is at most 480 units wide")
        self.compact = compact
        self.width = width
        self.height = height
        self.title = title
        self.desc = desc
        self.parts: list[str] = []
        self._markers: set[str] = set()

    # ---------------------------------------------------------------- shapes
    def line(self, x1, y1, x2, y2, cls="rule", marker: str | None = None,
             extra: str = "") -> None:
        m = f' marker-end="url(#{marker})"' if marker else ""
        if marker:
            self._markers.add(marker)
        self.parts.append(
            f'<line x1="{n(x1)}" y1="{n(y1)}" x2="{n(x2)}" y2="{n(y2)}"'
            f' class="{cls}"{m}{self._extra(extra)}/>')

    def path(self, d: str, cls="rule", marker: str | None = None,
             extra: str = "") -> None:
        m = f' marker-end="url(#{marker})"' if marker else ""
        if marker:
            self._markers.add(marker)
        self.parts.append(
            f'<path d="{d}" class="{cls}"{m}{self._extra(extra)}/>')

    def circle(self, cx, cy, r, cls="rule", extra: str = "") -> None:
        self.parts.append(
            f'<circle cx="{n(cx)}" cy="{n(cy)}" r="{n(r)}"'
            f' class="{cls}"{self._extra(extra)}/>')

    def rect(self, x, y, w, h, cls="rule", rx: float = 0, extra: str = "") -> None:
        r = f' rx="{n(rx)}"' if rx else ""
        self.parts.append(
            f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}"'
            f'{r} class="{cls}"{self._extra(extra)}/>')

    def polygon(self, points: list[tuple[float, float]], cls="rule",
                extra: str = "") -> None:
        pts = " ".join(f"{n(x)},{n(y)}" for x, y in points)
        self.parts.append(
            f'<polygon points="{pts}" class="{cls}"{self._extra(extra)}/>')

    def polyline(self, points: list[tuple[float, float]], cls="rule",
                 extra: str = "") -> None:
        pts = " ".join(f"{n(x)},{n(y)}" for x, y in points)
        self.parts.append(
            f'<polyline points="{pts}" class="{cls}"{self._extra(extra)}/>')

    def text(self, x, y, content, anchor="start", cls="label",
             extra: str = "") -> None:
        self.parts.append(
            f'<text x="{n(x)}" y="{n(y)}" text-anchor="{anchor}"'
            f' class="{cls}"{self._extra(extra)}>{_html.escape(str(content))}</text>')

    def group(self, body: str, extra: str = "") -> None:
        self.parts.append(f"<g{self._extra(extra)}>{body}</g>")

    def raw(self, markup: str) -> None:
        self.parts.append(markup)

    def animate(self, *animations: str) -> None:
        """Animate the shape drawn last (ANIM-1): see change, turn, shift, shown."""
        if not self.parts:
            raise ValueError("draw a shape before you animate it")
        shape, inner = self.parts.pop(), "".join(animations)
        tag = shape[1:].split(None, 1)[0].split(">")[0].rstrip("/")
        if shape.endswith("/>"):
            shape = shape[:-2] + f">{inner}</{tag}>"
        elif shape.endswith(f"</{tag}>"):
            shape = shape[:-len(tag) - 3] + f"{inner}</{tag}>"
        else:
            raise ValueError("the last part is not one shape or group")
        self.parts.append(shape)

    @staticmethod
    def _extra(extra: str) -> str:
        return f" {extra}" if extra else ""

    # ----------------------------------------------------------------- output
    def _defs(self) -> str:
        if not self._markers:
            return ""
        out = ["<defs>"]
        for name in sorted(self._markers):
            cls = "arrowhead" if name == "arrow" else f"arrowhead {name}"
            out.append(
                f'<marker id="{name}" viewBox="0 0 10 10" refX="9" refY="5"'
                ' markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
                f'<path d="M 0 1 L 9 5 L 0 9 z" class="{cls}"/></marker>')
        out.append("</defs>")
        return "".join(out)

    def to_svg(self) -> str:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n(self.width)}'
            f' {n(self.height)}" role="img" class="figsvg{" compact" if self.compact else ""}">'
            f"<title>{_html.escape(self.title)}</title>"
            f"<desc>{_html.escape(self.desc)}</desc>"
            f"{self._defs()}"
            + "".join(self.parts)
            + "</svg>\n"
        )

    def save(self, script: str, relative_target: str) -> Path:
        """Write the SVG relative to the calling script's directory."""
        target = (Path(script).resolve().parent / relative_target).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.to_svg(), encoding="utf-8", newline="\n")
        print(f"wrote {target}")
        return target


class HtmlFigure:
    """A chart written as an HTML fragment instead of an SVG (HFIG-1).

    Use it for charts made of rows, bars and labels that must change shape
    on a phone, or whose rows lead to sections of the page. The build
    inlines the fragment where the Markdown references it, as it does an
    SVG, and site.css styles it with theme tokens, so a fragment carries
    classes and positions but no colours.

        f = HtmlFigure(title="Loop rates", desc="Rows of bars on a log axis ...")
        f.range_chart(rows=[...], lo=0.1, hi=100000, log=True, ticks=[(1, "1 Hz")])
        f.save(__file__, "../../content/05-primer/img/loop-rates.html")
    """

    COLOUR_CLASSES = {"c1", "c2", "c3", "c4", "c5", "c6", "n"}

    def __init__(self, title: str, desc: str):
        self.title = title
        self.desc = desc
        self.parts: list[str] = []

    def raw(self, markup: str) -> None:
        self.parts.append(markup)

    @staticmethod
    def _pos(value: float, lo: float, hi: float, log: bool) -> float:
        """Position of a value along the axis, in percent of its length."""
        if log:
            value, lo, hi = math.log10(value), math.log10(lo), math.log10(hi)
        return max(0.0, min(100.0, (value - lo) / (hi - lo) * 100.0))

    def range_chart(self, rows: list[dict], lo: float, hi: float, log: bool = True,
                    ticks: list[tuple[float, str]] = (), head: tuple[str, str] | None = None,
                    axis_note: str = "") -> None:
        """Labelled rows of bars on a linear or logarithmic axis (HFIG-4).

        Each row is a dict: `label`, and optionally `sub` (a second line),
        `lo` and `hi` (the bar's range; equal for a point; leave both out
        for a row with no bar), `value` (the text at the right end), `cls`
        (a colour class, c1 to c6 or n), `pattern` ("hatch") and `href` (an
        in-page anchor, "#id").
        """
        esc = _html.escape
        out = ['<div class="fr">']
        if head:
            out.append(f'<div class="fr-head" aria-hidden="true"><span>{esc(head[0])}</span>'
                       f'<span></span><span>{esc(head[1])}</span></div>')
        gridlines = "".join(
            f'<span class="fr-gl" style="--fr-x:{n(self._pos(v, lo, hi, log))}%"></span>'
            for v, _ in ticks)
        for row in rows:
            cls = row.get("cls", "")
            if cls and cls not in self.COLOUR_CLASSES:
                raise ValueError(f"unknown colour class {cls!r}; use one of "
                                 + ", ".join(sorted(self.COLOUR_CLASSES)))
            href = row.get("href", "")
            if href and not href.startswith("#"):
                raise ValueError(f"a chart link must be an in-page anchor, not {href!r}")
            label = f'<span class="fr-name">{esc(row["label"])}</span>'
            if row.get("sub"):
                label += f'<span class="fr-sub">{esc(row["sub"])}</span>'
            bar = ""
            if "lo" in row and "hi" in row:
                x = self._pos(row["lo"], lo, hi, log)
                w = self._pos(row["hi"], lo, hi, log) - x
                bar_cls = "fr-bar"
                if w < 1.0:
                    bar_cls += " fr-point"
                if row.get("pattern") == "hatch":
                    bar_cls += " fr-hatch"
                bar = f'<span class="{bar_cls}" style="--fr-x:{n(x)}%;--fr-w:{n(w)}%"></span>'
            tag = "a" if href else "div"
            attrs = f' href="{esc(href, quote=True)}"' if href else ""
            row_cls = "fr-row" + (f" {cls}" if cls else "")
            out.append(
                f'<{tag} class="{row_cls}"{attrs}><span class="fr-label">{label}</span>'
                f'<span class="fr-track">{gridlines}{bar}</span>'
                f'<span class="fr-value">{esc(row.get("value", ""))}</span></{tag}>')
        if ticks or axis_note:
            out.append('<div class="fr-axis" aria-hidden="true"><span class="fr-ticks">')
            for v, text in ticks:
                x = self._pos(v, lo, hi, log)
                # A tick at either end of the axis aligns inward, so its
                # label stays inside the chart.
                end = " fr-start" if x <= 0.5 else " fr-end" if x >= 99.5 else ""
                out.append(f'<span class="fr-tick{end}" style="--fr-x:{n(x)}%">'
                           f'{esc(text)}</span>')
            out.append("</span>")
            if axis_note:
                out.append(f'<span class="fr-note">{esc(axis_note)}</span>')
            out.append("</div>")
        out.append("</div>")
        self.parts.append("".join(out))

    def markup(self) -> str:
        return (f'<p class="fightml-desc">{_html.escape(self.desc)}</p>'
                + "".join(self.parts) + "\n")

    def save(self, script: str, relative_target: str) -> Path:
        """Write the fragment relative to the calling script's directory."""
        target = (Path(script).resolve().parent / relative_target).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.markup(), encoding="utf-8", newline="\n")
        print(f"wrote {target}")
        return target
