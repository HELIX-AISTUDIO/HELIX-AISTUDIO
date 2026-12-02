#!/usr/bin/env python3
"""Rebuild the profile README and its static instrument panels from profile.json."""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from html import escape as html_escape
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "assets"
FONT_MONO = "'SFMono-Regular',Consolas,'Liberation Mono',Menlo,'Microsoft YaHei',monospace"
FONT_SANS = "Inter,-apple-system,BlinkMacSystemFont,'Segoe UI','Microsoft YaHei','PingFang SC','Noto Sans CJK SC',Arial,sans-serif"
COLORS = ("accent", "secondary", "tertiary", "highlight")
ENCODER_ANGLES = (-101, -34, 34, 101)

PALETTES = {
    "light": {
        "bg": "#EFECE6",
        "surface": "#FAF8F4",
        "ink": "#141517",
        "sub": "#44474D",
        "muted": "#575A60",
        "border": "#1C1E22",
        "borderSoft": "#CFCBC2",
        "accent": "#FF5200",
        "accentFg": "#FFFFFF",
        "secondary": "#0088CC",
        "tertiary": "#1E9E63",
        "highlight": "#D49B00",
        "patternBg": "#E3DFD6",
        "patternFg": "#B8B3A8",
    },
    "dark": {
        "bg": "#121316",
        "surface": "#1A1C21",
        "ink": "#F3F2EE",
        "sub": "#B5B8C0",
        "muted": "#A0A4AE",
        "border": "#363A44",
        "borderSoft": "#252830",
        "accent": "#FF6B2B",
        "accentFg": "#121316",
        "secondary": "#38BDF8",
        "tertiary": "#34D399",
        "highlight": "#FACC15",
        "patternBg": "#0D0E11",
        "patternFg": "#2A2E38",
    },
}


def hex_polygon(cx: float, cy: float, r: float, rotate_deg: float = 30.0) -> str:
    pts = []
    for i in range(6):
        ang = math.radians(rotate_deg + i * 60.0)
        pts.append(f"{cx + r * math.cos(ang):.2f},{cy + r * math.sin(ang):.2f}")
    return " ".join(pts)


def hex_screw(cx: float, cy: float, p: dict[str, str], mode: str, r: float = 5.2) -> str:
    """Machined countersunk M2 hex-socket chassis screw."""
    socket_fill = p["border"] if mode == "light" else "#090A0D"
    washer_fill = p["surface"] if mode == "light" else "#3D424A"
    return (
        f'<g aria-hidden="true">'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{p["patternBg"]}" stroke="{p["border"]}" stroke-width="0.9"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.73:.1f}" fill="{washer_fill}" stroke="{p["borderSoft"]}" stroke-width="0.6"/>'
        f'<polygon points="{hex_polygon(cx, cy, r * 0.42)}" fill="{socket_fill}" fill-opacity="0.82"/>'
        f"</g>"
    )


def chassis_frame(w: int, h: int, p: dict[str, str], mode: str, fill_key: str = "bg", rx: int = 10, screw_pad: float = 17.0, screw_r: float = 5.2) -> str:
    """Anodized aluminum chassis plate with machined inner bezel and 4 corner hex screws."""
    sheen_op = "0.75" if mode == "light" else "0.10"
    screws = "".join(
        hex_screw(sx, sy, p, mode, screw_r)
        for sx, sy in (
            (screw_pad, screw_pad),
            (w - screw_pad, screw_pad),
            (screw_pad, h - screw_pad),
            (w - screw_pad, h - screw_pad),
        )
    )
    return (
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="{rx}" fill="{p[fill_key]}" stroke="{p["border"]}" stroke-width="1.2"/>'
        f'<rect x="4.5" y="4.5" width="{w - 9}" height="{h - 9}" rx="{max(4, rx - 3)}" fill="none" stroke="{p["borderSoft"]}" stroke-width="0.9"/>'
        f'<line x1="{rx + 4}" y1="2.1" x2="{w - rx - 4}" y2="2.1" stroke="{p["surface"]}" stroke-opacity="{sheen_op}" stroke-width="1"/>'
        f"{screws}"
    )


