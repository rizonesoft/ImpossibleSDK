#!/usr/bin/env python3
"""Render the SDK's images: python3 tools/brand.py --os <Impossible OS checkout> --brand <Impossible Brand checkout>

identity/sdk/ of Impossible Brand holds the identity, and brand/ here is a copy of it that
tools/family_sync.py keeps in step. Its icon/ has the sources: icon.svg for 48 pixels and up,
and a drawing of its own for 16, 20, 24 and 32. This writes the PNGs and icon.ico, the wordmarks,
the README banners, the social preview and the badge there, once all of them are drawn, and here
the picture of our buttons beside real WinUI's. The window in the banners is a preview of Impossible UI.

Needs rsvg-convert, ImageMagick and a Chromium (CHROME, or Playwright's). The
interface and code fonts and the wallpaper are read from the checkout's resources, the
wordmark's font (Plus Jakarta Sans, OFL) from Google Fonts while rendering.
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "brand"
SMALL = (16, 20, 24, 32)
LARGE = (48, 64, 128, 256)
SHAPES = {"{http://www.w3.org/2000/svg}" + name for name in ("svg", "defs", "linearGradient", "stop", "path", "rect", "circle")}
WORDS = {"cx", "cy", "d", "fill", "gradientUnits", "height", "id", "offset", "r", "rx", "stop-color", "stop-opacity", "stroke", "stroke-linecap", "stroke-linejoin", "stroke-opacity", "stroke-width", "viewBox", "width", "x", "x1", "x2", "y", "y1", "y2"}  # every attribute the drawings use
TAG = "One small C kit for Windows programs that Impossible&nbsp;OS will run&nbsp;too."

def icon(size):
    text = (BRAND / "icon" / (f"icon-{size}.svg" if size in SMALL else "icon.svg")).read_text(encoding="utf-8")
    box = size if size in SMALL else 48
    return text.replace(f'width="{box}" height="{box}"', f'width="{size}" height="{size}" style="display:block"', 1)


def page(resources, body, light, width=None, height=None):
    fonts = resources / "fonts"
    size = f"width:{width}px;height:{height}px;overflow:hidden" if width else "display:inline-flex;align-items:center;gap:26px;padding:20px 26px;background:transparent"
    veil = "rgba(243,246,252,.9),rgba(243,246,252,.35) 60%,rgba(243,246,252,.25)" if light else "rgba(4,10,30,.82),rgba(4,10,30,.4) 60%,rgba(4,10,30,.3)"
    ground = f"background:linear-gradient(90deg,{veil}),url({resources.as_uri()}/backgrounds/silk-{'light' if light else 'dark'}.jpg) 100% 45%/cover" if width else ""
    return f"""<!doctype html><meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@700;800&display=swap" rel="stylesheet"><style>
@font-face{{font-family:Selawik;src:url({fonts.as_uri()}/selawk.ttf)}}@font-face{{font-family:Selawik;font-weight:600;src:url({fonts.as_uri()}/selawksb.ttf)}}
@font-face{{font-family:Cascadia;src:url({fonts.as_uri()}/CascadiaCode-Regular.ttf)}}
*{{box-sizing:border-box}}body{{margin:0;position:relative;font-family:Selawik;{size};{ground}}}i{{display:block}}</style><body>{body}"""


def word(size, light):
    """The name, with SDK on an accent button of the theme."""
    ink, fill, text = ("#1B1B1B", "linear-gradient(#0067C0,#005FB8)", "#FFFFFF") if light else ("#F5F8FF", "linear-gradient(#66D0FF,#60CDFF)", "#000000")
    return (f"<div style=\"font-family:'Plus Jakarta Sans';display:flex;align-items:center;gap:{size * .24:.0f}px;font-weight:700;font-size:{size:.0f}px;line-height:1;letter-spacing:-.012em;color:{ink};white-space:nowrap\">Impossible"
            f"<span style='font-size:{size * .72:.0f}px;font-weight:800;letter-spacing:.01em;background:{fill};color:{text};padding:{size * .15:.0f}px {size * .27:.0f}px;border-radius:{size * .13:.0f}px;"
            f"box-shadow:inset 0 -2px 0 rgba(0,0,0,.22),inset 0 1px 0 rgba(255,255,255,.22)'>SDK</span></div>")


def window(width, height, light):
    """A preview of Impossible UI beside the code that draws its button."""
    z = min(height / 360, 1.12)
    ink, quiet, back, edge, control = ("#1B1B1B", "#5D5D5D", "rgba(243,243,243,.94)", "rgba(0,0,0,.09)", "#FFFFFF") if light else ("#FFFFFF", "#C5C5C5", "rgba(32,32,36,.93)", "rgba(255,255,255,.11)", "rgba(255,255,255,.07)")
    accent, on, kind, name, note = ("#005FB8", "#FFFFFF", "#0F62B5", "#8A3FA0", "#5D5D5D") if light else ("#60CDFF", "#000000", "#7CC7FF", "#D7A6FF", "#9A9A9A")
    row, code = ("rgba(0,0,0,.05)", "rgba(255,255,255,.55)") if light else ("rgba(255,255,255,.07)", "rgba(0,0,0,.28)")

    def px(value):
        return f"{value * z:.1f}px"

    glyph = "".join(f"<svg width='{px(10)}' height='{px(10)}' viewBox='0 0 10 10'>{shape}</svg>" for shape in (
        "<path d='M0 5h10' stroke='currentColor'/>", "<rect x='.5' y='.5' width='9' height='9' rx='1.4' fill='none' stroke='currentColor'/>", "<path d='M0 0l10 10M10 0L0 10' stroke='currentColor'/>"))
    title = icon(16).replace('width="16" height="16"', f'width="{16 * z:.1f}" height="{16 * z:.1f}"', 1)
    return f"""<div style="position:absolute;left:{width - 596 * z:.0f}px;top:{(height - 300 * z) / 2:.0f}px;width:{px(560)};height:{px(300)};border-radius:{px(8)};background:{back};border:1px solid {edge};box-shadow:0 {px(18)} {px(46)} rgba(0,8,36,{.22 if light else .55});color:{ink};font-size:{px(13)};overflow:hidden">
