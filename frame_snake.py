"""Fit the real Platane/snk animation to the GitSkins synth front panel."""

import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from generator import FONT_MONO, OUT_DIR, PALETTES

SVG_NS = "http://www.w3.org/2000/svg"
DOTS = {
    "light": ("#DFDBD2", "#F5C6AE", "#FF9361", "#FF5200", "#141517"),
    "dark": ("#1D1F26", "#4A271A", "#8F3E1D", "#FF6B2B", "#FACC15"),
}
# The pinned solver emits flat CSS keyframe rules for cells, segments and its score bar.
KEYFRAMES = re.compile(r"@keyframes\s+([\w-]+)\{((?:[^{}]+\{[^{}]*\})+)\}")
TRANSLATION = re.compile(r"([\d.,%]+)\{transform:translate\(([-\d.]+)px,([-\d.]+)px\)\}")


def resting_position(frames, progress=20):
    """Freeze a real pose on the solver's route when motion is reduced."""
    points = sorted(
        (float(p.rstrip("%")), float(x), float(y))
        for times, x, y in TRANSLATION.findall(frames)
        for p in times.split(",")
    )
    if not points:
        raise ValueError("Missing snake positions in solver output")
    points.append((100, *points[0][1:]))
    for (t0, x0, y0), (t1, x1, y1) in zip(points, points[1:]):
        if t0 <= progress < t1:
            k = (progress - t0) / (t1 - t0)
            return x0 + k * (x1 - x0), y0 + k * (y1 - y0)
    return points[0][1:]


def frame(raw, owner, mode):
    p, dots = PALETTES[mode], DOTS[mode]
    color = p["accent"]
    css = raw.findtext(f"{{{SVG_NS}}}style") or ""
    matches = list(KEYFRAMES.finditer(css))
    if len(matches) != css.count("@keyframes"):
        raise ValueError("Unexpected keyframe format in solver SVG")
    keyframes = {m[1]: m[2] for m in matches}
    animation = "".join(m[0] for m in matches if not m[1].startswith("u"))
    base = KEYFRAMES.sub("", css)
    base = re.sub(r"(?::root|\.u(?:\.\w+)?)\{[^{}]*\}", "", base)
    variables = ";".join([f"--c{i}:{col}" for i, col in enumerate(dots)] + [f"--ce:{dots[0]}", f"--cs:{color}", "--cb:transparent"])

    view_x, _, view_width, _ = map(float, raw.get("viewBox").split())
    step = -view_x
    cols = round(view_width / step) - 2
    rects = raw.findall(f"{{{SVG_NS}}}rect")
    cells = [r for r in rects if r.get("class", "").split()[:1] == ["c"]]
    if not cells or cols < 2:
        raise ValueError("No contribution calendar in solver SVG")
    sx, sy = 728 / ((cols - 1) * step), 11 / step
    tx = 62 - min(float(r.get("x")) for r in cells) * sx
    ty = 38 - min(float(r.get("y")) for r in cells) * sy
    parts = [ET.tostring(ET.Element("rect", c.attrib), encoding="unicode") for c in cells]
    rest = []
    for segment in (r for r in rects if r.get("class", "").startswith("s ")):
        ident = segment.get("class").split()[1]
        x, y = resting_position(keyframes[ident])
        rest.append(f".s.{ident}{{transform:translate({x:.2f}px,{y:.2f}px)}}")
        body = ET.Element("rect", {k: v for k, v in segment.attrib.items() if k not in ("class", "rx", "ry")})
        group = ET.Element("g", {"class": segment.get("class")})
        group.append(body)
        if ident == "s0":
            for eye_y in ("3.8", "9.0"):
                ET.SubElement(group, "rect", {"x":"9.4", "y":eye_y, "width":"2.2", "height":"2.2", "fill":p["bg"]})
        parts.append(ET.tostring(group, encoding="unicode"))

    def screw(x, y):
        return (f'<circle cx="{x}" cy="{y}" r="3" fill="{p["patternBg"]}" stroke="{p["border"]}" stroke-width=".8"/>'
                f'<path d="M{x-1.8} {y}h3.6" stroke="{p["muted"]}" stroke-width=".8"/>')

    days = "".join(f'<text x="54" y="{45.5 + 11 * row}" text-anchor="end">{day}</text>' for day, row in (("MON",1), ("WED",3), ("FRI",5)))
    legend = "".join(f'<rect x="{732 + 12 * i}" y="134" width="9" height="8" fill="{v}"/>' for i, v in enumerate(dots))
    label = escape(owner)
    return f"""<svg xmlns="{SVG_NS}" width="846" height="160" viewBox="0 0 846 160" role="img" aria-label="{label} 的 GitHub 贡献贪吃蛇">
  <title>{label} · Contribution Snake</title>
  <desc>每格代表一个日期，五级颜色对应 GitHub 贡献强度。贪吃蛇由 Platane/snk 根据这份日历寻路。</desc>
  <style>
    :root {{{variables}}}
    {base}
    .c {{width:{10/sx:.4f}px;height:{9/sy:.4f}px;rx:0;ry:0;stroke:none;shape-rendering:crispEdges}}
    @media (prefers-reduced-motion: no-preference) {{{animation}}}
    @media (prefers-reduced-motion: reduce) {{.c,.s {{animation:none!important}} {''.join(rest)}}}
  </style>
  <rect x=".5" y=".5" width="845" height="159" rx="3" fill="{p["bg"]}" stroke="{p["border"]}" stroke-width="1.2"/>
  <rect x="5" y="5" width="836" height="22" fill="{p["patternBg"]}" stroke="{p["borderSoft"]}" stroke-width=".8"/>
  {screw(12,16)}{screw(834,16)}{screw(12,150)}{screw(834,150)}
  <circle cx="24" cy="16" r="3" fill="{color}"/><circle cx="33" cy="16" r="2.2" fill="{p["secondary"]}"/>
  <g font-family="{FONT_MONO}" fill="{p["ink"]}">
    <text x="42" y="19.5" font-size="9.4" font-weight="700" letter-spacing=".8">CONTRIBUTION SNAKE</text>
    <text x="822" y="19.5" text-anchor="end" font-size="9.2" fill="{p["sub"]}">@{label} · PLATANE/SNK</text>
    <g font-size="8.5" fill="{p["sub"]}">{days}</g>
    <rect x="18" y="135" width="7" height="7" fill="{color}"/>
    <text x="30" y="142" font-size="8.8" font-weight="600" fill="{p["sub"]}">PLATANE/SNK · COLOR_SNAKE {color} · DAILY CRON</text>
    <text x="726" y="142" text-anchor="end" font-size="8.6" fill="{p["sub"]}">LESS</text>
    {legend}<text x="794" y="142" font-size="8.6" fill="{p["sub"]}">MORE</text>
  </g>
  <g transform="translate({tx:.5f} {ty:.5f}) scale({sx:.7f} {sy:.7f})">
    {"".join(parts)}
  </g>
</svg>
"""


if __name__ == "__main__":
    source, owner = sys.argv[1:]
    original = ET.parse(Path(source)).getroot()
    outputs = {mode: frame(original, owner, mode) for mode in DOTS}
    for svg in outputs.values():
        ET.fromstring(svg)
    for mode, svg in outputs.items():
        (OUT_DIR / f"snake-{mode}.svg").write_text(svg, encoding="utf-8", newline="\n")