def speaker_grill(cx: float, cy: float, radius: float, p: dict[str, str], mode: str) -> str:
    """Precision-drilled circular Braun / OP-1 perforated speaker dot-grid grill."""
    hole_fill = "#1C1E22" if mode == "light" else "#090B0E"
    hole_op = "0.82" if mode == "light" else "0.95"
    plate = p["patternBg"] if mode == "light" else "#373B42"
    rim = p["patternBg"] if mode == "light" else "#646B75"
    step = 7.4
    max_r = radius - 3.2
    dots = []
    span = int(radius // step) + 1
    for gy in range(-span, span + 1):
        for gx in range(-span, span + 1):
            dx = gx * step
            dy = gy * step
            if dx * dx + dy * dy <= max_r * max_r:
                dots.append(
                    f'<circle cx="{cx + dx:.1f}" cy="{cy + dy:.1f}" r="2.0" fill="{hole_fill}" fill-opacity="{hole_op}" stroke="{rim}" stroke-width="0.45"/>'
                )
    return (
        f'<g aria-hidden="true">'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius + 5:.1f}" fill="{plate}" stroke="{p["borderSoft"]}" stroke-width="1"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius + 1:.1f}" fill="none" stroke="{p["border"]}" stroke-opacity="0.32" stroke-width="0.7"/>'
        f'{"".join(dots)}'
        f"</g>"
    )


def rotary_knob(
    cx: float,
    cy: float,
    r: float,
    color: str,
    angle_deg: float,
    label: str,
    p: dict[str, str],
    mode: str,
    pointer_dark: bool = False,
    sub_label: str = "",
) -> str:
    """Color-coded tactile rotary encoder knob with 270-deg scale ticks and pointer indicator."""
    ticks = []
    for i in range(9):
        deg = -135.0 + i * (270.0 / 8.0)
        rad = math.radians(deg - 90.0)
        x1 = cx + (r + 3.4) * math.cos(rad)
        y1 = cy + (r + 3.4) * math.sin(rad)
        x2 = cx + (r + 6.4) * math.cos(rad)
        y2 = cy + (r + 6.4) * math.sin(rad)
        active = deg <= angle_deg + 2.0
        t_col = color if active else p["patternFg"]
        t_w = "1.4" if active else "1.0"
        ticks.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{t_col}" stroke-width="{t_w}" stroke-linecap="round"/>'
        )

    p_rad = math.radians(angle_deg - 90.0)
    px1 = cx + (r * 0.24) * math.cos(p_rad)
    py1 = cy + (r * 0.24) * math.sin(p_rad)
    px2 = cx + (r * 0.80) * math.cos(p_rad)
    py2 = cy + (r * 0.80) * math.sin(p_rad)
    ptr_col = "#121316" if pointer_dark else "#FFFFFF"
    ring_col = "#121316" if pointer_dark else "#FFFFFF"
    shadow_op = "0.26" if mode == "light" else "0.65"

    label_svg = ""
    if label:
        label_svg += (
            f'<text x="{cx:.1f}" y="{cy + r + 16.5:.1f}" text-anchor="middle" '
            f'font-family="{FONT_MONO}" font-size="9.4" font-weight="700" letter-spacing="0.5" fill="{p["ink"]}">{escape(label)}</text>'
        )
    if sub_label:
        label_svg += (
            f'<text x="{cx:.1f}" y="{cy + r + 26.5:.1f}" text-anchor="middle" '
            f'font-family="{FONT_MONO}" font-size="7.2" fill="{p["sub"]}">{escape(sub_label)}</text>'
        )

    return (
        f"<g>"
        f'{"".join(ticks)}'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r + 1.8:.1f}" fill="{p["patternBg"]}" stroke="{p["borderSoft"]}" stroke-width="0.8"/>'
        f'<circle cx="{cx:.1f}" cy="{cy + 1.6:.1f}" r="{r:.1f}" fill="{p["border"]}" fill-opacity="{shadow_op}"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{color}" stroke="{p["border"]}" stroke-width="1.1"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * 0.74:.1f}" fill="none" stroke="{ring_col}" stroke-opacity="0.28" stroke-width="0.9"/>'
        f'<line x1="{px1:.1f}" y1="{py1:.1f}" x2="{px2:.1f}" y2="{py2:.1f}" stroke="{ptr_col}" stroke-width="2.4" stroke-linecap="round"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(2.0, r * 0.14):.1f}" fill="{ptr_col}" fill-opacity="0.88"/>'
        f"{label_svg}"
        f"</g>"
    )


def mini_dial(cx: float, cy: float, r: float, color: str, angle_deg: float, p: dict[str, str]) -> str:
    """Compact rotary dial gauge for KPI patchbay cells."""
    rad = math.radians(angle_deg - 90.0)
    nx = cx + (r * 0.76) * math.cos(rad)
    ny = cy + (r * 0.76) * math.sin(rad)
    return (
        f'<g aria-hidden="true">'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{p["patternBg"]}" stroke="{p["border"]}" stroke-width="0.9"/>'
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{nx:.1f}" y2="{ny:.1f}" stroke="{color}" stroke-width="2.0" stroke-linecap="round"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.6" fill="{p["ink"]}"/>'
        f"</g>"
    )