<div style="height:{px(34)};display:flex;align-items:center;gap:{px(8)};padding-left:{px(12)};font-size:{px(12)}">{title}Impossible UI preview<span style="margin-left:auto;display:flex;gap:{px(26)};padding-right:{px(18)};color:{quiet}">{glyph}</span></div>
<div style="display:grid;grid-template-columns:1fr 1.12fr;height:{px(266)}"><div style="padding:{px(16)} {px(20)};display:flex;flex-direction:column;gap:{px(15)}">
<div style="display:flex;gap:{px(8)}"><span style="background:{accent};color:{on};border-radius:{px(4)};padding:{px(7)} {px(16)};box-shadow:inset 0 -1px 0 rgba(0,0,0,.25)">Build</span><span style="background:{control};border:1px solid {edge};border-radius:{px(4)};padding:{px(6)} {px(15)}">Cancel</span></div>
<div style="display:flex;align-items:center;gap:{px(10)}"><span style="width:{px(40)};height:{px(20)};border-radius:99px;background:{accent};position:relative"><i style="position:absolute;right:{px(4)};top:{px(4)};width:{px(12)};height:{px(12)};border-radius:50%;background:{on}"></i></span>On</div>
<div style="background:{control};border:1px solid {edge};border-bottom:{px(2)} solid {accent};border-radius:{px(4)};padding:{px(7)} {px(11)}">Impossible</div>
<div style="display:flex;flex-direction:column;gap:{px(3)}"><div style="background:{row};border-radius:{px(4)};padding:{px(7)} {px(12)};position:relative"><i style="position:absolute;left:0;top:{px(8)};width:{px(3)};height:{px(16)};border-radius:2px;background:{accent}"></i>Button</div><div style="padding:{px(7)} {px(12)}">Toggle switch</div><div style="padding:{px(7)} {px(12)}">Text box</div></div></div>
<pre style="margin:0;padding:{px(16)} {px(18)};font:{px(11.2)}/1.72 Cascadia;background:{code};border-left:1px solid {edge}"><span style="color:{name}">#include</span> <span style="color:{kind}">"button.h"</span>

im_draw_button(
    &amp;surface,
    (<span style="color:{kind}">im_rect</span>){{0, 0, w, h}},
    <span style="color:{name}">IM_BUTTON_ACCENT</span>,
    <span style="color:{name}">IM_REST</span>);