def patch_jack(cx: float, cy: float, color: str, label: str, p: dict[str, str], mode: str) -> str:
    """Eurorack 3.5mm TRS hex-nut patch jack port."""
    hole = "#111214" if mode == "light" else "#07080A"
    return (
        f"<g>"
        f'<polygon points="{hex_polygon(cx, cy, 7.6, 0.0)}" fill="{p["patternBg"]}" stroke="{p["border"]}" stroke-width="0.9"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.3" fill="{p["surface"]}" stroke="{color}" stroke-width="1.5"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.0" fill="{hole}"/>'
        f'<text x="{cx + 11.5:.1f}" y="{cy + 3.0:.1f}" font-family="{FONT_MONO}" font-size="8" font-weight="700" letter-spacing="0.4" fill="{p["sub"]}">{escape(label)}</text>'
        f"</g>"
    )


def build_wave_path(x0: float, y0: float, width: float, period: float, amp: float, phase: float = 0.0) -> str:
    """Generate a smooth periodic synth waveform SVG path spanning 2x screen width for seamless drift."""
    pts = []
    steps = 48
    for i in range(steps + 1):
        x = x0 + (width * i / steps)
        t = (x - x0) / period * 2.0 * math.pi + phase
        y = y0 - amp * (0.72 * math.sin(t) + 0.28 * math.sin(2.0 * t + 0.6))
        cmd = "M" if i == 0 else "L"
        pts.append(f"{cmd} {x:.1f} {y:.1f}")
    return " ".join(pts)


def metrics(data: dict) -> list[tuple[str, int, str]]:
    repos = data["repositories"]
    sites = {urlsplit(m["button"]["url"]).hostname for m in data["modules"] if m["button"]["kind"] == "site"}
    languages = {language for repo in repos.values() for language in repo["languages"]}
    return [
        ("REPOS", len(repos), "公开仓库"),
        ("STARS", sum(repo["stars"] for repo in repos.values()), "仓库获星"),
        ("LIVE", len(sites), "在线站点"),
        ("STACK", len(languages), "仓库语言"),
    ]


def panel_channels(data: dict) -> list[dict]:
    return [*data["modules"], data["repository_index"]]


def metrics_text(kpis: list[tuple[str, int, str]]) -> str:
    repos, stars, sites, languages = (value for _, value, _ in kpis)
    return f"{repos} 个公开仓库，合计 {stars} 个 Star，{sites} 个在线站点，{languages} 种仓库语言"


def build_hero(mode: str, p: dict[str, str], data: dict) -> str:
    w, h = 846, 300
    uid = f"synth-{mode}"
    oled_bg = "#111317" if mode == "light" else "#0A0B0E"
    oled_grid = "#1E222C"
    oled_green = "#34D399"
    oled_blue = "#38BDF8"
    oled_orange = "#FF6B2B"
    oled_yellow = "#FACC15"

    kpis = metrics(data)
    kpi_parts = []
    for idx, (lbl, val, sub) in enumerate(kpis):
        col = p[COLORS[idx]]
        segs = min(val, 7)
        ang = -135 + 270 * segs / 7
        kx = 30 + idx * 121
        ky = 188
        bars = "".join(
            f'<rect x="{kx + 10 + b * 13.8:.1f}" y="{ky + 60}" width="10" height="3.2" rx="1" '
            f'fill="{col if b < segs else p["patternBg"]}"/>'
            for b in range(7)
        )
        kpi_parts.append(
            f'<g>'
            f'<rect x="{kx}" y="{ky}" width="113" height="86" rx="5" fill="{p["surface"]}" stroke="{p["borderSoft"]}" stroke-width="1"/>'
            f'<rect x="{kx + 8}" y="{ky + 6}" width="97" height="2.6" rx="1.3" fill="{col}"/>'
            f'<text x="{kx + 10}" y="{ky + 23}" font-family="{FONT_MONO}" font-size="8.5" font-weight="700" letter-spacing="0.8" fill="{p["sub"]}">{lbl}</text>'
            f'{mini_dial(kx + 94, ky + 21, 7.2, col, ang, p)}'
            f'<text x="{kx + 10}" y="{ky + 52}" font-family="{FONT_MONO}" font-size="25" font-weight="800" fill="{p["ink"]}">{val:02}</text>'
            f"{bars}"
            f'<text x="{kx + 10}" y="{ky + 78}" font-family="{FONT_SANS}" font-size="11" fill="{p["sub"]}">{escape(sub)}</text>'
            f"</g>"
        )

    # Mini VU meter bars inside the left recessed OLED readout strip
    vu_heights = [7, 11, 15, 9, 18, 13, 8, 16, 11, 6]
    vu_colors = [
        oled_green, oled_green, oled_green, oled_green,
        oled_blue, oled_blue, oled_blue,
        oled_yellow, oled_yellow, oled_orange,
    ]
    vu_bars = "".join(
        f'<rect x="{414 + i * 8}" y="{170 - vh}" width="5" height="{vh}" rx="1" fill="{vc}"/>'
        for i, (vh, vc) in enumerate(zip(vu_heights, vu_colors))
    )

    # Right OLED oscilloscope grid + animated waveform paths (period=66px, shifted smoothly by -66px)
    osc_x, osc_y, osc_w, osc_h = 670, 52, 144, 114
    osc_grid_lines = "".join(
        f'<line x1="{osc_x + gx}" y1="{osc_y + 18}" x2="{osc_x + gx}" y2="{osc_y + osc_h - 16}" stroke="{oled_grid}" stroke-width="0.7"/>'
        for gx in range(24, osc_w, 24)
    ) + "".join(
        f'<line x1="{osc_x + 6}" y1="{osc_y + gy}" x2="{osc_x + osc_w - 6}" y2="{osc_y + gy}" stroke="{oled_grid}" stroke-width="0.7"/>'
        for gy in (36, 57, 78)
    )
    wave_primary = build_wave_path(osc_x + 4, osc_y + 57, 264.0, 66.0, 19.0, 0.0)
    wave_secondary = build_wave_path(osc_x + 4, osc_y + 57, 264.0, 66.0, 12.0, 1.8)

    # The encoders match the three project keys and the repository index.
    knobs_svg = "".join(
        rotary_knob(574 + i * 68, 224, 18, p[COLORS[i]], ENCODER_ANGLES[i], m["encoder"], p, mode, pointer_dark=True)
        for i, m in enumerate(panel_channels(data))
    )
    release = next(m for m in data["modules"] if m["button"]["kind"] == "release")
    release_tag = release["button"]["url"].rsplit("/", 1)[-1]
    release_text = escape(f'{release["name"].upper()}  /  {release_tag}')
    name, login = escape(data["name"]), escape(data["login"])
    as_of = date.fromisoformat(data["date"]).strftime("%Y.%m.%d")
    alt = name + " — " + metrics_text(kpis)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{alt}">
  <title>{alt}</title>
  <defs>
    <clipPath id="osc-clip-{uid}">
      <rect x="{osc_x + 5}" y="{osc_y + 18}" width="{osc_w - 10}" height="{osc_h - 34}" rx="2"/>
    </clipPath>
  </defs>
  <style>
    @media (prefers-reduced-motion: no-preference) {{
    @keyframes oscScroll_{uid} {{
      0% {{ transform: translateX(0px); }}
      100% {{ transform: translateX(-66px); }}
    }}
    @keyframes ledPulse_{uid} {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.42; }}
    }}
    .osc-wave-{uid} {{ animation: oscScroll_{uid} 3.6s linear infinite; }}
    .osc-harm-{uid} {{ animation: oscScroll_{uid} 5.4s linear infinite; }}
    .led-live-{uid} {{ animation: ledPulse_{uid} 2.6s ease-in-out infinite; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .osc-wave-{uid}, .osc-harm-{uid}, .led-live-{uid} {{ animation: none !important; }}
    }}
  </style>

  {chassis_frame(w, h, p, mode, "bg", rx=10, screw_pad=17.0, screw_r=5.2)}

  <!-- Top Silkscreen Status Bar -->
  <circle cx="40" cy="23.5" r="5.5" fill="{p["accent"]}" fill-opacity="0.22" class="led-live-{uid}"/>
  <circle cx="40" cy="23.5" r="3.1" fill="{p["accent"]}"/>
  <text x="52" y="27" font-family="{FONT_MONO}" font-size="10.4" font-weight="700" letter-spacing="1.0" fill="{p["ink"]}">OP-HX // IMAGE SYNTH · CH-01</text>
  <rect x="542" y="14.5" width="116" height="17" rx="3" fill="{p["patternBg"]}" stroke="{p["borderSoft"]}" stroke-width="0.9"/>
  <text x="600" y="26" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" font-weight="700" letter-spacing="0.6" fill="{p["sub"]}">4-CHANNEL BUS</text>
  <text x="808" y="27" text-anchor="end" font-family="{FONT_MONO}" font-size="9.4" letter-spacing="0.4" fill="{p["sub"]}">INDEX / {as_of}</text>
  <line x1="30" y1="38.5" x2="816" y2="38.5" stroke="{p["borderSoft"]}" stroke-width="1"/>

  <!-- Main Vertical Chassis Divider -->
  <line x1="523.5" y1="48" x2="523.5" y2="278" stroke="{p["borderSoft"]}" stroke-width="1"/>

  <!-- Left Zone: Technical Display Identity -->
  <rect x="30" y="44" width="7" height="7" rx="1.5" fill="{p["accent"]}"/>
  <text x="44" y="51" font-family="{FONT_MONO}" font-size="9.2" font-weight="700" letter-spacing="1.05" fill="{p["sub"]}">MOVING IMAGE / STUDIO TOOLS</text>

  <text x="29" y="96" font-family="{FONT_SANS}" font-size="37" font-weight="800" letter-spacing="-1.1" fill="{p["ink"]}">{name}</text>
  <rect x="366" y="72" width="140" height="26" rx="4" fill="{p["patternBg"]}" stroke="{p["borderSoft"]}" stroke-width="1"/>
  <circle cx="379" cy="85" r="2.8" fill="{p["accent"]}"/>
  <text x="390" y="89" font-family="{FONT_MONO}" font-size="10.6" font-weight="700" letter-spacing="0.2" fill="{p["ink"]}">@{login}</text>

  <text x="30" y="123" font-family="{FONT_SANS}" font-size="14" fill="{p["sub"]}">{escape(data["bio"])}</text>

  <!-- Recessed OLED Status Readout Strip -->
  <rect x="30" y="132" width="476" height="44" rx="5" fill="{oled_bg}" stroke="{p["border"]}" stroke-width="1.2"/>
  <rect x="32.5" y="134.5" width="471" height="39" rx="3.5" fill="none" stroke="#262A34" stroke-width="0.8"/>
  <circle cx="44" cy="147" r="2.8" fill="{oled_green}" class="led-live-{uid}"/>
  <text x="53" y="150" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="0.4" fill="{oled_green}">SITES ONLINE <tspan fill="#B9C1CF" font-weight="500">/ CALIBER + HELIX-AI NAV</tspan></text>
  <text x="41" y="167" font-family="{FONT_MONO}" font-size="10.4" font-weight="600" letter-spacing="0.25" fill="#F3F2EE">LATEST RELEASE  /  {release_text}</text>
  <text x="494" y="144" text-anchor="end" font-family="{FONT_MONO}" font-size="8" font-weight="700" fill="{oled_blue}">SIGNAL / OUT</text>
  {vu_bars}

  <!-- Left Bottom: 4 Rotary-Dial / Patchbay KPI Meters -->
  {"".join(kpi_parts)}

  <!-- Right Top: Perforated Circular Speaker Grill + Recessed AMOLED Oscilloscope -->
  {speaker_grill(600, 108, 49, p, mode)}
  <text x="600" y="177" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.6" font-weight="700" letter-spacing="0.7" fill="{p["sub"]}">SPEAKER · MONO</text>

  <rect x="{osc_x}" y="{osc_y}" width="{osc_w}" height="{osc_h}" rx="6" fill="{oled_bg}" stroke="{p["border"]}" stroke-width="1.2"/>
  <rect x="{osc_x + 2.5}" y="{osc_y + 2.5}" width="{osc_w - 5}" height="{osc_h - 5}" rx="4" fill="none" stroke="#262A34" stroke-width="0.8"/>
  {osc_grid_lines}
  <line x1="{osc_x + 6}" y1="{osc_y + 57}" x2="{osc_x + osc_w - 6}" y2="{osc_y + 57}" stroke="#333A4A" stroke-width="0.8" stroke-dasharray="3 3"/>
  <text x="{osc_x + 9}" y="{osc_y + 14}" font-family="{FONT_MONO}" font-size="8.6" font-weight="700" fill="{oled_orange}">OSC / HX</text>
  <text x="{osc_x + osc_w - 9}" y="{osc_y + 14}" text-anchor="end" font-family="{FONT_MONO}" font-size="8.2" fill="{oled_blue}">2 TRACES</text>
  <g clip-path="url(#osc-clip-{uid})">
    <path d="{wave_secondary}" fill="none" stroke="{oled_blue}" stroke-opacity="0.55" stroke-width="1.3" stroke-linecap="round" class="osc-harm-{uid}"/>
    <path d="{wave_primary}" fill="none" stroke="{oled_green}" stroke-width="2.1" stroke-linecap="round" class="osc-wave-{uid}"/>
  </g>
  <text x="{osc_x + 9}" y="{osc_y + osc_h - 6}" font-family="{FONT_MONO}" font-size="8.2" font-weight="700" fill="{oled_yellow}">PHASE A+B</text>
  <text x="{osc_x + osc_w - 9}" y="{osc_y + osc_h - 6}" text-anchor="end" font-family="{FONT_MONO}" font-size="8.2" fill="#F3F2EE">CH 01</text>
  <text x="{osc_x + osc_w / 2:.1f}" y="177" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.6" font-weight="700" letter-spacing="0.7" fill="{p["sub"]}">AMOLED · SCOPE</text>

  <!-- Right Bottom: 4 Color-Coded Rotary Encoder Knobs -->
  <rect x="538" y="188" width="276" height="86" rx="6" fill="{p["surface"]}" stroke="{p["borderSoft"]}" stroke-width="1"/>
  {knobs_svg}