<span style="color:{note}">/* one C source:
   Windows today,
   Impossible OS next */</span></pre></div></div>"""


def banner(width, height, light):
    social = height > 500
    mark, letters, small = (136, 66, 27) if social else (int(height * .24), height * .145, height * .062)
    large = icon(256).replace('width="256" height="256"', f'width="{mark}" height="{mark}"', 1)
    head = "flex-direction:column;align-items:flex-start;gap:28px" if social else f"align-items:center;gap:{height * .055:.0f}px"
    return window(width, height, light) + (
        f"<div style='position:absolute;left:{width * .05:.0f}px;top:0;bottom:0;display:flex;flex-direction:column;justify-content:center;gap:{height * .052:.0f}px'>"
        f"<div style='display:flex;{head}'>{large}{word(letters, light)}</div>"
        f"<div style='font-size:{small:.0f}px;line-height:1.35;color:{'#3f4754' if light else '#C9D6EA'};max-width:{width * .42:.0f}px'>{TAG}</div></div>")


def badge(light):
    ground, ink, edge = ("#FFFFFF", "#1B1B1B", "#D5D9DF") if light else ("#2B2B2B", "#FFFFFF", "#474747")
    return (f"<span style='display:inline-flex;align-items:center;gap:8px;height:28px;padding:0 11px 0 9px;border:1px solid {edge};border-radius:4px;background:{ground};color:{ink};font-weight:600;font-size:12.5px;white-space:nowrap'>"
            f"{icon(16)}Built with Impossible SDK</span>")


def comparison(out):
    """Our buttons beside real WinUI's, from the frames the tests compare: rest, hover, pressed and disabled, dark and light."""
    sys.path.insert(0, str(ROOT / "reference"))
    import run as ref_run
    legacy_ids = [
        f"{kind}-{state}-{theme}"
        for theme in ("Dark", "Light")
        for kind in ("button", "accent")
        for state in ("Normal", "PointerOver", "Pressed", "Disabled")
    ]
    manifest, frames = ref_run.read_reference_snapshot(ROOT / "tests/reference")
    by_id = {c.get("id", f"{c.get('control')}-{c.get('state')}-{c.get('theme')}"): c for c in manifest["cases"]}
    cases = [by_id[cid] for cid in legacy_ids if cid in by_id]
    accent_keys = ("Accent", "AccentLight1", "AccentLight2", "AccentLight3", "AccentDark1", "AccentDark2", "AccentDark3")
    accent_args = [manifest["accents"][k] for k in accent_keys]
    ours = subprocess.run([ROOT / "build/linux/test/control-shots.exe", *accent_args], capture_output=True, check=True, timeout=60).stdout
    size = 160 * 64 * 4
    width, height, zoom = 4 * 160, 4 * 64, 2
    sheets = []
    for which in (0, 1):
        pixels = bytearray(width * height * 4)
        for index, case in enumerate(cases):
            frame = ours[index * size:(index + 1) * size] if which == 0 else frames[case["file"]]
            left, top = index % 4 * 160, index // 4 * 64
            for y in range(64):
                at = ((top + y) * width + left) * 4
                pixels[at:at + 640] = frame[y * 640:(y + 1) * 640]
        sheets.append(bytes(pixels))
    with tempfile.TemporaryDirectory() as folder:
        for n, pixels in enumerate(sheets):
            Path(folder, f"{n}.bgra").write_bytes(pixels)
            subprocess.run(["convert", "-size", f"{width}x{height}", "-depth", "8", f"bgra:{folder}/{n}.bgra", "-alpha", "off", "-filter", "point", "-resize", f"{zoom * 100}%", f"{folder}/{n}.png"], check=True, timeout=60)
        subprocess.run(["convert", f"{folder}/0.png", f"{folder}/1.png", "-background", "#808890", "-splice", "8x0+0+0", "+append", "-chop", "8x0+0+0", "-strip", out], check=True, timeout=60)


def chromium():
    found = sorted((Path.home() / ".cache/ms-playwright").glob("chromium-*/chrome-linux*/chrome"), key=lambda p: int(p.parts[-3].split("-")[1]))
    given = os.environ.get("CHROME") or (found and str(found[-1]))
    if not given:
        raise SystemExit("brand: no Chromium found; set CHROME")
    return given


def still(path):
    """A drawing is put into a page that Chromium opens, so it may hold shapes and gradients of its own and nothing else."""
    text = path.read_text(encoding="utf-8")
    try:
        parts = [] if re.search(r"<[!?]", text) else list(ET.fromstring(text).iter())
    except ET.ParseError:
        parts = []
    if not parts or any(part.tag not in SHAPES or set(part.attrib) - WORDS or any("url(" in value.lower() and not re.fullmatch(r"url\(#[\w-]+\)", value) for value in part.attrib.values()) for part in parts):
        raise ValueError(f"{path} holds more than shapes and gradients of its own")


# What GitHub itself offers for a clone, whole: a pattern would let another address in, a folder of that name among them.
ADDRESSES = {start + "rizonesoft/ImpossibleBrand" + end for start in ("https://github.com/", "git@github.com:", "ssh://git@github.com/") for end in ("", ".git")}


def identity(checkout):
    """identity/sdk/ of a checkout of Impossible Brand, or why it is none."""
    checkout = checkout.resolve()
    home, build = checkout / "identity/sdk", checkout / "build"
    told = [subprocess.run(["git", "-C", checkout, *words], capture_output=True, text=True).stdout.strip() if checkout.is_dir() else "" for words in
            (["rev-parse", "--show-toplevel"], ["remote", "get-url", "origin"], ["ls-files", "identity/sdk/icon/icon.svg"])]
    # The same place with an account named or a last slash. These are the characters that RFC 3986 gives an account: none of them ends it, so the host follows the @.
    address = re.sub(r"\Ahttps://[A-Za-z0-9._~%!$&'()*+,;=:-]+@", "https://", told[1]).removesuffix("/")
    if not told[0] or Path(told[0]).resolve() != checkout or address not in ADDRESSES or not told[2] or not (home / "icon/icon.svg").is_file():
        raise ValueError(f"{checkout} is no checkout of Impossible Brand with the identity of the SDK")
    if home.resolve() != home or build.resolve() != build or any(path.is_symlink() for path in home.rglob("*")):
        raise ValueError(f"{checkout} has a link in identity/sdk or for build")
    return home