</svg>"""


def build_button(channel: str, text: str, col_key: str, primary: bool, p: dict[str, str], mode: str) -> str:
    full = f"[{channel}] {text}"
    w, h = 200, 30
    led_col = p[col_key]
    if primary:
        face_fill = "#141517" if mode == "light" else "#23262E"
        face_stroke = "#141517" if mode == "light" else p["accent"]
        well_fill = "#0A0B0D" if mode == "light" else "#0D0E11"
        text_fill = "#FAF8F4" if mode == "light" else "#F3F2EE"
        ch_fill = "#FF6B2B"
    else:
        face_fill = p["surface"]
        face_stroke = p["borderSoft"]
        well_fill = p["patternBg"]
        text_fill = p["ink"]
        ch_fill = p["sub"]
    led_bezel = "#0B0C0E" if (primary or mode == "dark") else p["patternBg"]

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(full)}">
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="5" fill="{well_fill}" stroke="{p["border"]}" stroke-width="1"/>
  <rect x="2" y="2" width="{w - 4}" height="{h - 6}" rx="3.5" fill="{face_fill}" stroke="{face_stroke}" stroke-width="0.9"/>
  <circle cx="14" cy="14" r="4.5" fill="{led_bezel}" stroke="{p["border"]}" stroke-opacity="0.45" stroke-width="0.7"/>
  <circle cx="14" cy="14" r="2.8" fill="{led_col}"/>
  <circle cx="13.2" cy="13.2" r="0.8" fill="#FFFFFF" fill-opacity="0.75"/>
  <text x="25" y="18.5" font-family="{FONT_MONO}" font-size="10.6" font-weight="700" fill="{text_fill}"><tspan fill="{ch_fill}">[{escape(channel)}]</tspan> {escape(text)}</text>
  <path d="M183 17 l5 -5 m-5 0 h5 v5" fill="none" stroke="{text_fill}" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""


def build_section(code: str, title: str, right: str, p: dict[str, str], mode: str) -> str:
    w, h = 846, 40
    vents = "".join(
        f'<rect x="{510 + i * 7}" y="15" width="3" height="10" rx="1.2" fill="{p["patternBg"]}" stroke="{p["borderSoft"]}" stroke-width="0.6"/>'
        for i in range(8)
    )
    grain = "#FFFFFF" if mode == "light" else "#677181"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(code)} // {escape(title)}">
  <defs><pattern id="brush" width="53" height="5" patternUnits="userSpaceOnUse">
    <path d="M0 1h24m8 0h11M12 3h38" fill="none" stroke="{grain}" stroke-opacity="0.15" stroke-width="0.5"/>
  </pattern></defs>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="6" fill="{p["bg"]}" stroke="{p["border"]}" stroke-width="1.1"/>
  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="6" fill="url(#brush)"/>
  <rect x="30" y="5" width="{w - 60}" height="30" rx="3.5" fill="{p["surface"]}" stroke="{p["borderSoft"]}" stroke-width="0.9"/>
  {hex_screw(16, 20, p, mode, 5.0)}
  {hex_screw(w - 16, 20, p, mode, 5.0)}
  <circle cx="46" cy="20" r="3" fill="{p["accent"]}"/>
  <circle cx="57" cy="20" r="3" fill="{p["secondary"]}"/>
  <circle cx="68" cy="20" r="3" fill="{p["tertiary"]}"/>
  <text x="84" y="24" font-family="{FONT_MONO}" font-size="12.5" font-weight="700" letter-spacing="1.0" fill="{p["ink"]}">{escape(code)} <tspan fill="{p["muted"]}">//</tspan> {escape(title)}</text>
  {vents}
  <text x="{w - 42}" y="23.5" text-anchor="end" font-family="{FONT_MONO}" font-size="9.4" font-weight="700" letter-spacing="0.8" fill="{p["sub"]}">{escape(right)}</text>
</svg>"""


def build_card(
    idx: int,
    name: str,
    mod_no: str,
    tag: str,
    d1: str,
    d2: str,
    stack: str,
    dial_label: str,
    dial_angle: float,
    p: dict[str, str],
    mode: str,
) -> str:
    w, h = 417, 196
    col = p[COLORS[idx]]

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(name)} — Eurorack Module {mod_no}">
  <title>{escape(name)} — Synth Hardware Module {mod_no}</title>
  {chassis_frame(w, h, p, mode, "surface", rx=8, screw_pad=14.5, screw_r=4.6)}
  <rect x="28" y="5" width="{w - 56}" height="3" rx="1.5" fill="{col}"/>

  <!-- Top Module Silkscreen & Patch Jacks -->
  <circle cx="31" cy="28" r="3.2" fill="{col}"/>
  <text x="41" y="31.5" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" letter-spacing="0.8" fill="{p["ink"]}">MOD {mod_no} <tspan fill="{p["muted"]}">//</tspan> {escape(tag)}</text>
  {patch_jack(314, 28, col, "IN", p, mode)}
  {patch_jack(356, 28, p["borderSoft"] if mode == "light" else p["muted"], "OUT", p, mode)}
  <line x1="22" y1="48.5" x2="{w - 22}" y2="48.5" stroke="{p["borderSoft"]}" stroke-width="0.9"/>

  <!-- Left Content: Module Name & Description -->
  <text x="25" y="84" font-family="{FONT_SANS}" font-size="30" font-weight="800" letter-spacing="-0.8" fill="{p["ink"]}">{escape(name)}</text>
  <text x="26" y="110" font-family="{FONT_SANS}" font-size="14" fill="{p["sub"]}">{escape(d1)}</text>
  <text x="26" y="132" font-family="{FONT_SANS}" font-size="14" fill="{p["sub"]}">{escape(d2)}</text>

  <!-- Right Mini Rotary Knob Dial Bay -->
  <rect x="314" y="58" width="79" height="84" rx="5" fill="{p["bg"]}" stroke="{p["borderSoft"]}" stroke-width="0.9"/>
  {rotary_knob(353.5, 91, 16.0, col, dial_angle, dial_label, p, mode, pointer_dark=True)}

  <!-- Bottom Silkscreen Spec Footer -->
  <line x1="22" y1="152.5" x2="{w - 22}" y2="152.5" stroke="{p["borderSoft"]}" stroke-width="0.9"/>
  <text x="26" y="173" font-family="{FONT_MONO}" font-size="10.5" font-weight="600" fill="{p["sub"]}">{escape(stack)}</text>
  <text x="{w - 41}" y="173" text-anchor="end" font-family="{FONT_MONO}" font-size="9.8" font-weight="700" fill="{p["ink"]}">REPO</text>
  <path d="M382 173l7 -7m-7 0h7v7" stroke="{p["ink"]}" fill="none" stroke-width="1.5" stroke-linejoin="round"/>