def files(folder):
    return {path.relative_to(folder): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def exchange(one, other):
    """Two folders of one disk change places in one step, so neither is ever missing (renameat2 of Linux)."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(-100, os.fsencode(one), -100, os.fsencode(other), 2):  # AT_FDCWD twice, RENAME_EXCHANGE
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number), str(other))


def main():
    global BRAND  # everything below reads and writes a folder of its own until all is drawn
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--os", type=Path, required=True, help="a checkout of Impossible OS, for its fonts and wallpaper")
    parser.add_argument("--brand", type=Path, required=True, help="a checkout of Impossible Brand, whose identity/sdk/ is drawn again")
    options = parser.parse_args()
    resources = (options.os / "resources").resolve()
    if not (resources / "fonts/selawk.ttf").is_file():
        parser.error(f"{resources} does not have the fonts")
    try:
        home = identity(options.brand)
    except ValueError as error:
        parser.error(str(error))
    images = ROOT / "docs/images"
    images.mkdir(exist_ok=True)
    build = home.parents[1] / "build"  # on the disk of the art, and outside of it: neither Git nor the pack looks there
    build.mkdir(exist_ok=True)
    aside = Path(tempfile.mkdtemp(dir=build, prefix="sdk-identity-"))
    BRAND, spare = aside / "sdk", None  # spare: what the folder here holds when nothing in it is the only copy
    try:
        with tempfile.TemporaryDirectory(dir=images, prefix="buttons-") as folder:
            buttons = Path(folder, "buttons.png")
            shutil.copytree(home, BRAND)
            for path in sorted((BRAND / "icon").glob("*.svg")):
                still(path)
            before = files(BRAND)
            draw(resources)
            comparison(buttons)
            spare = files(BRAND)
            exchange(BRAND, home)
            try:
                if files(BRAND) != before:  # the old folder is here now, with whatever was saved in it meanwhile
                    raise SystemExit(f"brand: {home} was changed while this drew, and stays as it is")
                os.replace(buttons, images / "buttons.png")
                spare = before
            except BaseException:
                exchange(BRAND, home)
                raise
    except ValueError as error:
        parser.error(str(error))
    finally:
        if spare in (None, files(BRAND)):
            shutil.rmtree(aside)
        else:
            print(f"brand: {BRAND} holds what was in {home}, or was saved there, while this ran. Nothing deletes it.", file=sys.stderr)


def draw(resources):
    chrome, png = chromium(), BRAND / "png"
    png.mkdir(exist_ok=True)
    for size in SMALL + LARGE:
        source = BRAND / "icon" / (f"icon-{size}.svg" if size in SMALL else "icon.svg")
        subprocess.run(["rsvg-convert", "-w", str(size), source, "-o", png / f"icon-{size}.png"], check=True, timeout=60)
    subprocess.run(["convert", *(png / f"icon-{s}.png" for s in (*SMALL, 48, 64, 256)), BRAND / "icon.ico"], check=True, timeout=60)
    with tempfile.TemporaryDirectory() as folder:
        def shot(name, html, width, height, scale, trim):
            source, out = Path(folder, "page.html"), BRAND / f"{name}.png"
            source.write_text(html, encoding="utf-8")
            out.unlink(missing_ok=True)  # a Chromium that saves nothing ends well too, and the picture from before is no new one
            subprocess.run([chrome, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files", "--virtual-time-budget=6000", "--default-background-color=00000000",
                            f"--force-device-scale-factor={scale}", f"--window-size={width},{height}", f"--screenshot={out}", source.as_uri()], check=True, capture_output=True, timeout=120)
            subprocess.run(["convert", out, *(["-trim", "+repage", "-bordercolor", "none", "-border", "8"] if trim else []), "-strip", out], check=True, timeout=60)
        for light in (False, True):
            on = "light" if light else "dark"
            shot(f"banner-{on}", page(resources, banner(1280, 360, light), light, 1280, 360), 1280, 360, 2, False)
            shot(f"wordmark-{on}", page(resources, icon(128) + word(76, light), light), 1000, 240, 2, True)
            shot(f"badge-{on}", page(resources, badge(light), light), 400, 120, 2, True)
        shot("social-preview", page(resources, banner(1280, 640, False), False, 1280, 640), 1280, 640, 1, False)


if __name__ == "__main__":
    main()