</svg>"""


def build_activity(mode: str, p: dict[str, str], data: dict) -> str:
    activity = data["activity"]
    first = date.fromisoformat(activity["start"])
    last = date.fromisoformat(activity["last_day"])
    rows = []
    cols = []
    for index in range(12):
        week_number = (first + timedelta(weeks=index)).isocalendar().week
        cols.append(f'<text x="{202 + index * 47}" y="53" text-anchor="middle">W{week_number:02}</text>')
    for index, module in enumerate(data["modules"]):
        weekly = activity["weeks"].get(module["repo"])
        if weekly is None:
            continue
        y = 64 + len(rows) * 31
        color = p[COLORS[index]]
        cells = []
        for column, count in enumerate(weekly):
            x = 182 + column * 47
            cells.append(f'<rect x="{x}" y="{y}" width="40" height="23" rx="3" fill="{p["patternBg"]}"/>')
            if count:
                # A lit step represents a week with commits. Each label is the exact count.
                cells.append(f'<rect x="{x}" y="{y}" width="40" height="23" rx="3" fill="{color}" fill-opacity="0.23"/>')
                cells.append(f'<path d="M{x + 2} {y + 4}v15" stroke="{color}" stroke-width="2"/>')
            mark = str(count) if count else "·"
            cells.append(f'<text x="{x + 20}" y="{y + 16}" text-anchor="middle" font-size="12" font-weight="700" fill="{p["ink"]}">{mark}</text>')
        rows.append(
            f'<circle cx="34" cy="{y + 12}" r="3" fill="{color}"/>'
            f'<text x="46" y="{y + 16}" font-family="{FONT_SANS}" font-size="14" font-weight="650" fill="{p["ink"]}">{escape(module["name"])}</text>'
            + "".join(cells)
            + f'<text x="809" y="{y + 17}" text-anchor="end" font-size="16" font-weight="700" fill="{p["ink"]}">{sum(weekly)}</text>'
        )
    caption = f'{first:%Y.%m.%d} — {last:%m.%d} / UTC'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="846" height="170" viewBox="0 0 846 170" role="img" aria-label="过去十二个完整周的项目提交记录">
  <title>默认分支提交记录 · {caption}</title>
  {chassis_frame(846, 170, p, mode, "surface", rx=8, screw_pad=14.5, screw_r=4.6)}
  <text x="30" y="30" font-family="{FONT_SANS}" font-size="18" font-weight="700" fill="{p["ink"]}">12 周提交记录</text>
  <text x="809" y="28" text-anchor="end" font-family="{FONT_MONO}" font-size="11" font-weight="600" fill="{p["sub"]}">{caption}</text>
  <g font-family="{FONT_MONO}" font-size="10" font-weight="600" fill="{p["sub"]}">
    <text x="31" y="53" font-family="{FONT_SANS}" font-size="11">项目 / 周次</text>
    {"".join(cols)}
    <text x="809" y="53" text-anchor="end">TOTAL</text>
  </g>
  <g font-family="{FONT_MONO}">{"".join(rows)}</g>
</svg>"""


def readme(data: dict) -> str:
    login = data["login"]
    base = f"https://github.com/{login}"
    raw = f"https://raw.githubusercontent.com/{login}/{login}/main/assets"
    def picture(stem: str, alternative: str, width: str) -> str:
        return (
            f'<picture><source media="(prefers-color-scheme: dark)" srcset="{raw}/{stem}-dark.svg">'
            f'<source media="(prefers-color-scheme: light)" srcset="{raw}/{stem}-light.svg">'
            f'<img src="{raw}/{stem}-light.svg" alt="{html_escape(alternative, quote=True)}" width="{width}"></picture>'
        )

    def link(url: str, img: str) -> str:
        return f'<a href="{html_escape(url, quote=True)}">{img}</a>'

    def row(items: list[str]) -> str:
        return '<p align="center">\n' + '&nbsp;&nbsp;\n'.join(items) + '\n</p>'

    overview = f'{data["name"]} · {data["bio"]}。{metrics_text(metrics(data))}。'
    parts = [row([picture("hero", overview, "846")])]
    buttons = []
    cards = []
    for index, channel in enumerate(panel_channels(data), start=1):
        btn = channel["button"]
        buttons.append(link(btn["url"], picture(f"btn-{index:02}", btn["label"], "200")))
    for module in data["modules"]:
        text = f'{module["name"]} · {"".join(module["description"])}'
        cards.append(link(f'{base}/{module["repo"]}', picture(f'card-{module["repo"].lower()}', text, "49%")))
    parts.extend([row(buttons), row([picture("sec-work", "精选项目", "846")])])
    parts.extend(row(cards[i:i + 2]) for i in range(0, len(cards), 2))
    sites = [link(m["button"]["url"], html_escape(m["name"])) for m in data["modules"] if m["button"]["kind"] == "site"]
    parts.append("<sub>在线作品　" + " · ".join(sites) + "</sub>")
    parts.append(row([picture("sec-activity", "项目提交活动", "846")]))
    parts.append(row([picture("snake", f"{login} 的 GitHub 贡献日历贪吃蛇，每日更新", "846")]))
    activity = data["activity"]
    series = "，".join(f'{m["name"]} {sum(activity["weeks"][m["repo"]])} 次' for m in data["modules"] if m["repo"] in activity["weeks"])
    parts.append(row([picture("activity", f'{activity["start"]} 至 {activity["last_day"]} 的默认分支提交。{series}。', "846")]))
    langs = sorted({lang for repo in data["repositories"].values() for lang in repo["languages"]})
    parts.append(
        f'<details>\n<summary>数据口径 · {data["date"]}</summary>\n\n'
        'REPOS 包含此主页在内的全部自有公开仓库。STARS 为这些仓库收到的 Star 总数。'
        'LIVE 按已核实返回 HTTP 200 的项目站点域名去重。'
        f'STACK 按 GitHub 在公开仓库识别到的语言去重，包含 {"、".join(langs)}。\n\n'
        '提交面板按 UTC 自周一到周日汇总三个项目默认分支的提交，包含自动提交。每个亮格标出该周的提交次数，圆点表示零次。\n\n'
        '</details>'
    )
    return "\n\n".join(parts) + "\n"


def main() -> None:
    data = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    OUT_DIR.mkdir(exist_ok=True)
    for mode, palette in PALETTES.items():
        images = {
            "hero": build_hero(mode, palette, data),
            "sec-work": build_section("PATCH 01", "SELECTED MODULES", f'{len(data["modules"]):02} PROJECT CHANNELS', palette, mode),
            "sec-activity": build_section("PATCH 02", "SIGNAL ACTIVITY", f'CH-OUT // @{data["login"]}', palette, mode),
            "activity": build_activity(mode, palette, data),
        }
        for index, channel in enumerate(panel_channels(data)):
            number = index + 1
            images[f"btn-{number:02}"] = build_button(f"CH.{number}", channel["button"]["label"], COLORS[index], index == 0, palette, mode)
        for index, module in enumerate(data["modules"]):
            images[f'card-{module["repo"].lower()}'] = build_card(
                index, module["name"], f"{index + 1:02}", module["tag"], *module["description"],
                module["stack"], module["encoder"], ENCODER_ANGLES[index], palette, mode,
            )
        for stem, drawing in images.items():
            ET.fromstring(drawing)
            (OUT_DIR / f"{stem}-{mode}.svg").write_text(drawing + "\n", encoding="utf-8", newline="\n")
    (ROOT / "README.md").write_text(readme(data), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
