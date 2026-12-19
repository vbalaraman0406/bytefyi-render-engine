import math
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = os.path.join(os.path.dirname(__file__), "fonts")

_FONT_CACHE: Dict[Tuple[str, str, int], ImageFont.FreeTypeFont] = {}
_IMAGE_CACHE: Dict[str, Image.Image] = {}


def get_font(font_family: str, font_weight: str, size_px: int) -> ImageFont.FreeTypeFont:
    """Resolve bundled Inter / InterDisplay TrueType font with caching."""
    w_str = str(font_weight or "400").strip().lower()
    key = (font_family or "Inter", w_str, size_px)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    weight_num = 400
    if w_str in ("bold", "700"):
        weight_num = 700
    elif w_str in ("extrabold", "800"):
        weight_num = 800
    elif w_str in ("black", "900"):
        weight_num = 900
    elif w_str in ("semibold", "600"):
        weight_num = 600
    elif w_str in ("medium", "500"):
        weight_num = 500
    else:
        try:
            weight_num = int(w_str)
        except ValueError:
            weight_num = 400

    use_display = size_px >= 54
    prefix = "InterDisplay" if use_display else "Inter"
    if weight_num >= 900:
        fname = f"{prefix}-Black.ttf"
    elif weight_num >= 800:
        fname = f"{prefix}-ExtraBold.ttf"
    elif weight_num >= 700:
        fname = f"{prefix}-Bold.ttf"
    elif weight_num >= 600:
        fname = f"{prefix}-SemiBold.ttf"
    elif weight_num >= 500:
        fname = f"{prefix}-Medium.ttf"
    else:
        fname = f"{prefix}-Regular.ttf"

    fpath = os.path.join(FONTS_DIR, fname)
    if not os.path.exists(fpath):
        fpath = os.path.join(FONTS_DIR, "Inter-Bold.ttf")

    font = ImageFont.truetype(fpath, max(8, size_px))
    _FONT_CACHE[key] = font
    return font


def parse_dim(val: Any, ref: float, default: float = 0.0) -> float:
    """Parse timeline dimension ('50%', '540px', 540) relative to ref."""
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return default
    if s.endswith("%"):
        try:
            return (float(s[:-1]) / 100.0) * ref
        except ValueError:
            return default
    if s.endswith("px"):
        s = s[:-2].strip()
    try:
        return float(s)
    except ValueError:
        return default


def parse_color(color_str: Optional[str], opacity_mult: float = 1.0) -> Tuple[int, int, int, int]:
    """Parse hex (#RGB, #RRGGBB, #RRGGBBAA) or rgba() color string into (R, G, B, A) tuple."""
    if not color_str:
        return (0, 0, 0, 0)
    s = str(color_str).strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            r, g, b = (int(c * 2, 16) for c in h)
            a = 255
        elif len(h) == 6:
            r = int(h[0:2], 16)
            g = int(h[2:4], 16)
            b = int(h[4:6], 16)
            a = 255
        elif len(h) == 8:
            r = int(h[0:2], 16)
            g = int(h[2:4], 16)
            b = int(h[4:6], 16)
            a = int(h[6:8], 16)
        else:
            return (255, 255, 255, int(255 * opacity_mult))
        return (r, g, b, max(0, min(255, int(round(a * opacity_mult)))))

    m = re.match(r"rgba?\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)(?:\s*,\s*([0-9.]+))?\s*\)", s, re.I)
    if m:
        r = int(float(m.group(1)))
        g = int(float(m.group(2)))
        b = int(float(m.group(3)))
        a_val = float(m.group(4)) if m.group(4) is not None else 1.0
        a = int(round((a_val * 255 if a_val <= 1.0 else a_val) * opacity_mult))
        return (
            max(0, min(255, r)),
            max(0, min(255, g)),
            max(0, min(255, b)),
            max(0, min(255, a)),
        )
    return (255, 255, 255, int(255 * opacity_mult))


def draw_vector_icon(
    draw: ImageDraw.ImageDraw,
    icon_type: str,
    cx: float,
    cy: float,
    size: float,
    opacity: float = 1.0,
) -> None:
    """Draw anti-aliased broadcast vector icons for ⚡, 🟢, and 🎙️."""
    if icon_type == "bolt":
        h = size * 0.95
        w = size * 0.65
        pts = [
            (cx + w * 0.12, cy - h * 0.50),
            (cx - w * 0.48, cy + h * 0.06),
            (cx - w * 0.04, cy + h * 0.06),
            (cx - w * 0.18, cy + h * 0.50),
            (cx + w * 0.48, cy - h * 0.08),
            (cx + w * 0.04, cy - h * 0.08),
        ]
        draw.polygon(pts, fill=parse_color("#FACC15", opacity))
    elif icon_type == "green_dot":
        r_outer = size * 0.46
        r_inner = size * 0.28
        draw.ellipse(
            [cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer],
            fill=parse_color("rgba(16, 185, 129, 0.28)", opacity),
        )
        draw.ellipse(
            [cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner],
            fill=parse_color("#10B981", opacity),
        )
        r_spec = size * 0.09
        draw.ellipse(
            [
                cx - r_inner * 0.45,
                cy - r_inner * 0.45,
                cx - r_inner * 0.45 + r_spec * 2,
                cy - r_inner * 0.45 + r_spec * 2,
            ],
            fill=parse_color("rgba(255, 255, 255, 0.75)", opacity),
        )
    elif icon_type == "mic":
        c_cyan = parse_color("#38BDF8", opacity)
        mw = size * 0.34
        mh = size * 0.52
        top_y = cy - size * 0.44
        draw.rounded_rectangle(
            [cx - mw / 2, top_y, cx + mw / 2, top_y + mh],
            radius=mw / 2,
            fill=c_cyan,
        )
        arc_w = size * 0.56
        arc_top = cy - size * 0.22
        arc_bot = cy + size * 0.22
        draw.arc(
            [cx - arc_w / 2, arc_top, cx + arc_w / 2, arc_bot],
            start=0,
            end=180,
            fill=c_cyan,
            width=max(2, int(size * 0.09)),
        )
        stem_top = arc_bot
        stem_bot = cy + size * 0.42
        sw = max(2, int(size * 0.09))
        draw.line([(cx, stem_top), (cx, stem_bot)], fill=c_cyan, width=sw)
        bw = size * 0.36
        draw.line([(cx - bw / 2, stem_bot), (cx + bw / 2, stem_bot)], fill=c_cyan, width=sw)


def extract_leading_icon(text: str) -> Tuple[Optional[str], str]:
    """Detect and strip leading emoji that Inter font lacks so we can draw a crisp vector icon."""
    s = text.strip()
    if s.startswith("⚡"):
        return "bolt", s[1:].lstrip()
    if s.startswith("🟢"):
        return "green_dot", s[1:].lstrip()
    if s.startswith("🎙️"):
        return "mic", s[2:].lstrip()
    if s.startswith("🎙"):
        return "mic", s[1:].lstrip()
    return None, text


def wrap_text_lines(
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: float,
) -> List[str]:
    """Word-wrap text within max_width while preserving explicit newlines."""
    paragraphs = text.split("\n")
    lines: List[str] = []
    for para in paragraphs:
        words = para.split(" ")
        if not words:
            lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            candidate = f"{cur} {w}" if cur else w
            bbox = font.getbbox(candidate)
            w_px = (bbox[2] - bbox[0]) if bbox else 0
            if w_px <= max_width or not cur:
                cur = candidate
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def render_shape_layer(
    canvas: Image.Image,
    el: Dict[str, Any],
    W: int,
    H: int,
    opacity: float = 1.0,
    y_offset: float = 0.0,
) -> None:
    """Render a shape element onto RGB canvas with true RGBA alpha blending & 2x supersampling."""
    w = parse_dim(el.get("width"), W, W)
    h = parse_dim(el.get("height"), H, H)
    cx = parse_dim(el.get("x"), W, W / 2.0)
    cy = parse_dim(el.get("y"), H, H / 2.0) + y_offset
    x_anchor = parse_dim(el.get("x_anchor"), 1.0, 0.5)
    y_anchor = parse_dim(el.get("y_anchor"), 1.0, 0.5)

    left = cx - w * x_anchor
    top = cy - h * y_anchor
    right = left + w
    bottom = top + h

    fill_rgba = parse_color(el.get("fill_color"), opacity)
    raw_stroke_color = el.get("stroke_color") or el.get("border_color")
    raw_stroke_width = el.get("stroke_width") if el.get("stroke_width") is not None else el.get("border_width")
    stroke_rgba = parse_color(raw_stroke_color, opacity) if raw_stroke_color else (0, 0, 0, 0)
    stroke_w = parse_dim(raw_stroke_width, W, 0.0)
    radius = parse_dim(el.get("border_radius"), min(w, h), 0.0)
    if "A 50 50" in str(el.get("path") or ""):
        radius = min(w, h) / 2.0

    # Full-canvas solid background
    if left <= 0 and top <= 0 and right >= W and bottom >= H and radius == 0:
        draw = ImageDraw.Draw(canvas, "RGBA")
        draw.rectangle([0, 0, W, H], fill=fill_rgba)
        return

    # Crisp thin grid lines / VWAP line
    if (w <= 4 or h <= 4) and radius == 0:
        draw = ImageDraw.Draw(canvas, "RGBA")
        if h == 3 and str(el.get("fill_color", "")).upper() == "#FACC15":
            glow_c = parse_color("rgba(250, 204, 21, 0.18)", opacity)
            draw.rectangle([int(left), int(top - 3), int(right), int(bottom + 3)], fill=glow_c)
        draw.rectangle(
            [int(round(left)), int(round(top)), int(round(right)), int(round(bottom))],
            fill=fill_rgba,
        )
        return

    pad = int(math.ceil(stroke_w + 10))
    p_left = max(0, int(math.floor(left - pad)))
    p_top = max(0, int(math.floor(top - pad)))
    p_right = min(W, int(math.ceil(right + pad)))
    p_bot = min(H, int(math.ceil(bottom + pad)))
    pw = p_right - p_left
    ph = p_bot - p_top
    if pw <= 0 or ph <= 0:
        return

    scale = 2
    patch = Image.new("RGBA", (pw * scale, ph * scale), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(patch, "RGBA")

    rx0 = (left - p_left) * scale
    ry0 = (top - p_top) * scale
    rx1 = (right - p_left) * scale
    ry1 = (bottom - p_top) * scale
    rr = radius * scale
    sw = int(round(stroke_w * scale))

    if 28 <= w <= 36 and radius == 4 and fill_rgba[3] > 200:
        glow_col = (fill_rgba[0], fill_rgba[1], fill_rgba[2], int(36 * opacity))
        pdraw.rounded_rectangle(
            [rx0 - 4, ry0 - 4, rx1 + 4, ry1 + 4],
            radius=rr + 4,
            fill=glow_col,
        )

    pdraw.rounded_rectangle(
        [rx0, ry0, rx1, ry1],
        radius=rr,
        fill=fill_rgba,
        outline=stroke_rgba if sw > 0 else None,
        width=sw if sw > 0 else 1,
    )

    smooth_patch = patch.resize((pw, ph), resample=Image.Resampling.LANCZOS)
    canvas.paste(smooth_patch, (p_left, p_top), smooth_patch)


def render_text_layer(
    canvas: Image.Image,
    el: Dict[str, Any],
    W: int,
    H: int,
    opacity: float = 1.0,
    y_offset: float = 0.0,
) -> None:
    """Render a text element onto RGB canvas with bundled Inter typography and vector icons."""
    raw_text = str(el.get("text") or "")
    if not raw_text.strip():
        return

    w = parse_dim(el.get("width"), W, W * 0.86)
    cx = parse_dim(el.get("x"), W, W / 2.0)
    cy = parse_dim(el.get("y"), H, H / 2.0) + y_offset

    x_anchor = parse_dim(el.get("x_anchor"), 1.0, 0.5)
    y_anchor = parse_dim(el.get("y_anchor"), 1.0, 0.5)

    font_size = int(round(parse_dim(el.get("font_size"), H, 28.0)))
    font_family = str(el.get("font_family") or "Inter")
    font_weight = str(el.get("font_weight") or "700")
    font = get_font(font_family, font_weight, font_size)

    line_height_mult = parse_dim(el.get("line_height"), 1.0, 1.22)
    if line_height_mult <= 0:
        line_height_mult = 1.22

    icon_type, clean_text = extract_leading_icon(raw_text)
    icon_advance = (font_size * 1.15) if icon_type else 0.0

    lines = wrap_text_lines(clean_text, font, max(60.0, w - icon_advance))
    line_px = font_size * line_height_mult
    total_text_h = font_size + max(0, len(lines) - 1) * line_px

    h = parse_dim(el.get("height"), H, total_text_h)
    box_left = cx - w * x_anchor
    box_top = cy - h * y_anchor

    t_align = str(el.get("text_alignment") or "").strip().lower()
    if not t_align:
        x_al = parse_dim(el.get("x_alignment"), 1.0, 0.5)
        if x_al <= 0.15:
            t_align = "left"
        elif x_al >= 0.85:
            t_align = "right"
        else:
            t_align = "center"

    y_align = parse_dim(el.get("y_alignment"), 1.0, 0.5)
    fill_rgba = parse_color(el.get("fill_color", "#FFFFFF"), opacity)

    if y_align <= 0.15:
        start_y = box_top
    elif y_align >= 0.85:
        start_y = box_top + h - total_text_h
    else:
        start_y = box_top + (h - total_text_h) / 2.0

    draw = ImageDraw.Draw(canvas, "RGBA")

    for idx, line in enumerate(lines):
        bbox = font.getbbox(line) if line else (0, 0, 0, font_size)
        lw = (bbox[2] - bbox[0]) if bbox else 0
        top_trim = bbox[1] if bbox else 0

        eff_w = lw + (icon_advance if idx == 0 else 0.0)
        if t_align == "left":
            line_x = box_left
        elif t_align == "right":
            line_x = box_left + w - eff_w
        else:
            line_x = box_left + (w - eff_w) / 2.0

        line_y = start_y + idx * line_px

        if idx == 0 and icon_type:
            icon_cx = line_x + font_size * 0.45
            icon_cy = line_y + font_size * 0.52
            draw_vector_icon(draw, icon_type, icon_cx, icon_cy, font_size * 0.92, opacity=opacity)
            text_x = line_x + icon_advance
        else:
            text_x = line_x

        draw.text((text_x, line_y - top_trim * 0.35), line, font=font, fill=fill_rgba)


def render_image_layer(
    canvas: Image.Image,
    el: Dict[str, Any],
    W: int,
    H: int,
    opacity: float = 1.0,
    y_offset: float = 0.0,
) -> None:
    """Render an external/cached image element onto RGB canvas with optional border_radius."""
    src_url = el.get("source")
    if not src_url:
        return
    try:
        if src_url not in _IMAGE_CACHE:
            req = urllib.request.Request(src_url, headers={"User-Agent": "ByteFYIRenderEngine/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
            tmp_f = tempfile.NamedTemporaryFile(delete=False, suffix=".img")
            tmp_f.write(data)
            tmp_f.close()
            _IMAGE_CACHE[src_url] = Image.open(tmp_f.name).convert("RGBA")
            os.unlink(tmp_f.name)
        img = _IMAGE_CACHE[src_url]
        w = max(1, int(round(parse_dim(el.get("width"), W, img.width))))
        h = max(1, int(round(parse_dim(el.get("height"), H, img.height))))
        cx = parse_dim(el.get("x"), W, W / 2.0)
        cy = parse_dim(el.get("y"), H, H / 2.0) + y_offset

        fit_mode = str(el.get("fit") or "cover").lower()
        if fit_mode == "contain":
            scale = min(w / float(img.width), h / float(img.height))
            nw = max(1, int(round(img.width * scale)))
            nh = max(1, int(round(img.height * scale)))
            resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
            left = int(round(cx - nw / 2.0))
            top = int(round(cy - nh / 2.0))
        else:
            resized = img.resize((w, h), Image.Resampling.LANCZOS)
            left = int(round(cx - w / 2.0))
            top = int(round(cy - h / 2.0))

        radius = parse_dim(el.get("border_radius"), min(resized.width, resized.height), 0.0)
        if radius > 0:
            mask = Image.new("L", resized.size, 0)
            mdraw = ImageDraw.Draw(mask)
            mdraw.rounded_rectangle([0, 0, resized.width, resized.height], radius=radius, fill=255)
            r, g, b, a = resized.split()
            a = Image.composite(a, Image.new("L", resized.size, 0), mask)
            resized = Image.merge("RGBA", (r, g, b, a))

        if opacity < 1.0:
            r, g, b, a = resized.split()
            a = a.point(lambda p: int(p * opacity))
            resized = Image.merge("RGBA", (r, g, b, a))
        canvas.paste(resized, (left, top), resized)
    except Exception as exc:
        print(f"[renderer] Image load warning ({src_url}): {exc}")


def draw_scene_progress_bar(frame: Image.Image, W: int, prog: float) -> None:
    """Draw smooth live progress indicator inside the AI Desk Note card."""
    draw = ImageDraw.Draw(frame, "RGBA")
    bar_left = 90
    bar_right = W - 90
    bar_y = 1716
    draw.rounded_rectangle(
        [bar_left, bar_y, bar_right, bar_y + 5],
        radius=2,
        fill=(51, 65, 85, 130),
    )
    fill_w = max(6, int((bar_right - bar_left) * prog))
    draw.rounded_rectangle(
        [bar_left, bar_y, bar_left + fill_w, bar_y + 5],
        radius=2,
        fill=(56, 189, 248, 235),
    )


def render_composite_frame_at_time(
    t: float,
    visual_elements: List[Dict[str, Any]],
    bg_canvas: Image.Image,
    W: int,
    H: int,
    scene_windows: List[Tuple[float, float]],
    show_desk_progress: bool = False,
) -> Image.Image:
    """Render a single composite RGB frame at timestamp t (seconds)."""
    frame = bg_canvas.copy()
    for el in visual_elements:
        el_t = float(el.get("time") or 0.0)
        el_d = float(el.get("duration") or 0.0)
        if t < el_t or t >= (el_t + el_d - 1e-4):
            continue

        rel_t = t - el_t
        opacity = 1.0
        y_offset = 0.0

        anims = el.get("animations") or []
        for anim in anims:
            a_dur = float(anim.get("duration") or 0.25)
            if a_dur > 0 and rel_t < a_dur:
                p = max(0.0, min(1.0, rel_t / a_dur))
                eased = 1.0 - (1.0 - p) ** 3
                opacity *= eased
                y_offset += (1.0 - eased) * 10.0

        etype = el.get("type")
        if etype == "shape":
            render_shape_layer(frame, el, W, H, opacity=opacity, y_offset=y_offset)
        elif etype == "text":
            render_text_layer(frame, el, W, H, opacity=opacity, y_offset=y_offset)
        elif etype == "image":
            render_image_layer(frame, el, W, H, opacity=opacity, y_offset=y_offset)

    if show_desk_progress:
        for s_start, s_end in scene_windows:
            if s_start <= t < s_end and (s_end - s_start) > 10.0:
                prog = max(0.0, min(1.0, (t - s_start) / (s_end - s_start)))
                draw_scene_progress_bar(frame, W, prog)
                break

    return frame


def download_url_to_temp(url: str, suffix: str = ".bin") -> Optional[str]:
    """Download media URL (audio or video clip) to a temporary file."""
    if not url:
        return None
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; ByteFYIRenderEngine/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
        if not data or len(data) < 500:
            return None
        tmp_f = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        tmp_f.write(data)
        tmp_f.close()
        return tmp_f.name
    except Exception as exc:
        print(f"[renderer] Warning: could not download {url}: {exc}")
        return None


def _render_template_modifications_to_mp4(payload: Dict[str, Any], output_mp4_path: str) -> Dict[str, Any]:
    """
    Support multi-clip template modifications payload (used by Daliy-AI-Videos-V3):
    { "template_id": "...", "modifications": { "duration": ..., "video_1.source": ..., "Audio-1.source": ... } }
    """
    t0 = time.time()
    mods = payload.get("modifications") or {}
    W, H, fps = 1080, 1920, 30
    total_duration = float(mods.get("duration") or 60.0)

    clip_specs: List[Tuple[str, float]] = []
    for idx in range(1, 12):
        v_url = mods.get(f"video_{idx}.source") or mods.get(f"Video-{idx}.source")
        v_dur = float(mods.get(f"video_{idx}.duration") or (total_duration / 6.0))
        if v_url:
            clip_specs.append((str(v_url), v_dur))

    audio_url = (
        mods.get("Audio-1.source")
        or mods.get("Audio-TTS.source")
        or mods.get("audio_1.source")
        or mods.get("audio.source")
    )
    audio_path = download_url_to_temp(str(audio_url), suffix=".mp3") if audio_url else None

    image_url = (
        mods.get("Image-2.source")
        or mods.get("Image-1.source")
        or mods.get("image_1.source")
        or mods.get("image.source")
    )

    temp_files: List[str] = []
    segment_files: List[str] = []
    try:
        if not clip_specs and image_url:
            raw_img = download_url_to_temp(str(image_url), suffix="_raw_img.png")
            if raw_img:
                temp_files.append(raw_img)
                seg_out = tempfile.NamedTemporaryFile(delete=False, suffix="_seg_img.mp4").name
                temp_files.append(seg_out)
                cmd = [
                    "ffmpeg",
                    "-y",
                    "-loop",
                    "1",
                    "-i",
                    raw_img,
                    "-t",
                    f"{total_duration:.2f}",
                    "-vf",
                    f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps}",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "24",
                    "-pix_fmt",
                    "yuv420p",
                    seg_out,
                ]
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                segment_files.append(seg_out)

        for i, (v_url, v_dur) in enumerate(clip_specs):
            raw_clip = download_url_to_temp(v_url, suffix=f"_raw_{i}.mp4")
            if not raw_clip:
                continue
            temp_files.append(raw_clip)
            seg_out = tempfile.NamedTemporaryFile(delete=False, suffix=f"_seg_{i}.mp4").name
            temp_files.append(seg_out)
            cmd = [
                "ffmpeg",
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                raw_clip,
                "-t",
                f"{v_dur:.2f}",
                "-vf",
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps}",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "26",
                "-maxrate",
                "2000k",
                "-bufsize",
                "4000k",
                "-pix_fmt",
                "yuv420p",
                seg_out,
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            segment_files.append(seg_out)

        if not segment_files:
            raise RuntimeError("No valid video clips could be downloaded from modifications")

        concat_list = tempfile.NamedTemporaryFile(delete=False, mode="w", suffix="_concat.txt")
        for sf in segment_files:
            concat_list.write(f"file '{sf}'\n")
        concat_list.close()
        temp_files.append(concat_list.name)

        os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)
        final_cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list.name]
        if audio_path and os.path.exists(audio_path):
            temp_files.append(audio_path)
            final_cmd.extend(["-i", audio_path, "-c:a", "aac", "-b:a", "192k", "-shortest"])
        else:
            final_cmd.extend(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=44100",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-t",
                    f"{total_duration:.2f}",
                ]
            )
        final_cmd.extend(["-c:v", "copy", "-movflags", "+faststart", output_mp4_path])
        subprocess.run(final_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        for tf in temp_files:
            if os.path.exists(tf):
                try:
                    os.unlink(tf)
                except OSError:
                    pass

    return {
        "width": W,
        "height": H,
        "frame_rate": fps,
        "duration": total_duration,
        "file_size": os.path.getsize(output_mp4_path),
        "render_time_seconds": round(time.time() - t0, 2),
    }


def extract_bg_video_frame(video_url: str, W: int, H: int) -> Optional[Image.Image]:
    """Extract a high-resolution frame from a background video element for fast compositing."""
    tmp_vid = download_url_to_temp(video_url, suffix=".mp4")
    if not tmp_vid:
        return None
    tmp_png = tempfile.NamedTemporaryFile(delete=False, suffix=".png").name
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                "00:00:01",
                "-i",
                tmp_vid,
                "-frames:v",
                "1",
                "-vf",
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                tmp_png,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        img = Image.open(tmp_png).convert("RGB")
        return img
    except Exception:
        return None
    finally:
        for p in (tmp_vid, tmp_png):
            if os.path.exists(p):
                try:
                    os.unlink(p)
                except OSError:
                    pass


def render_timeline_payload_to_mp4(
    payload: Dict[str, Any],
    output_mp4_path: str,
    save_preview_frames_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Render a declarative JSON timeline payload dictionary into an H.264 + AAC MP4 file.
    Supports:
      - `{ "mode": "keeps_commercial", ... }` (or `source.mode == "keeps_commercial"`)
      - `{ "source": { "elements": [...] } }`
      - `{ "template_id": "...", "modifications": {...} }`
    """
    source_obj = payload.get("source", payload)
    if payload.get("mode") == "keeps_commercial" or (
        isinstance(source_obj, dict) and source_obj.get("mode") == "keeps_commercial"
    ):
        return _render_keeps_commercial_to_mp4(
            source_obj if isinstance(source_obj, dict) and source_obj.get("mode") == "keeps_commercial" else payload,
            output_mp4_path,
        )

    if payload.get("mode") == "keeps_story_commercial" or (
        isinstance(source_obj, dict) and source_obj.get("mode") == "keeps_story_commercial"
    ):
        return _render_keeps_story_commercial_to_mp4(
            source_obj if isinstance(source_obj, dict) and source_obj.get("mode") == "keeps_story_commercial" else payload,
            output_mp4_path,
        )

    if payload.get("mode") == "keeps_editorial" or (
        isinstance(source_obj, dict) and source_obj.get("mode") == "keeps_editorial"
    ):
        return _render_keeps_editorial_to_mp4(
            source_obj if isinstance(source_obj, dict) and source_obj.get("mode") == "keeps_editorial" else payload,
            output_mp4_path,
        )

    if payload.get("mode") == "daily_life_masterclass" or (
        isinstance(source_obj, dict) and source_obj.get("mode") == "daily_life_masterclass"
    ):
        return _render_daily_life_masterclass_to_mp4(
            source_obj if isinstance(source_obj, dict) and source_obj.get("mode") == "daily_life_masterclass" else payload,
            output_mp4_path,
        )

    if payload.get("mode") == "cyber_single_reel" or (
        isinstance(source_obj, dict) and source_obj.get("mode") == "cyber_single_reel"
    ):
        return _render_cyber_single_reel_to_mp4(
            source_obj if isinstance(source_obj, dict) and source_obj.get("mode") == "cyber_single_reel" else payload,
            output_mp4_path,
        )

    if "modifications" in payload and "source" not in payload:
        return _render_template_modifications_to_mp4(payload, output_mp4_path)

    t0 = time.time()
    source = payload.get("source", payload)
    W = int(source.get("width") or 1080)
    H = int(source.get("height") or 1920)
    fps = int(source.get("frame_rate") or 30)
    elements: List[Dict[str, Any]] = source.get("elements") or []

    max_el_end = 0.0
    for el in elements:
        end_t = float(el.get("time") or 0.0) + float(el.get("duration") or 0.0)
        if end_t > max_el_end:
            max_el_end = end_t
    total_duration = float(source.get("duration") or max_el_end or 60.0)
    total_frames = max(1, int(round(total_duration * fps)))

    show_desk_progress = any("LIVE AI DESK NOTE" in str(el.get("text") or "") for el in elements)

    bg_elements: List[Dict[str, Any]] = []
    fg_elements: List[Dict[str, Any]] = []
    audio_elements: List[Dict[str, Any]] = []
    video_bg_elements: List[Dict[str, Any]] = []

    for el in elements:
        etype = el.get("type")
        if etype == "audio":
            audio_elements.append(el)
            continue
        if etype == "video":
            video_bg_elements.append(el)
            continue
        el_t = float(el.get("time") or 0.0)
        el_d = float(el.get("duration") or total_duration)
        has_anim = bool(el.get("animations"))
        if el_t == 0.0 and abs(el_d - total_duration) < 0.5 and not has_anim:
            bg_elements.append(el)
        else:
            fg_elements.append(el)

    bg_canvas = Image.new("RGB", (W, H), (9, 13, 22))
    if video_bg_elements:
        vid_frame = extract_bg_video_frame(str(video_bg_elements[0].get("source") or ""), W, H)
        if vid_frame is not None:
            bg_canvas = vid_frame

    for el in bg_elements:
        if el.get("type") == "shape":
            render_shape_layer(bg_canvas, el, W, H)
        elif el.get("type") == "text":
            render_text_layer(bg_canvas, el, W, H)
        elif el.get("type") == "image":
            render_image_layer(bg_canvas, el, W, H)

    raw_boundaries = sorted(
        {0.0, round(total_duration, 3)}
        | {
            round(float(e.get("time") or 0.0), 3)
            for e in fg_elements
            if float(e.get("duration") or 0.0) >= 2.0 and float(e.get("time") or 0.0) > 1.0
        }
        | {
            round(float(e.get("time") or 0.0) + float(e.get("duration") or 0.0), 3)
            for e in fg_elements
            if float(e.get("duration") or 0.0) >= 2.0
        }
    )
    boundaries: List[float] = []
    for b in raw_boundaries:
        if not boundaries or (b - boundaries[-1]) >= 0.8:
            boundaries.append(b)
    if boundaries[-1] != round(total_duration, 3):
        boundaries[-1] = round(total_duration, 3)

    scene_windows: List[Tuple[float, float]] = []
    for i in range(len(boundaries) - 1):
        if boundaries[i + 1] - boundaries[i] >= 1.0:
            scene_windows.append((boundaries[i], boundaries[i + 1]))

    steady_scene_cache: Dict[int, Image.Image] = {}
    for s_idx, (s_start, s_end) in enumerate(scene_windows):
        mid_t = s_start + min(1.5, (s_end - s_start) * 0.5)
        steady_scene_cache[s_idx] = render_composite_frame_at_time(
            mid_t, fg_elements, bg_canvas, W, H, scene_windows=[], show_desk_progress=False
        )

    if save_preview_frames_dir:
        os.makedirs(save_preview_frames_dir, exist_ok=True)
        for s_idx, (s_start, s_end) in enumerate(scene_windows):
            preview_img = steady_scene_cache[s_idx].copy()
            if show_desk_progress and (s_end - s_start) > 10.0:
                draw_scene_progress_bar(preview_img, W, 0.5)
            preview_img.save(os.path.join(save_preview_frames_dir, f"scene_{s_idx + 1}.png"))

    audio_paths: List[Tuple[str, float, float]] = []
    for a_el in audio_elements[:2]:
        a_url = a_el.get("source")
        if not a_url:
            continue
        a_path = download_url_to_temp(str(a_url), suffix=".mp3")
        if a_path and os.path.exists(a_path):
            vol = parse_dim(a_el.get("volume"), 1.0, 1.0)
            fade_out = float(a_el.get("audio_fade_out") or 0.8)
            audio_paths.append((a_path, vol, fade_out))

    os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)

    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(fps),
        "-i",
        "-",
    ]

    if len(audio_paths) >= 2:
        p0, vol0, fade0 = audio_paths[0]
        p1, vol1, fade1 = audio_paths[1]
        audio_fade_out = max(fade0, fade1, 0.8)
        fade_start = max(0.0, total_duration - audio_fade_out)
        ffmpeg_cmd.extend(["-i", p0, "-stream_loop", "-1", "-i", p1])
        filter_complex = (
            f"[1:a]volume={vol0:.3f},apad=whole_dur={total_duration:.2f}[a0];"
            f"[2:a]volume={vol1:.3f}[a1];"
            f"[a0][a1]amix=inputs=2:duration=first:dropout_transition=2,"
            f"volume=2.0,afade=t=out:st={fade_start:.2f}:d={audio_fade_out:.2f}[aout]"
        )
        ffmpeg_cmd.extend(
            [
                "-filter_complex",
                filter_complex,
                "-map",
                "0:v",
                "-map",
                "[aout]",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
            ]
        )
    elif len(audio_paths) == 1:
        p0, vol0, audio_fade_out = audio_paths[0]
        fade_start = max(0.0, total_duration - audio_fade_out)
        ffmpeg_cmd.extend(["-i", p0])
        ffmpeg_cmd.extend(
            [
                "-af",
                f"volume={vol0:.3f},apad=whole_dur={total_duration:.2f},afade=t=out:st={fade_start:.2f}:d={audio_fade_out:.2f}",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
            ]
        )
    else:
        ffmpeg_cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
            ]
        )

    ffmpeg_cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-maxrate",
            "2500k",
            "-bufsize",
            "5000k",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-t",
            f"{total_duration:.2f}",
            output_mp4_path,
        ]
    )

    proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    assert proc.stdin is not None
    for f_idx in range(total_frames):
        t = f_idx / float(fps)
        active_s_idx = None
        s_start, s_end = 0.0, total_duration
        for idx, (st, en) in enumerate(scene_windows):
            if st <= t < en:
                active_s_idx = idx
                s_start, s_end = st, en
                break

        if active_s_idx is not None and active_s_idx in steady_scene_cache:
            rel_t = t - s_start
            if rel_t < 0.30:
                p = max(0.0, min(1.0, rel_t / 0.30))
                eased = 1.0 - (1.0 - p) ** 3
                frame_rgb = Image.blend(bg_canvas, steady_scene_cache[active_s_idx], eased)
            else:
                frame_rgb = steady_scene_cache[active_s_idx].copy()
            if show_desk_progress and (s_end - s_start) > 10.0:
                prog = max(0.0, min(1.0, rel_t / (s_end - s_start)))
                draw_scene_progress_bar(frame_rgb, W, prog)
            proc.stdin.write(frame_rgb.tobytes())
        else:
            frame_rgb = render_composite_frame_at_time(
                t, fg_elements, bg_canvas, W, H, scene_windows=scene_windows, show_desk_progress=show_desk_progress
            )
            proc.stdin.write(frame_rgb.tobytes())

    proc.stdin.close()
    stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    ret = proc.wait()

    for a_path, _, _ in audio_paths:
        if a_path and os.path.exists(a_path):
            try:
                os.unlink(a_path)
            except OSError:
                pass

    if ret != 0:
        raise RuntimeError(f"FFmpeg exited with code {ret}: {stderr_out[-600:]}")

    file_size = os.path.getsize(output_mp4_path)
    elapsed = round(time.time() - t0, 2)
    return {
        "width": W,
        "height": H,
        "frame_rate": fps,
        "duration": total_duration,
        "file_size": file_size,
        "render_time_seconds": elapsed,
    }


def _find_chromium_binary() -> Optional[str]:
    """Locate headless Chromium or Chrome binary across Cloud Run (Debian) and macOS dev."""
    import shutil

    candidates = [
        os.environ.get("CHROMIUM_BIN", ""),
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
        shutil.which("google-chrome") or "",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def render_html_to_png(
    payload: Dict[str, Any],
    output_png_path: str,
) -> Dict[str, Any]:
    """
    Render an HTML/CSS payload (drop-in replacement for HTMLCSSToImg / PDFMunk) into a PNG image.
    Supports fields:
      - `html_content` or `html`
      - `css_content` or `css` (optional)
      - `width` or `viewport_width` (default 1080)
      - `height` or `viewport_height` (default 1920)
    """
    t0 = time.time()
    html_str = str(payload.get("html_content") or payload.get("html") or "").strip()
    css_str = str(payload.get("css_content") or payload.get("css") or "").strip()
    if not html_str:
        raise ValueError("Missing 'html_content' or 'html' in request payload")

    W = int(payload.get("width") or payload.get("viewport_width") or 1080)
    H = int(payload.get("height") or payload.get("viewport_height") or 1920)
    scale = float(payload.get("device_scale_factor") or 1.0)

    # Inject optional css_content and ensure exact viewport sizing
    extra_style = f"<style>html,body{{margin:0;padding:0;}}{css_str}</style>"
    if "</head>" in html_str:
        full_html = html_str.replace("</head>", f"{extra_style}</head>", 1)
    elif "<html" in html_str.lower():
        full_html = f"{extra_style}{html_str}"
    else:
        full_html = (
            f"<!DOCTYPE html><html><head><meta charset='UTF-8'>"
            f"<meta name='viewport' content='width={W},height={H}'>"
            f"{extra_style}</head><body>{html_str}</body></html>"
        )

    os.makedirs(os.path.dirname(os.path.abspath(output_png_path)), exist_ok=True)
    tmp_html = tempfile.NamedTemporaryFile(delete=False, suffix=".html", mode="w", encoding="utf-8")
    tmp_html.write(full_html)
    tmp_html.close()

    try:
        chrome_bin = _find_chromium_binary()
        if not chrome_bin:
            raise RuntimeError("No Chromium/Chrome binary found for HTML-to-PNG rendering")

        cmd = [
            chrome_bin,
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-software-rasterizer",
            "--hide-scrollbars",
            f"--force-device-scale-factor={scale}",
            f"--window-size={W},{H}",
            f"--screenshot={output_png_path}",
            f"file://{tmp_html.name}",
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
        if res.returncode != 0 or not os.path.exists(output_png_path):
            stderr_msg = res.stderr.decode("utf-8", errors="ignore")[-500:]
            raise RuntimeError(f"Chromium screenshot failed (code {res.returncode}): {stderr_msg}")

        # Verify dimensions and normalize PNG
        with Image.open(output_png_path) as im:
            target_w = int(round(W * scale))
            target_h = int(round(H * scale))
            if im.size != (target_w, target_h):
                im_cropped = im.crop((0, 0, min(im.width, target_w), min(im.height, target_h)))
                if im_cropped.size != (target_w, target_h):
                    im_cropped = im_cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)
                im_cropped.save(output_png_path, format="PNG")
    finally:
        if os.path.exists(tmp_html.name):
            try:
                os.unlink(tmp_html.name)
            except OSError:
                pass

    file_size = os.path.getsize(output_png_path)
    elapsed = round(time.time() - t0, 2)
    return {
        "width": W,
        "height": H,
        "file_size": file_size,
        "render_time_seconds": elapsed,
    }


_KEEPS_BGM_CACHE_PATH = "/tmp/keeps_bg_light_commercial.mp3"


def _ensure_keeps_light_commercial_bgm() -> str:
    """Synthesize and cache the airy Apple/Fintech marimba & warm Rhodes commercial bed."""
    if os.path.exists(_KEEPS_BGM_CACHE_PATH) and os.path.getsize(_KEEPS_BGM_CACHE_PATH) > 10000:
        return _KEEPS_BGM_CACHE_PATH

    import struct
    import wave

    sr = 44100
    duration = 45.0
    n_samples = int(sr * duration)
    bpm = 108.0
    beat_sec = 60.0 / bpm
    bar_sec = beat_sec * 4.0

    chords = [
        [261.63, 329.63, 392.00, 493.88],  # Cmaj7
        [220.00, 261.63, 329.63, 392.00],  # Am7
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        [196.00, 246.94, 293.66, 392.00],  # G6
    ]
    pluck_pattern = [0, 2, 1, 3, 2, 3, 1, 2]

    tmp_wav = tempfile.NamedTemporaryFile(delete=False, suffix=".wav").name
    try:
        with wave.open(tmp_wav, "w") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            frames = bytearray()
            for i in range(n_samples):
                t = i / sr
                bar_idx = int(t / bar_sec) % len(chords)
                chord = chords[bar_idx]
                bar_t = t % bar_sec

                pad_env = min(1.0, bar_t / 0.18) * math.exp(-bar_t * 0.45)
                pad_l = 0.0
                pad_r = 0.0
                for idx, freq in enumerate(chord):
                    s = math.sin(2.0 * math.pi * freq * t) + 0.15 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
                    pan = 0.35 + 0.3 * (idx / 3.0)
                    pad_l += s * (1.0 - pan)
                    pad_r += s * pan
                pad_l *= pad_env * 0.14
                pad_r *= pad_env * 0.14

                eighth_sec = beat_sec / 2.0
                step_idx = int(t / eighth_sec) % len(pluck_pattern)
                step_t = t % eighth_sec
                note_freq = chord[pluck_pattern[step_idx]] * 2.0
                pluck_env = math.exp(-step_t * 14.0) * min(1.0, step_t / 0.006)
                pluck_sig = (
                    math.sin(2.0 * math.pi * note_freq * t)
                    + 0.25 * math.sin(2.0 * math.pi * note_freq * 2.0 * t) * math.exp(-step_t * 28.0)
                ) * pluck_env * 0.16

                half_t = t % (beat_sec * 2.0)
                bass_freq = chord[0] * 0.5
                bass_env = math.exp(-half_t * 2.8) * min(1.0, half_t / 0.015)
                bass_sig = math.sin(2.0 * math.pi * bass_freq * t) * bass_env * 0.22

                l_val = max(-0.95, min(0.95, pad_l + pluck_sig * 0.9 + bass_sig))
                r_val = max(-0.95, min(0.95, pad_r + pluck_sig * 1.1 + bass_sig))
                frames.extend(struct.pack("<hh", int(l_val * 32767), int(r_val * 32767)))
            wf.writeframes(frames)

        subprocess.run(
            ["ffmpeg", "-y", "-i", tmp_wav, "-c:a", "libmp3lame", "-b:a", "192k", _KEEPS_BGM_CACHE_PATH],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    finally:
        if os.path.exists(tmp_wav):
            try:
                os.unlink(tmp_wav)
            except OSError:
                pass
    return _KEEPS_BGM_CACHE_PATH


def _render_chrome_card_png(html_body: str, output_png: str, transparent: bool = False) -> None:
    """Render an HTML5/CSS3 1080x1920 commercial card or transparent RGBA overlay via Chromium."""
    chrome_bin = _find_chromium_binary()
    if not chrome_bin:
        raise RuntimeError("Chromium binary not found for commercial card rendering")

    bg_css = "background: transparent;" if transparent else "background: #0B051D;"
    full_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800;900&display=swap');
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: 1080px;
  height: 1920px;
  {bg_css}
  font-family: -apple-system, BlinkMacSystemFont, 'Plus Jakarta Sans', 'Inter', 'DejaVu Sans', sans-serif;
  overflow: hidden;
  -webkit-font-smoothing: antialiased;
}}
</style>
</head>
<body>
{html_body}
</body>
</html>"""
    tmp_html = tempfile.NamedTemporaryFile(delete=False, suffix=".html", mode="w", encoding="utf-8")
    tmp_html.write(full_html)
    tmp_html.close()
    try:
        cmd = [
            chrome_bin,
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-software-rasterizer",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--window-size=1080,1920",
        ]
        if transparent:
            cmd.append("--default-background-color=00000000")
        cmd.extend([f"--screenshot={output_png}", f"file://{tmp_html.name}"])
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    finally:
        if os.path.exists(tmp_html.name):
            try:
                os.unlink(tmp_html.name)
            except OSError:
                pass


def _render_keeps_commercial_to_mp4(payload: Dict[str, Any], output_mp4_path: str) -> Dict[str, Any]:
    """
    Render a 6-scene Keeps Commercial Reel (1080x1920, 30fps):
      - Scenes 1 & 2: Live vertical shopper/receipt video clips with floating iOS RGBA overlays
      - Scenes 3–6: Chromium-rendered commercial cards (including populated iPhone 16 Pro Keeps dashboard
        and step-by-step Google Play & Apple App Store search guide)
      - Audio: Broadcast +12 dB vocal presence boost + sidechain-ducked light marimba/Rhodes commercial bed
    """
    import base64

    t0 = time.time()
    W, H, fps = 1080, 1920, 30

    icon_path = os.path.join(os.path.dirname(__file__), "keeps_icon.png")
    if os.path.exists(icon_path):
        with open(icon_path, "rb") as f:
            app_icon_b64 = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
    else:
        app_icon_b64 = ""

    r4356_path = os.path.join(os.path.dirname(__file__), "costco_refund_4356.jpg")
    r1634_path = os.path.join(os.path.dirname(__file__), "costco_refund_1634.jpg")
    r4356_b64 = ""
    r1634_b64 = ""
    if os.path.exists(r4356_path):
        with open(r4356_path, "rb") as f:
            r4356_b64 = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")
    if os.path.exists(r1634_path):
        with open(r1634_path, "rb") as f:
            r1634_b64 = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")

    cs = payload.get("caseStudy") or {}
    store_name = str(cs.get("store") or "BEST BUY").strip()
    item_name = str(cs.get("item") or "Sony WH-1000XM5 Headphones").strip()
    paid_price = str(cs.get("paidPrice") or "$349.99").strip()
    new_price = str(cs.get("newPrice") or "$279.99").strip()
    refund_amount = str(cs.get("refundAmount") or "$70.00").strip()
    return_days = str(cs.get("returnDays") or "15 Days").strip()
    warranty_period = str(cs.get("warrantyPeriod") or "1 Year").strip()
    alert_headline = str(cs.get("alertHeadline") or f"12 Days Left to Claim at {store_name.title()}").strip()

    style_key = str(payload.get("styleKey") or "").strip().upper()
    use_real_costco_receipts = bool(
        r4356_b64
        and r1634_b64
        and (
            payload.get("useRealCostcoReceipts")
            or style_key == "COSTCO_REAL_REFUND_STORY"
            or "COSTCO" in store_name.upper()
        )
    )

    raw_durs = payload.get("videoDurations") or [6.0, 6.0, 6.0, 6.5, 6.0, 6.5]
    seg_durations = [max(4.0, float(d)) for d in raw_durs[:6]]
    while len(seg_durations) < 6:
        seg_durations.append(6.0)
    total_dur = float(payload.get("totalAudioDuration") or sum(seg_durations))

    pexels_1_url = str(
        payload.get("pexels_1_url")
        or "https://videos.pexels.com/video-files/9474093/9474093-hd_720_1280_24fps.mp4"
    )
    pexels_2_url = str(
        payload.get("pexels_2_url")
        or "https://videos.pexels.com/video-files/7308301/7308301-hd_720_1280_24fps.mp4"
    )
    audio_url = str(payload.get("audio_url") or "")

    if use_real_costco_receipts:
        scene1_overlay_html = f"""
<div style="width:1080px;height:1920px;position:relative;background:radial-gradient(circle at 50% 35%, #1E293B 0%, #0F172A 55%, #070B14 100%);display:flex;flex-direction:column;align-items:center;padding-top:96px;">
  <div style="width:940px;background:rgba(255,255,255,0.97);border-radius:34px;padding:24px 32px;box-shadow:0 24px 60px rgba(0,0,0,0.55);display:flex;align-items:center;gap:24px;border:2px solid #10B981;">
    <img src="{app_icon_b64}" style="width:92px;height:92px;border-radius:22px;box-shadow:0 8px 20px rgba(110,98,245,0.4);" />
    <div style="flex:1;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
        <span style="font-size:21px;font-weight:800;color:#4F46E5;letter-spacing:0.5px;">📧 KEEPS EMAIL &amp; PUSH ALERT • COSTCO</span>
        <span style="background:#DCFCE7;color:#059669;font-size:21px;font-weight:900;padding:6px 16px;border-radius:20px;">+$55+ REFUND</span>
      </div>
      <div style="font-size:27px;font-weight:900;color:#0F172A;line-height:1.18;">Costco dropped prices on your scanned receipt!</div>
      <div style="font-size:21px;font-weight:600;color:#475569;margin-top:4px;">Walked into Costco counter &amp; got $43.56 + $16.34 back on Visa.</div>
    </div>
  </div>
  <div style="margin-top:32px;text-align:center;padding:0 50px;">
    <div style="display:inline-flex;align-items:center;gap:12px;background:rgba(16,185,129,0.22);border:2px solid #10B981;border-radius:40px;padding:8px 26px;margin-bottom:16px;">
      <span style="font-size:23px;font-weight:800;color:#6EE7B7;letter-spacing:1.2px;">🧾 REAL COSTCO REFUND PROOF • RECEIPT #1</span>
    </div>
    <h1 style="font-size:62px;font-weight:900;color:#FFFFFF;line-height:1.08;text-shadow:0 10px 30px rgba(0,0,0,0.85);">
      I Walked Into Costco &amp; Got <span style="color:#34D399;">$55+ Back</span> With Keeps!
    </h1>
  </div>
  <div style="margin-top:32px;width:940px;height:960px;background:rgba(15,23,42,0.92);border:3px solid #10B981;border-radius:40px;padding:24px;box-shadow:0 30px 80px rgba(0,0,0,0.7), 0 0 50px rgba(16,185,129,0.22);display:flex;gap:26px;align-items:stretch;">
    <div style="width:490px;height:100%;border-radius:28px;overflow:hidden;position:relative;border:2px solid rgba(255,255,255,0.22);background:#000;">
      <img src="{r4356_b64}" style="width:100%;height:100%;object-fit:cover;object-position:center 48%;" />
      <div style="position:absolute;top:18px;left:18px;background:rgba(16,185,129,0.95);color:#022C22;font-size:20px;font-weight:900;padding:8px 18px;border-radius:16px;box-shadow:0 8px 20px rgba(0,0,0,0.45);">
        ✓ ACTUAL COSTCO SLIP #1
      </div>
    </div>
    <div style="flex:1;display:flex;flex-direction:column;justify-content:space-between;padding:12px 6px;">
      <div>
        <div style="background:rgba(16,185,129,0.18);border:1.5px solid #10B981;color:#6EE7B7;font-size:20px;font-weight:800;padding:8px 18px;border-radius:14px;display:inline-block;margin-bottom:18px;">
          11/10/2026 • VISA *3998
        </div>
        <div style="font-size:32px;font-weight:900;color:#FFFFFF;line-height:1.15;">Costco Price Drop Refund #1</div>
        <div style="font-size:22px;font-weight:600;color:#94A3B8;margin-top:8px;">Keeps emailed me when my Costco items went on sale.</div>
      </div>
      <div style="background:rgba(6,78,59,0.65);border:2px solid #10B981;border-radius:28px;padding:24px 22px;text-align:center;">
        <div style="font-size:20px;font-weight:800;color:#A7F3D0;letter-spacing:1px;">APPROVED - REFUND</div>
        <div style="font-size:68px;font-weight:900;color:#34D399;line-height:1.05;margin-top:6px;">+$43.56</div>
        <div style="font-size:20px;font-weight:700;color:#ECFDF5;margin-top:6px;">Instant Visa Credit</div>
      </div>
      <div style="background:rgba(255,255,255,0.06);border:1.5px solid rgba(255,255,255,0.15);border-radius:24px;padding:20px;">
        <div style="font-size:20px;font-weight:800;color:#38BDF8;margin-bottom:6px;">➕ PLUS 2ND ALERT NEXT DAY</div>
        <div style="font-size:24px;font-weight:800;color:#FFFFFF;">Slip #2: +$16.34 Refund</div>
        <div style="font-size:21px;font-weight:700;color:#34D399;margin-top:6px;">Total: $55+ ($59.90 w/ tax)</div>
      </div>
    </div>
  </div>
</div>"""

        scene2_overlay_html = f"""
<div style="width:1080px;height:1920px;position:relative;background:radial-gradient(circle at 50% 35%, #26174A 0%, #110B29 55%, #070510 100%);display:flex;flex-direction:column;align-items:center;padding-top:100px;">
  <div style="display:inline-flex;align-items:center;gap:12px;background:rgba(124,92,255,0.34);border:2px solid #A78BFA;border-radius:40px;padding:10px 30px;margin-bottom:18px;">
    <span style="font-size:24px;font-weight:800;color:#E9D5FF;letter-spacing:1.2px;">🧾 REAL COSTCO REFUND PROOF • RECEIPT #2</span>
  </div>
  <h1 style="font-size:62px;font-weight:900;color:#FFFFFF;line-height:1.08;text-align:center;padding:0 50px;text-shadow:0 10px 30px rgba(0,0,0,0.85);">
    Keeps Sent a 2nd Alert.<br/><span style="color:#34D399;">Another $16.34 Back!</span>
  </h1>
  <div style="margin-top:34px;width:940px;height:980px;background:rgba(19,14,49,0.94);border:3px solid #A78BFA;border-radius:40px;padding:24px;box-shadow:0 30px 80px rgba(0,0,0,0.7), 0 0 50px rgba(167,139,250,0.25);display:flex;gap:26px;align-items:stretch;">
    <div style="width:490px;height:100%;border-radius:28px;overflow:hidden;position:relative;border:2px solid rgba(255,255,255,0.22);background:#000;">
      <img src="{r1634_b64}" style="width:100%;height:100%;object-fit:cover;object-position:center 42%;" />
      <div style="position:absolute;top:18px;left:18px;background:rgba(16,185,129,0.95);color:#022C22;font-size:20px;font-weight:900;padding:8px 18px;border-radius:16px;box-shadow:0 8px 20px rgba(0,0,0,0.45);">
        ✓ ACTUAL COSTCO SLIP #2
      </div>
    </div>
    <div style="flex:1;display:flex;flex-direction:column;justify-content:space-between;padding:12px 6px;">
      <div>
        <div style="background:rgba(167,139,250,0.20);border:1.5px solid #A78BFA;color:#DDD6FE;font-size:20px;font-weight:800;padding:8px 18px;border-radius:14px;display:inline-block;margin-bottom:18px;">
          11/11/2026 • VISA *3998
        </div>
        <div style="font-size:32px;font-weight:900;color:#FFFFFF;line-height:1.15;">Costco Price Drop Refund #2</div>
        <div style="font-size:22px;font-weight:600;color:#CBD5E1;margin-top:8px;">No returning items — Costco refunded the difference on the spot!</div>
      </div>
      <div style="background:rgba(6,78,59,0.65);border:2px solid #10B981;border-radius:28px;padding:24px 22px;text-align:center;">
        <div style="font-size:20px;font-weight:800;color:#A7F3D0;letter-spacing:1px;">APPROVED - REFUND</div>
        <div style="font-size:68px;font-weight:900;color:#34D399;line-height:1.05;margin-top:6px;">+$16.34</div>
        <div style="font-size:20px;font-weight:700;color:#ECFDF5;margin-top:6px;">Instant Visa Credit</div>
      </div>
      <div style="background:linear-gradient(135deg, rgba(16,185,129,0.28) 0%, rgba(5,150,105,0.28) 100%);border:2px solid #34D399;border-radius:24px;padding:20px;text-align:center;">
        <div style="font-size:19px;font-weight:800;color:#A7F3D0;">2-DAY COSTCO REFUND TOTAL</div>
        <div style="font-size:44px;font-weight:900;color:#FFFFFF;margin-top:4px;">$55+ REFUNDED</div>
        <div style="font-size:19px;font-weight:700;color:#6EE7B7;margin-top:2px;">($43.56 + $16.34 = $59.90)</div>
      </div>
    </div>
  </div>
  <div style="margin-top:28px;width:940px;background:rgba(255,255,255,0.08);border:1.5px solid rgba(255,255,255,0.18);border-radius:28px;padding:20px 30px;display:flex;justify-content:space-between;align-items:center;">
    <span style="font-size:24px;font-weight:800;color:#FFFFFF;">⚡ 1-Tap Receipt Scan</span>
    <span style="font-size:24px;font-weight:800;color:#34D399;">📧 Email + Push Alerts</span>
    <span style="font-size:24px;font-weight:800;color:#38BDF8;">💳 $55+ Visa Refund</span>
  </div>
</div>"""

        scene3_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 42%, #2E1760 0%, #160A36 52%, #0B051D 100%);display:flex;flex-direction:column;align-items:center;padding-top:110px;position:relative;">
  <div style="position:relative;z-index:2;background:rgba(16,185,129,0.18);border:2px solid #10B981;border-radius:50px;padding:12px 36px;margin-bottom:20px;">
    <span style="font-size:25px;font-weight:800;color:#6EE7B7;letter-spacing:1.5px;">💡 MY REAL COSTCO REFUND STORY</span>
  </div>
  <h1 style="position:relative;z-index:2;font-size:66px;font-weight:900;color:#FFFFFF;text-align:center;line-height:1.10;padding:0 60px;">
    2 Real Costco Slips.<br/><span style="color:#2DD4BF;">$55+ Back in Minutes!</span>
  </h1>
  <div style="position:relative;z-index:2;margin-top:28px;width:920px;display:flex;gap:24px;">
    <div style="flex:1;background:rgba(15,23,42,0.9);border:2.5px solid #10B981;border-radius:30px;padding:16px;box-shadow:0 20px 50px rgba(0,0,0,0.5);">
      <div style="height:560px;border-radius:20px;overflow:hidden;margin-bottom:14px;">
        <img src="{r4356_b64}" style="width:100%;height:100%;object-fit:cover;object-position:center 48%;" />
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;">
        <div>
          <div style="font-size:19px;font-weight:800;color:#94A3B8;">COSTCO SLIP #1 (11/10)</div>
          <div style="font-size:21px;font-weight:900;color:#FFFFFF;white-space:nowrap;">APPROVED - Refund</div>
        </div>
        <span style="background:#10B981;color:#022C22;font-size:26px;font-weight:900;padding:8px 16px;border-radius:16px;">+$43.56</span>
      </div>
    </div>
    <div style="flex:1;background:rgba(15,23,42,0.9);border:2.5px solid #10B981;border-radius:30px;padding:16px;box-shadow:0 20px 50px rgba(0,0,0,0.5);">
      <div style="height:560px;border-radius:20px;overflow:hidden;margin-bottom:14px;">
        <img src="{r1634_b64}" style="width:100%;height:100%;object-fit:cover;object-position:center 42%;" />
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;">
        <div>
          <div style="font-size:19px;font-weight:800;color:#94A3B8;">COSTCO SLIP #2 (11/11)</div>
          <div style="font-size:21px;font-weight:900;color:#FFFFFF;white-space:nowrap;">APPROVED - Refund</div>
        </div>
        <span style="background:#10B981;color:#022C22;font-size:26px;font-weight:900;padding:8px 16px;border-radius:16px;">+$16.34</span>
      </div>
    </div>
  </div>
  <div style="position:relative;z-index:2;margin-top:28px;width:920px;background:rgba(255,255,255,0.07);border:1.5px solid rgba(255,255,255,0.18);border-radius:32px;padding:28px 36px;display:flex;flex-direction:column;gap:16px;">
    <div style="font-size:27px;font-weight:800;color:#FFFFFF;">1️⃣ Bought items at Costco &amp; scanned my receipt in Keeps</div>
    <div style="font-size:27px;font-weight:800;color:#34D399;">2️⃣ Keeps sent me an Email + Push Alert when prices dropped</div>
    <div style="font-size:27px;font-weight:800;color:#38BDF8;">3️⃣ Walked into Costco &amp; got $55+ refunded back to Visa!</div>
  </div>
</div>"""
    else:
        scene1_overlay_html = f"""
<div style="width:1080px;height:1920px;position:relative;background:linear-gradient(180deg, rgba(10,5,28,0.82) 0%, rgba(10,5,28,0.12) 42%, rgba(10,5,28,0.15) 68%, rgba(10,5,28,0.88) 100%);display:flex;flex-direction:column;align-items:center;padding-top:115px;">
  <div style="width:940px;background:rgba(255,255,255,0.96);border-radius:36px;padding:28px 34px;box-shadow:0 24px 60px rgba(0,0,0,0.50);display:flex;align-items:center;gap:26px;">
    <img src="{app_icon_b64}" style="width:96px;height:96px;border-radius:22px;box-shadow:0 8px 20px rgba(110,98,245,0.4);" />
    <div style="flex:1;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
        <span style="font-size:23px;font-weight:800;color:#4F46E5;letter-spacing:0.5px;">KEEPS PRICE WATCH • NOW</span>
        <span style="background:#DCFCE7;color:#059669;font-size:21px;font-weight:900;padding:6px 16px;border-radius:20px;">+{refund_amount} REFUND</span>
      </div>
      <div style="font-size:28px;font-weight:900;color:#0F172A;line-height:1.2;">{store_name.title()} dropped {item_name[:26]} to {new_price}!</div>
      <div style="font-size:22px;font-weight:600;color:#475569;margin-top:4px;">Tap to claim your {refund_amount} cash price-match refund now.</div>
    </div>
  </div>
  <div style="margin-top:54px;text-align:center;padding:0 55px;">
    <div style="display:inline-flex;align-items:center;gap:12px;background:rgba(16,185,129,0.28);border:2px solid #10B981;border-radius:40px;padding:10px 28px;margin-bottom:22px;">
      <span style="font-size:25px;font-weight:800;color:#6EE7B7;letter-spacing:1.2px;">💡 SMART SHOPPER SECRET</span>
    </div>
    <h1 style="font-size:68px;font-weight:900;color:#FFFFFF;line-height:1.10;text-shadow:0 10px 30px rgba(0,0,0,0.85);">
      Bought Something That Went <span style="color:#34D399;">On Sale</span> Days Later?
    </h1>
  </div>
</div>"""

        scene2_overlay_html = f"""
<div style="width:1080px;height:1920px;position:relative;background:linear-gradient(180deg, rgba(10,5,28,0.84) 0%, rgba(10,5,28,0.18) 38%, rgba(10,5,28,0.28) 65%, rgba(10,5,28,0.90) 100%);display:flex;flex-direction:column;align-items:center;padding-top:125px;">
  <div style="display:inline-flex;align-items:center;gap:12px;background:rgba(124,92,255,0.34);border:2px solid #A78BFA;border-radius:40px;padding:10px 30px;margin-bottom:20px;">
    <span style="font-size:25px;font-weight:800;color:#E9D5FF;letter-spacing:1.2px;">⚡ 1-TAP AI RECEIPT SCANNER</span>
  </div>
  <h1 style="font-size:66px;font-weight:900;color:#FFFFFF;line-height:1.10;text-align:center;padding:0 60px;text-shadow:0 10px 30px rgba(0,0,0,0.85);">
    Snap Any Receipt.<br/><span style="color:#34D399;">AI Tracks Every Drop.</span>
  </h1>
  <div style="margin-top:540px;width:920px;background:rgba(19,14,49,0.94);border:2px solid rgba(167,139,250,0.65);border-radius:36px;padding:32px 38px;box-shadow:0 28px 70px rgba(0,0,0,0.65);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:22px;">
      <div style="display:flex;align-items:center;gap:16px;">
        <img src="{app_icon_b64}" style="width:64px;height:64px;border-radius:16px;" />
        <div>
          <div style="font-size:28px;font-weight:800;color:#FFFFFF;">AI Receipt Extracted in 2.1s</div>
          <div style="font-size:22px;font-weight:600;color:#A78BFA;">{store_name} • {item_name[:26]} ({paid_price})</div>
        </div>
      </div>
      <span style="background:#10B981;color:#022C22;font-size:21px;font-weight:900;padding:10px 22px;border-radius:24px;">✓ TRACKING</span>
    </div>
    <div style="display:flex;gap:18px;">
      <div style="flex:1;background:rgba(255,255,255,0.08);border-radius:22px;padding:16px 18px;text-align:center;">
        <div style="font-size:19px;font-weight:700;color:#94A3B8;">RETURN WINDOW</div>
        <div style="font-size:30px;font-weight:900;color:#FBBF24;margin-top:6px;">⏰ {return_days}</div>
      </div>
      <div style="flex:1;background:rgba(255,255,255,0.08);border-radius:22px;padding:16px 18px;text-align:center;">
        <div style="font-size:19px;font-weight:700;color:#94A3B8;">WARRANTY VAULT</div>
        <div style="font-size:30px;font-weight:900;color:#38BDF8;margin-top:6px;">🛡️ {warranty_period}</div>
      </div>
      <div style="flex:1;background:rgba(16,185,129,0.20);border:1.5px solid #10B981;border-radius:22px;padding:16px 18px;text-align:center;">
        <div style="font-size:19px;font-weight:700;color:#A7F3D0;">PRICE WATCH</div>
        <div style="font-size:30px;font-weight:900;color:#34D399;margin-top:6px;">⚡ 24/7 ON</div>
      </div>
    </div>
  </div>
</div>"""

        scene3_html = """
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 42%, #2E1760 0%, #160A36 52%, #0B051D 100%);display:flex;flex-direction:column;align-items:center;padding-top:230px;position:relative;">
  <div style="position:absolute;top:400px;width:720px;height:720px;background:radial-gradient(circle, rgba(16,185,129,0.22) 0%, transparent 70%);z-index:0;"></div>
  <div style="position:relative;z-index:2;background:rgba(16,185,129,0.16);border:2px solid #10B981;border-radius:50px;padding:14px 38px;margin-bottom:34px;">
    <span style="font-size:27px;font-weight:800;color:#6EE7B7;letter-spacing:1.5px;">💡 SECRET SHOPPING HACK</span>
  </div>
  <h1 style="position:relative;z-index:2;font-size:78px;font-weight:900;color:#FFFFFF;text-align:center;line-height:1.12;padding:0 70px;">
    Stores Everywhere<br/>Owe You<br/><span style="color:#2DD4BF;">Price-Drop Refunds!</span>
  </h1>
  <p style="position:relative;z-index:2;font-size:34px;font-weight:500;color:#CBD5E1;text-align:center;line-height:1.42;padding:0 95px;margin-top:30px;">
    Did you know retailers will refund you the cash difference if an item goes on sale after you buy it?
  </p>
  <div style="position:relative;z-index:2;margin-top:48px;width:900px;background:rgba(255,255,255,0.06);border:1.5px solid rgba(255,255,255,0.16);border-radius:36px;padding:40px 42px;display:flex;flex-direction:column;align-items:center;">
    <div style="font-size:34px;font-weight:800;color:#FFFFFF;margin-bottom:28px;">🏢 Works For ANY Store You Shop At</div>
    <div style="display:flex;flex-wrap:wrap;justify-content:center;gap:18px;">
      <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.18);border-radius:40px;padding:16px 32px;font-size:28px;font-weight:700;color:#F8FAFC;">💻 Best Buy &amp; Tech</div>
      <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.18);border-radius:40px;padding:16px 32px;font-size:28px;font-weight:700;color:#F8FAFC;">🛒 Costco &amp; Target</div>
      <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.18);border-radius:40px;padding:16px 32px;font-size:28px;font-weight:700;color:#F8FAFC;">🛋️ Home Depot &amp; Lowe's</div>
      <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.18);border-radius:40px;padding:16px 32px;font-size:28px;font-weight:700;color:#F8FAFC;">🛍️ Amazon &amp; Walmart</div>
      <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.18);border-radius:40px;padding:16px 32px;font-size:28px;font-weight:700;color:#F8FAFC;">📦 Any Paper or Digital Receipt</div>
    </div>
    <div style="margin-top:32px;width:100%;background:rgba(244,63,94,0.18);border:1.5px solid rgba(244,63,94,0.45);border-radius:22px;padding:18px 28px;text-align:center;font-size:26px;font-weight:700;color:#FDA4AF;">
      ⚠️ The Catch: You must claim before your store return window closes!
    </div>
  </div>
</div>"""

    scene4_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 48%, #341B70 0%, #170B3B 55%, #0B051D 100%);display:flex;flex-direction:column;align-items:center;padding-top:95px;position:relative;">
  <div style="background:rgba(124,92,255,0.22);border:2px solid #8B5CF6;border-radius:50px;padding:12px 36px;margin-bottom:20px;">
    <span style="font-size:26px;font-weight:800;color:#DDD6FE;letter-spacing:1.4px;">⚡ AUTO PRICE WATCH &amp; ALERTS</span>
  </div>
  <h1 style="font-size:72px;font-weight:900;color:#FFFFFF;text-align:center;line-height:1.10;">
    Snap Any Receipt.<br/><span style="color:#A78BFA;">Keeps Does The Rest.</span>
  </h1>
  <div style="margin-top:30px;width:620px;height:1100px;background:#F8FAFC;border-radius:64px;border:14px solid #1E1B2E;box-shadow:0 35px 90px rgba(0,0,0,0.65), 0 0 0 3px rgba(167,139,250,0.35);overflow:hidden;display:flex;flex-direction:column;position:relative;">
    <div style="background:linear-gradient(135deg, #7C6FF9 0%, #6355E8 100%);padding:22px 28px 24px 28px;color:#FFFFFF;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <span style="font-size:22px;font-weight:700;">11:21</span>
        <div style="width:150px;height:36px;background:#09090B;border-radius:20px;"></div>
        <span style="font-size:20px;font-weight:700;">5G 100%</span>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div>
          <div style="font-size:36px;font-weight:900;letter-spacing:-0.5px;">☑️ Keeps</div>
          <div style="display:flex;align-items:center;gap:10px;margin-top:4px;">
            <span style="font-size:20px;opacity:0.9;">Dashboard</span>
            <span style="background:rgba(255,255,255,0.22);font-size:15px;font-weight:800;padding:4px 12px;border-radius:12px;">🟢 CLOUD SYNC ACTIVE</span>
          </div>
        </div>
        <div style="display:flex;gap:12px;">
          <div style="width:46px;height:46px;border-radius:23px;background:rgba(255,255,255,0.2);display:flex;align-items:center;justify-content:center;font-size:22px;">🔔</div>
          <div style="width:46px;height:46px;border-radius:23px;background:rgba(255,255,255,0.2);display:flex;align-items:center;justify-content:center;font-size:22px;">⚙️</div>
        </div>
      </div>
    </div>
    <div style="padding:18px 24px 0 24px;display:flex;flex-direction:column;gap:12px;">
      <div style="background:#FFFFFF;border-radius:22px;padding:15px 20px;box-shadow:0 8px 24px rgba(15,23,42,0.09);border:1.5px solid #D1FAE5;display:flex;justify-content:space-between;align-items:center;">
        <div style="display:flex;align-items:center;gap:14px;">
          <span style="font-size:30px;">💰</span>
          <div>
            <div style="font-size:20px;font-weight:800;color:#0F172A;">{store_name.title()} • {item_name[:26]}</div>
            <div style="font-size:16px;font-weight:600;color:#059669;">Price dropped {paid_price} → {new_price} (Claim Refund)</div>
          </div>
        </div>
        <span style="background:#10B981;color:#FFFFFF;font-size:17px;font-weight:800;padding:6px 14px;border-radius:12px;">+{refund_amount}</span>
      </div>
      <div style="background:#FFFFFF;border-radius:22px;padding:15px 20px;box-shadow:0 8px 24px rgba(15,23,42,0.09);border:1.5px solid #FEE2E2;display:flex;justify-content:space-between;align-items:center;">
        <div style="display:flex;align-items:center;gap:14px;">
          <span style="font-size:30px;">🔔</span>
          <div>
            <div style="font-size:20px;font-weight:800;color:#0F172A;">Target • Dyson V15 Vacuum</div>
            <div style="font-size:16px;font-weight:600;color:#EF4444;">Return window closing soon</div>
          </div>
        </div>
        <span style="background:#FEF2F2;color:#DC2626;font-size:16px;font-weight:800;padding:6px 12px;border-radius:12px;">3 DAYS LEFT</span>
      </div>
    </div>
    <div style="padding:18px 24px;display:grid;grid-template-columns:1fr 1fr;gap:16px;flex:1;">
      <div style="background:linear-gradient(135deg, #3B82F6 0%, #2563EB 100%);border-radius:28px;padding:22px;color:#FFFFFF;display:flex;flex-direction:column;justify-content:space-between;">
        <div style="width:46px;height:46px;border-radius:23px;background:rgba(255,255,255,0.22);display:flex;align-items:center;justify-content:center;font-size:24px;">🧾</div>
        <div>
          <div style="font-size:52px;font-weight:900;line-height:1;">47</div>
          <div style="font-size:20px;font-weight:600;opacity:0.92;margin-top:6px;">Total Receipts</div>
        </div>
      </div>
      <div style="background:linear-gradient(135deg, #10B981 0%, #059669 100%);border-radius:28px;padding:22px;color:#FFFFFF;display:flex;flex-direction:column;justify-content:space-between;">
        <div style="width:46px;height:46px;border-radius:23px;background:rgba(255,255,255,0.22);display:flex;align-items:center;justify-content:center;font-size:24px;">💵</div>
        <div>
          <div style="font-size:50px;font-weight:900;line-height:1;">$412</div>
          <div style="font-size:20px;font-weight:600;opacity:0.92;margin-top:6px;">Returnable Value</div>
        </div>
      </div>
      <div style="background:linear-gradient(135deg, #F59E0B 0%, #D97706 100%);border-radius:28px;padding:22px;color:#FFFFFF;display:flex;flex-direction:column;justify-content:space-between;">
        <div style="width:46px;height:46px;border-radius:23px;background:rgba(255,255,255,0.22);display:flex;align-items:center;justify-content:center;font-size:24px;">⏰</div>
        <div>
          <div style="font-size:52px;font-weight:900;line-height:1;">3</div>
          <div style="font-size:20px;font-weight:600;opacity:0.92;margin-top:6px;">Expiring Soon</div>
        </div>
      </div>
      <div style="background:linear-gradient(135deg, #8B5CF6 0%, #6D28D9 100%);border-radius:28px;padding:22px;color:#FFFFFF;display:flex;flex-direction:column;justify-content:space-between;">
        <div style="display:flex;align-items:center;gap:10px;">
          <span style="font-size:22px;">📊</span>
          <span style="font-size:21px;font-weight:800;">Top Stores</span>
        </div>
        <div style="font-size:18px;font-weight:700;line-height:1.45;">
          • Best Buy ($349)<br/>
          • Costco ($284)<br/>
          • Target ($165)
        </div>
      </div>
    </div>
    <div style="margin:0 24px 18px 24px;background:linear-gradient(90deg, #10B981 0%, #059669 100%);border-radius:24px;padding:16px 22px;color:#FFFFFF;display:flex;align-items:center;gap:16px;box-shadow:0 10px 25px rgba(16,185,129,0.35);">
      <span style="font-size:30px;">🔍</span>
      <div>
        <div style="font-size:21px;font-weight:900;">Active 24/7 Price Monitor</div>
        <div style="font-size:16px;font-weight:600;opacity:0.95;">Scans prices across retailers every 4 hours</div>
      </div>
    </div>
  </div>
  <div style="display:flex;gap:18px;margin-top:24px;">
    <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.2);border-radius:30px;padding:12px 26px;font-size:23px;font-weight:700;color:#FFFFFF;">🏢 Any Store Receipt</div>
    <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.2);border-radius:30px;padding:12px 26px;font-size:23px;font-weight:700;color:#FFFFFF;">⏰ Return Countdowns</div>
    <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.2);border-radius:30px;padding:12px 26px;font-size:23px;font-weight:700;color:#FFFFFF;">💵 Auto Refunds</div>
  </div>
</div>"""

    scene5_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 48%, #1E3A4C 0%, #190D3A 52%, #0B051D 100%);display:flex;flex-direction:column;align-items:center;padding-top:300px;position:relative;">
  <div style="position:absolute;top:520px;width:850px;height:600px;background:radial-gradient(circle, rgba(16,185,129,0.28) 0%, transparent 70%);z-index:0;"></div>
  <div style="position:relative;z-index:2;background:rgba(244,63,94,0.2);border:2px solid #F43F5E;border-radius:50px;padding:14px 38px;margin-bottom:32px;">
    <span style="font-size:28px;font-weight:800;color:#FDA4AF;letter-spacing:1.5px;">🚨 PRICE DROP DETECTED</span>
  </div>
  <h1 style="position:relative;z-index:2;font-size:84px;font-weight:900;color:#FFFFFF;text-align:center;line-height:1.10;margin-bottom:50px;">
    Claim Your <span style="color:#2DD4BF;">Cash<br/>Refund!</span>
  </h1>
  <div style="position:relative;z-index:2;width:920px;background:#FFFFFF;border-radius:42px;padding:48px 52px;box-shadow:0 30px 80px rgba(0,0,0,0.55), 0 0 80px rgba(16,185,129,0.25);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:26px;">
      <span style="font-size:28px;font-weight:800;color:#334155;">{store_name} • Price Match Alert</span>
      <span style="background:#DCFCE7;color:#059669;font-size:22px;font-weight:900;padding:10px 24px;border-radius:24px;letter-spacing:0.8px;">PRICE DROPPED</span>
    </div>
    <div style="font-size:42px;font-weight:900;color:#0F172A;margin-bottom:24px;">
      {item_name}
    </div>
    <div style="display:flex;align-items:baseline;gap:28px;margin-bottom:38px;">
      <span style="font-size:38px;font-weight:600;color:#94A3B8;text-decoration:line-through;">You Paid: {paid_price}</span>
      <span style="font-size:56px;font-weight:900;color:#059669;">Now: {new_price}</span>
    </div>
    <div style="width:100%;background:linear-gradient(90deg, #10B981 0%, #059669 100%);border-radius:28px;padding:28px;text-align:center;font-size:36px;font-weight:900;color:#FFFFFF;box-shadow:0 12px 30px rgba(16,185,129,0.35);">
      💰 You Can Claim a {refund_amount} Refund!
    </div>
  </div>
  <div style="position:relative;z-index:2;margin-top:40px;font-size:32px;font-weight:700;color:#F8FAFC;display:flex;align-items:center;gap:14px;">
    <span>⏰ {alert_headline}</span>
  </div>
</div>"""

    scene6_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 42%, #3B1F82 0%, #1C0D42 55%, #0D0622 100%);display:flex;flex-direction:column;align-items:center;padding-top:115px;position:relative;">
  <div style="position:absolute;top:300px;width:760px;height:760px;background:radial-gradient(circle, rgba(139,92,246,0.38) 0%, transparent 70%);z-index:0;"></div>
  <div style="position:relative;z-index:2;background:rgba(16,185,129,0.20);border:2px solid #10B981;border-radius:50px;padding:12px 38px;margin-bottom:22px;">
    <span style="font-size:26px;font-weight:800;color:#6EE7B7;letter-spacing:1.4px;">📲 HOW TO DOWNLOAD IN 5 SECONDS</span>
  </div>
  <h1 style="position:relative;z-index:2;font-size:68px;font-weight:900;color:#FFFFFF;text-align:center;line-height:1.10;margin-bottom:36px;">
    Search on <span style="color:#38BDF8;">Google Play</span><br/>or <span style="color:#A78BFA;">Apple App Store</span>
  </h1>
  <div style="position:relative;z-index:2;width:920px;background:rgba(255,255,255,0.08);border:2px solid rgba(167,139,250,0.45);border-radius:36px;padding:28px 36px;margin-bottom:28px;box-shadow:0 20px 50px rgba(0,0,0,0.35);">
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;">
      <span style="background:#7C6FF9;color:#FFFFFF;font-size:21px;font-weight:900;padding:7px 20px;border-radius:20px;letter-spacing:0.8px;">STEP 1 • TYPE IN SEARCH BAR</span>
      <span style="font-size:22px;font-weight:700;color:#CBD5E1;">iOS App Store &amp; Google Play</span>
    </div>
    <div style="width:100%;background:#FFFFFF;border-radius:26px;padding:20px 28px;display:flex;align-items:center;justify-content:space-between;box-shadow:0 12px 30px rgba(0,0,0,0.35);border:3px solid #38BDF8;">
      <div style="display:flex;align-items:center;gap:18px;">
        <span style="font-size:36px;">🔍</span>
        <span style="font-size:38px;font-weight:900;color:#0F172A;letter-spacing:-0.3px;">Keeps Receipt Scanner</span>
        <span style="display:inline-block;width:4px;height:42px;background:#2563EB;border-radius:2px;"></span>
      </div>
      <div style="background:#2563EB;color:#FFFFFF;font-size:24px;font-weight:800;padding:12px 28px;border-radius:18px;">Search</div>
    </div>
  </div>
  <div style="position:relative;z-index:2;width:920px;background:rgba(255,255,255,0.08);border:2px solid rgba(16,185,129,0.55);border-radius:36px;padding:28px 36px;margin-bottom:34px;box-shadow:0 24px 60px rgba(0,0,0,0.45);">
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;">
      <span style="background:#10B981;color:#022C22;font-size:21px;font-weight:900;padding:7px 20px;border-radius:20px;letter-spacing:0.8px;">STEP 2 • LOOK FOR THIS ICON &amp; TAP INSTALL</span>
      <span style="font-size:22px;font-weight:800;color:#6EE7B7;">✓ Official App</span>
    </div>
    <div style="width:100%;background:#FFFFFF;border-radius:28px;padding:26px 30px;display:flex;align-items:center;gap:26px;box-shadow:0 16px 40px rgba(0,0,0,0.35);">
      <img src="{app_icon_b64}" style="width:142px;height:142px;border-radius:32px;box-shadow:0 12px 28px rgba(124,111,249,0.45);flex-shrink:0;" />
      <div style="flex:1;">
        <div style="font-size:32px;font-weight:900;color:#0F172A;line-height:1.15;">Keeps: Receipt Scanner Tracker</div>
        <div style="font-size:22px;font-weight:700;color:#6366F1;margin-top:6px;">Auto Price Watch • Return &amp; Warranty Alerts</div>
        <div style="display:flex;align-items:center;gap:14px;margin-top:10px;">
          <span style="font-size:24px;color:#F59E0B;font-weight:900;">★★★★★ 4.9</span>
          <span style="font-size:20px;font-weight:700;color:#64748B;">• Free Download</span>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:12px;align-items:center;">
        <div style="background:#007AFF;color:#FFFFFF;font-size:26px;font-weight:900;padding:12px 34px;border-radius:26px;width:155px;text-align:center;box-shadow:0 6px 16px rgba(0,122,255,0.35);">GET</div>
        <div style="background:#059669;color:#FFFFFF;font-size:24px;font-weight:900;padding:12px 26px;border-radius:26px;width:155px;text-align:center;box-shadow:0 6px 16px rgba(5,150,105,0.35);">Install</div>
      </div>
    </div>
  </div>
  <div style="position:relative;z-index:2;display:flex;gap:26px;width:920px;margin-bottom:32px;">
    <div style="flex:1;background:#FFFFFF;border-radius:28px;padding:20px 28px;display:flex;align-items:center;gap:20px;box-shadow:0 16px 40px rgba(0,0,0,0.4);">
      <div style="width:60px;height:60px;border-radius:16px;background:linear-gradient(135deg,#38BDF8,#2563EB);display:flex;align-items:center;justify-content:center;flex-shrink:0;">
        <svg width="32" height="32" viewBox="0 0 24 24" fill="white"><path d="M5 3l14 9-14 9V3z"/></svg>
      </div>
      <div>
        <div style="font-size:17px;font-weight:800;color:#64748B;letter-spacing:1px;">GET IT ON</div>
        <div style="font-size:35px;font-weight:900;color:#0F172A;line-height:1.08;">Google Play</div>
      </div>
    </div>
    <div style="flex:1;background:#FFFFFF;border-radius:28px;padding:20px 28px;display:flex;align-items:center;gap:20px;box-shadow:0 16px 40px rgba(0,0,0,0.4);">
      <div style="width:60px;height:60px;border-radius:16px;background:#7C6FF9;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
        <svg width="34" height="34" viewBox="0 0 24 24" fill="white"><path d="M18.71 19.5c-.83 1.24-1.71 2.45-3.05 2.47-1.34.03-1.77-.79-3.29-.79-1.53 0-2 .77-3.27.82-1.31.05-2.3-1.32-3.14-2.53C4.25 17 2.94 12.45 4.7 9.39c.87-1.52 2.43-2.48 4.12-2.51 1.28-.02 2.5.87 3.29.87.78 0 2.26-1.07 3.81-.91.65.03 2.47.26 3.64 1.98-.09.06-2.17 1.28-2.15 3.81.03 3.02 2.65 4.03 2.68 4.04-.03.07-.42 1.44-1.38 2.83M15.97 6.33c.64-.78 1.08-1.86.96-2.94-.93.04-2.06.62-2.72 1.4-.58.68-1.1 1.79-.96 2.84 1.04.08 2.08-.52 2.72-1.3z"/></svg>
      </div>
      <div>
        <div style="font-size:17px;font-weight:800;color:#64748B;letter-spacing:1px;">DOWNLOAD ON THE</div>
        <div style="font-size:35px;font-weight:900;color:#0F172A;line-height:1.08;">App Store</div>
      </div>
    </div>
  </div>
  <div style="position:relative;z-index:2;background:rgba(16,185,129,0.24);border:2px solid #10B981;border-radius:40px;padding:18px 46px;font-size:26px;font-weight:800;color:#ECFDF5;">
    🔗 Or Tap the Direct Link in Bio / Description to Download!
  </div>
</div>"""

    work_dir = tempfile.mkdtemp(prefix="keeps_comm_")
    try:
        s1_ov = os.path.join(work_dir, "s1_ov.png")
        s2_ov = os.path.join(work_dir, "s2_ov.png")
        s3_png = os.path.join(work_dir, "s3.png")
        s4_png = os.path.join(work_dir, "s4.png")
        s5_png = os.path.join(work_dir, "s5.png")
        s6_png = os.path.join(work_dir, "s6.png")

        _render_chrome_card_png(scene1_overlay_html, s1_ov, transparent=not use_real_costco_receipts)
        _render_chrome_card_png(scene2_overlay_html, s2_ov, transparent=not use_real_costco_receipts)
        _render_chrome_card_png(scene3_html, s3_png, transparent=False)
        _render_chrome_card_png(scene4_html, s4_png, transparent=False)
        _render_chrome_card_png(scene5_html, s5_png, transparent=False)
        _render_chrome_card_png(scene6_html, s6_png, transparent=False)

        seg_files: List[str] = []
        for idx, (vid_url, ov_png, dur) in enumerate(
            [(pexels_1_url, s1_ov, seg_durations[0]), (pexels_2_url, s2_ov, seg_durations[1])],
            start=1,
        ):
            out_seg = os.path.join(work_dir, f"seg_{idx}.mp4")
            dl_vid = (
                None
                if use_real_costco_receipts
                else download_url_to_temp(vid_url, suffix=f"_p{idx}.mp4")
            )
            if dl_vid and os.path.exists(dl_vid):
                try:
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-y",
                            "-stream_loop",
                            "-1",
                            "-i",
                            dl_vid,
                            "-i",
                            ov_png,
                            "-t",
                            f"{dur:.2f}",
                            "-filter_complex",
                            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30[v0];"
                            "[v0][1:v]overlay=0:0:format=auto,format=yuv420p[vout]",
                            "-map",
                            "[vout]",
                            "-an",
                            "-c:v",
                            "libx264",
                            "-preset",
                            "veryfast",
                            "-crf",
                            "22",
                            out_seg,
                        ],
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                finally:
                    try:
                        os.unlink(dl_vid)
                    except OSError:
                        pass
            else:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-loop",
                        "1",
                        "-i",
                        ov_png,
                        "-t",
                        f"{dur:.2f}",
                        "-vf",
                        "fps=30,format=yuv420p",
                        "-an",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "22",
                        out_seg,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            seg_files.append(out_seg)

        for idx, (card_png, dur) in enumerate(
            [
                (s3_png, seg_durations[2]),
                (s4_png, seg_durations[3]),
                (s5_png, seg_durations[4]),
                (s6_png, seg_durations[5]),
            ],
            start=3,
        ):
            out_seg = os.path.join(work_dir, f"seg_{idx}.mp4")
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loop",
                    "1",
                    "-i",
                    card_png,
                    "-t",
                    f"{dur:.2f}",
                    "-vf",
                    "fps=30,fade=t=in:st=0:d=0.35,format=yuv420p",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "22",
                    out_seg,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            seg_files.append(out_seg)

        concat_txt = os.path.join(work_dir, "concat.txt")
        with open(concat_txt, "w") as f:
            for sf in seg_files:
                f.write(f"file '{sf}'\n")

        os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)
        bgm_path = _ensure_keeps_light_commercial_bgm()
        vo_path = download_url_to_temp(audio_url, suffix="_vo.mp3") if audio_url else None

        try:
            if vo_path and os.path.exists(vo_path):
                fade_start = max(0.0, total_dur - 1.5)
                cmd_final = [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    concat_txt,
                    "-i",
                    vo_path,
                    "-stream_loop",
                    "-1",
                    "-i",
                    bgm_path,
                    "-filter_complex",
                    f"[1:a]highpass=f=85,equalizer=f=2800:t=q:w=1.2:g=3.5,"
                    f"acompressor=threshold=-24dB:ratio=3.5:attack=4:release=60:makeup=7dB,"
                    f"volume=2.4,alimiter=limit=0.96,apad=whole_dur={total_dur:.2f},asplit=2[vo_main][vo_sc];"
                    f"[2:a]highpass=f=110,lowpass=f=2200,equalizer=f=1400:t=q:w=1.0:g=-8,"
                    f"volume=0.055,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_start:.2f}:d=1.50[bgm_pre];"
                    f"[bgm_pre][vo_sc]sidechaincompress=threshold=0.015:ratio=6:attack=10:release=250[bgm_ducked];"
                    f"[vo_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                    f"alimiter=limit=0.97[aout]",
                    "-map",
                    "0:v",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-t",
                    f"{total_dur:.2f}",
                    "-movflags",
                    "+faststart",
                    output_mp4_path,
                ]
            else:
                cmd_final = [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    concat_txt,
                    "-stream_loop",
                    "-1",
                    "-i",
                    bgm_path,
                    "-map",
                    "0:v",
                    "-map",
                    "1:a",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-t",
                    f"{total_dur:.2f}",
                    "-movflags",
                    "+faststart",
                    output_mp4_path,
                ]
            subprocess.run(cmd_final, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            if vo_path and os.path.exists(vo_path):
                try:
                    os.unlink(vo_path)
                except OSError:
                    pass
    finally:
        import shutil

        shutil.rmtree(work_dir, ignore_errors=True)

    return {
        "width": W,
        "height": H,
        "frame_rate": fps,
        "duration": total_dur,
        "file_size": os.path.getsize(output_mp4_path),
        "render_time_seconds": round(time.time() - t0, 2),
    }


def _render_daily_life_masterclass_to_mp4(payload: Dict[str, Any], output_mp4_path: str) -> Dict[str, Any]:
    """
    Render a 6-scene Daily Life Masterclass Reel/Short (1080x1920, 30fps):
      - Scenes 1–5: Full-bleed vertical Pexels footage with glassmorphic broadcast cards,
        step badges, actionable protocols, and synced human voiceover subtitles.
      - Scene 6: Save-worthy 3-Step Cheat Sheet card + 24-Hour Daily Challenge + Follow CTA.
      - Audio: Natural ElevenLabs human voiceover mixed over a sidechain-ducked ambient bed.
    """
    import html as html_lib

    t0 = time.time()
    W, H, fps = 1080, 1920, 30

    def esc(val: Any, fallback: str = "") -> str:
        s = str(val if val is not None else fallback).strip()
        return html_lib.escape(s or fallback)

    pillar_badge = esc(payload.get("pillarBadge"), "🧠 DAILY LIFE LAB")
    accent = str(payload.get("accentColor") or "#10B981").strip()
    title = esc(payload.get("title"), "3 Science-Backed Habits That Upgrade Your Day")
    hero_headline = esc(payload.get("heroHeadline"), "THE 90-MINUTE\nDOPAMINE RULE").replace("\n", "<br/>")
    hero_subhead = esc(
        payload.get("heroSubhead"),
        "Why the first 90 minutes of your morning control the next 14 hours of focus",
    )

    raw_lines = payload.get("sceneLines") or []
    scene_lines = [esc(x) for x in raw_lines[:6]]
    while len(scene_lines) < 6:
        scene_lines.append("Try this simple science-backed habit today and notice the difference.")

    raw_cards = payload.get("sceneCards") or []
    default_cards = [
        {"badge": "⚡ THE SURPRISING TRUTH", "heading": "Why Most People Get This Backwards", "takeaway": "Small timing shifts create 3x bigger results than willpower alone."},
        {"badge": "🔬 THE SCIENCE", "heading": "What Happens Inside Your Brain & Body", "takeaway": "Aligning with your biology removes afternoon crashes and mental friction."},
        {"badge": "✅ ACTION STEP #1", "heading": "Start With the 90-Minute Rule", "takeaway": "Let your natural cortisol peak clear adenosine before reaching for caffeine."},
        {"badge": "✅ ACTION STEP #2", "heading": "Use the 10-Minute Reset Protocol", "takeaway": "Step outside for natural optic flow to lower stress hormones in minutes."},
        {"badge": "✅ ACTION STEP #3", "heading": "Lock In the Evening Shutdown", "takeaway": "Write down tomorrow's top 3 priorities so your brain stops looping at night."},
        {"badge": "📌 SAVE THIS CHEAT SHEET", "heading": "Your 3-Step Daily Action Plan", "takeaway": "Try this for 24 hours and feel the difference."},
    ]
    scene_cards: List[Dict[str, str]] = []
    for i in range(6):
        rc = raw_cards[i] if i < len(raw_cards) and isinstance(raw_cards[i], dict) else {}
        dc = default_cards[i]
        scene_cards.append(
            {
                "badge": esc(rc.get("badge"), dc["badge"]),
                "heading": esc(rc.get("heading"), dc["heading"]),
                "takeaway": esc(rc.get("takeaway"), dc["takeaway"]),
            }
        )

    raw_steps = payload.get("cheatSheetSteps") or [
        scene_cards[2]["takeaway"],
        scene_cards[3]["takeaway"],
        scene_cards[4]["takeaway"],
    ]
    cheat_steps = [esc(s) for s in raw_steps[:3]]
    while len(cheat_steps) < 3:
        cheat_steps.append("Apply this habit for the next 24 hours.")

    daily_challenge = esc(
        payload.get("dailyChallenge"),
        "Pick Step #1 and test it once in the next 24 hours — bookmark this video to check back!",
    )

    raw_durs = payload.get("videoDurations") or [8.5, 8.5, 8.5, 8.5, 8.5, 8.5]
    seg_durations = [max(4.0, float(d)) for d in raw_durs[:6]]
    while len(seg_durations) < 6:
        seg_durations.append(8.5)
    total_dur = float(payload.get("totalAudioDuration") or sum(seg_durations))

    default_vids = [
        "https://videos.pexels.com/video-files/9474093/9474093-hd_720_1280_24fps.mp4",
        "https://videos.pexels.com/video-files/5632371/5632371-hd_720_1280_25fps.mp4",
        "https://videos.pexels.com/video-files/7679830/7679830-hd_720_1280_25fps.mp4",
        "https://videos.pexels.com/video-files/7308301/7308301-hd_720_1280_24fps.mp4",
        "https://videos.pexels.com/video-files/6115066/6115066-hd_720_1366_25fps.mp4",
        "https://videos.pexels.com/video-files/8060394/8060394-hd_720_1366_25fps.mp4",
    ]
    raw_vids = payload.get("video_urls") or []
    video_urls = [str(raw_vids[i] if i < len(raw_vids) and raw_vids[i] else default_vids[i]) for i in range(6)]
    audio_url = str(payload.get("audio_url") or "")

    def build_scene_overlay(idx: int) -> str:
        pct = int(round((idx / 6.0) * 100))
        card = scene_cards[idx - 1]
        sub_text = scene_lines[idx - 1]

        header_html = f"""
  <div style="width:940px;background:rgba(15,23,42,0.88);border:1.5px solid rgba(255,255,255,0.18);border-radius:26px;padding:18px 28px 14px 28px;box-shadow:0 16px 40px rgba(0,0,0,0.45);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
      <span style="font-size:22px;font-weight:800;color:{accent};letter-spacing:0.8px;">{pillar_badge}</span>
      <span style="background:rgba(255,255,255,0.10);color:#F8FAFC;font-size:20px;font-weight:800;padding:5px 16px;border-radius:16px;">PART {idx} / 6</span>
    </div>
    <div style="width:100%;height:8px;background:rgba(255,255,255,0.12);border-radius:4px;overflow:hidden;">
      <div style="width:{pct}%;height:100%;background:{accent};border-radius:4px;"></div>
    </div>
  </div>"""

        if idx == 1:
            return f"""
<div style="width:1080px;height:1920px;position:relative;background:linear-gradient(180deg, rgba(7,10,20,0.88) 0%, rgba(7,10,20,0.32) 42%, rgba(7,10,20,0.35) 60%, rgba(7,10,20,0.92) 100%);display:flex;flex-direction:column;align-items:center;padding-top:96px;justify-content:space-between;padding-bottom:250px;">
  <div style="display:flex;flex-direction:column;align-items:center;width:100%;">
    {header_html}
    <div style="margin-top:42px;text-align:center;padding:0 55px;">
      <div style="display:inline-flex;align-items:center;gap:10px;background:rgba(16,185,129,0.22);border:2px solid {accent};border-radius:40px;padding:10px 28px;margin-bottom:22px;">
        <span style="font-size:23px;font-weight:800;color:#FFFFFF;letter-spacing:1.2px;">{card["badge"]}</span>
      </div>
      <h1 style="font-size:68px;font-weight:900;color:#FFFFFF;line-height:1.08;text-shadow:0 12px 35px rgba(0,0,0,0.9);">
        {hero_headline}
      </h1>
      <p style="font-size:30px;font-weight:600;color:#E2E8F0;line-height:1.35;margin-top:20px;text-shadow:0 6px 20px rgba(0,0,0,0.85);">
        {hero_subhead}
      </p>
    </div>
  </div>
  <div style="width:940px;background:rgba(15,23,42,0.92);border:2px solid {accent};border-radius:34px;padding:30px 36px;box-shadow:0 28px 70px rgba(0,0,0,0.75);">
    <div style="font-size:22px;font-weight:800;color:{accent};letter-spacing:0.8px;margin-bottom:10px;">🎙️ {card["heading"].upper()}</div>
    <div style="font-size:29px;font-weight:700;color:#FFFFFF;line-height:1.36;">"{sub_text}"</div>
    <div style="margin-top:18px;padding-top:14px;border-top:1px solid rgba(255,255,255,0.14);display:flex;justify-content:space-between;align-items:center;">
      <span style="font-size:21px;font-weight:700;color:#94A3B8;">💡 {card["takeaway"]}</span>
      <span style="font-size:20px;font-weight:800;color:{accent};">WATCH TILL END →</span>
    </div>
  </div>
</div>"""

        if idx in (2, 3, 4, 5):
            step_num = f"0{idx - 2}" if idx >= 3 else "🔬"
            return f"""
<div style="width:1080px;height:1920px;position:relative;background:linear-gradient(180deg, rgba(7,10,20,0.82) 0%, rgba(7,10,20,0.10) 32%, rgba(7,10,20,0.22) 56%, rgba(7,10,20,0.94) 100%);display:flex;flex-direction:column;align-items:center;padding-top:96px;justify-content:space-between;padding-bottom:250px;">
  {header_html}
  <div style="width:940px;background:rgba(15,23,42,0.93);border:2.5px solid {accent};border-radius:38px;padding:34px 38px;box-shadow:0 30px 80px rgba(0,0,0,0.80);">
    <div style="display:flex;align-items:center;gap:22px;margin-bottom:20px;">
      <div style="width:76px;height:76px;border-radius:22px;background:{accent};color:#04130E;font-size:34px;font-weight:900;display:flex;align-items:center;justify-content:center;flex-shrink:0;box-shadow:0 10px 25px rgba(0,0,0,0.35);">
        {step_num}
      </div>
      <div>
        <div style="font-size:21px;font-weight:800;color:{accent};letter-spacing:1px;">{card["badge"]}</div>
        <div style="font-size:38px;font-weight:900;color:#FFFFFF;line-height:1.15;margin-top:4px;">{card["heading"]}</div>
      </div>
    </div>
    <div style="background:rgba(255,255,255,0.07);border-left:6px solid {accent};border-radius:18px;padding:18px 24px;margin-bottom:20px;">
      <div style="font-size:20px;font-weight:800;color:#94A3B8;letter-spacing:0.6px;margin-bottom:4px;">KEY TAKEAWAY TO REMEMBER</div>
      <div style="font-size:27px;font-weight:800;color:#F8FAFC;line-height:1.30;">{card["takeaway"]}</div>
    </div>
    <div style="font-size:26px;font-weight:600;color:#CBD5E1;line-height:1.38;">
      "{sub_text}"
    </div>
  </div>
</div>"""

        return f"""
<div style="width:1080px;height:1920px;position:relative;background:linear-gradient(180deg, rgba(7,10,20,0.92) 0%, rgba(15,23,42,0.88) 50%, rgba(7,10,20,0.96) 100%);display:flex;flex-direction:column;align-items:center;padding-top:96px;">
  {header_html}
  <div style="margin-top:28px;background:rgba(16,185,129,0.20);border:2px solid {accent};border-radius:40px;padding:10px 32px;">
    <span style="font-size:24px;font-weight:800;color:#FFFFFF;letter-spacing:1.2px;">📌 SAVE THIS 60-SECOND CHEAT SHEET</span>
  </div>
  <h1 style="margin-top:18px;font-size:52px;font-weight:900;color:#FFFFFF;text-align:center;line-height:1.12;padding:0 60px;">
    {title}
  </h1>
  <div style="margin-top:28px;width:940px;display:flex;flex-direction:column;gap:18px;">
    <div style="background:rgba(15,23,42,0.95);border:2px solid rgba(255,255,255,0.16);border-radius:28px;padding:24px 30px;display:flex;align-items:center;gap:24px;">
      <div style="width:64px;height:64px;border-radius:18px;background:{accent};color:#04130E;font-size:30px;font-weight:900;display:flex;align-items:center;justify-content:center;flex-shrink:0;">01</div>
      <div style="font-size:27px;font-weight:800;color:#FFFFFF;line-height:1.28;">{cheat_steps[0]}</div>
    </div>
    <div style="background:rgba(15,23,42,0.95);border:2px solid rgba(255,255,255,0.16);border-radius:28px;padding:24px 30px;display:flex;align-items:center;gap:24px;">
      <div style="width:64px;height:64px;border-radius:18px;background:{accent};color:#04130E;font-size:30px;font-weight:900;display:flex;align-items:center;justify-content:center;flex-shrink:0;">02</div>
      <div style="font-size:27px;font-weight:800;color:#FFFFFF;line-height:1.28;">{cheat_steps[1]}</div>
    </div>
    <div style="background:rgba(15,23,42,0.95);border:2px solid rgba(255,255,255,0.16);border-radius:28px;padding:24px 30px;display:flex;align-items:center;gap:24px;">
      <div style="width:64px;height:64px;border-radius:18px;background:{accent};color:#04130E;font-size:30px;font-weight:900;display:flex;align-items:center;justify-content:center;flex-shrink:0;">03</div>
      <div style="font-size:27px;font-weight:800;color:#FFFFFF;line-height:1.28;">{cheat_steps[2]}</div>
    </div>
  </div>
  <div style="margin-top:24px;width:940px;background:rgba(16,185,129,0.16);border:2px solid {accent};border-radius:28px;padding:24px 32px;text-align:center;">
    <div style="font-size:21px;font-weight:900;color:{accent};letter-spacing:1px;">🎯 24-HOUR MICRO-CHALLENGE</div>
    <div style="font-size:27px;font-weight:800;color:#FFFFFF;margin-top:8px;line-height:1.30;">{daily_challenge}</div>
  </div>
  <div style="margin-top:24px;background:#FFFFFF;color:#0F172A;border-radius:40px;padding:18px 44px;font-size:26px;font-weight:900;box-shadow:0 16px 40px rgba(0,0,0,0.5);">
    🔔 Follow @bytefyi for Tomorrow's Daily Life Upgrade!
  </div>
</div>"""

    work_dir = tempfile.mkdtemp(prefix="daily_life_")
    try:
        seg_files: List[str] = []
        for idx in range(1, 7):
            ov_png = os.path.join(work_dir, f"s{idx}_ov.png")
            _render_chrome_card_png(build_scene_overlay(idx), ov_png, transparent=True)
            vid_url = video_urls[idx - 1]
            dur = seg_durations[idx - 1]
            out_seg = os.path.join(work_dir, f"seg_{idx}.mp4")
            dl_vid = download_url_to_temp(vid_url, suffix=f"_dl_{idx}.mp4")
            if dl_vid and os.path.exists(dl_vid):
                try:
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-y",
                            "-stream_loop",
                            "-1",
                            "-i",
                            dl_vid,
                            "-i",
                            ov_png,
                            "-t",
                            f"{dur:.2f}",
                            "-filter_complex",
                            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30[v0];"
                            "[v0][1:v]overlay=0:0:format=auto,fade=t=in:st=0:d=0.25,format=yuv420p[vout]",
                            "-map",
                            "[vout]",
                            "-an",
                            "-c:v",
                            "libx264",
                            "-preset",
                            "veryfast",
                            "-crf",
                            "22",
                            out_seg,
                        ],
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                finally:
                    try:
                        os.unlink(dl_vid)
                    except OSError:
                        pass
            else:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-loop",
                        "1",
                        "-i",
                        ov_png,
                        "-t",
                        f"{dur:.2f}",
                        "-vf",
                        "fps=30,fade=t=in:st=0:d=0.25,format=yuv420p",
                        "-an",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "22",
                        out_seg,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            seg_files.append(out_seg)

        concat_txt = os.path.join(work_dir, "concat.txt")
        with open(concat_txt, "w") as f:
            for sf in seg_files:
                f.write(f"file '{sf}'\n")

        os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)
        bgm_path = _ensure_keeps_light_commercial_bgm()
        vo_path = download_url_to_temp(audio_url, suffix="_vo.mp3") if audio_url else None

        try:
            if vo_path and os.path.exists(vo_path):
                fade_start = max(0.0, total_dur - 1.5)
                cmd_final = [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    concat_txt,
                    "-i",
                    vo_path,
                    "-stream_loop",
                    "-1",
                    "-i",
                    bgm_path,
                    "-filter_complex",
                    f"[1:a]highpass=f=80,equalizer=f=2600:t=q:w=1.2:g=2.5,"
                    f"acompressor=threshold=-22dB:ratio=3.0:attack=5:release=70:makeup=5dB,"
                    f"volume=2.0,alimiter=limit=0.96,apad=whole_dur={total_dur:.2f},asplit=2[vo_main][vo_sc];"
                    f"[2:a]highpass=f=110,lowpass=f=2200,volume=0.045,"
                    f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_start:.2f}:d=1.50[bgm_pre];"
                    f"[bgm_pre][vo_sc]sidechaincompress=threshold=0.015:ratio=6:attack=10:release=250[bgm_ducked];"
                    f"[vo_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                    f"alimiter=limit=0.97[aout]",
                    "-map",
                    "0:v",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-t",
                    f"{total_dur:.2f}",
                    "-movflags",
                    "+faststart",
                    output_mp4_path,
                ]
            else:
                cmd_final = [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    concat_txt,
                    "-stream_loop",
                    "-1",
                    "-i",
                    bgm_path,
                    "-map",
                    "0:v",
                    "-map",
                    "1:a",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-t",
                    f"{total_dur:.2f}",
                    "-movflags",
                    "+faststart",
                    output_mp4_path,
                ]
            subprocess.run(cmd_final, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            if vo_path and os.path.exists(vo_path):
                try:
                    os.unlink(vo_path)
                except OSError:
                    pass
    finally:
        import shutil

        shutil.rmtree(work_dir, ignore_errors=True)

    return {
        "width": W,
        "height": H,
        "frame_rate": fps,
        "duration": total_dur,
        "file_size": os.path.getsize(output_mp4_path),
        "render_time_seconds": round(time.time() - t0, 2),
    }


def _render_keeps_editorial_to_mp4(payload: Dict[str, Any], output_mp4_path: str) -> Dict[str, Any]:
    """
    Render a calm, trust-first Editorial Consumer Guide & Honest Founder Story Reel/Short
    for Keeps: Receipt Scanner Tracker (1080x1920, 30fps):
      - Clean warm-ivory Apple / Wirecutter editorial aesthetic (zero neon, zero spam emojis,
        zero fake star ratings, zero invented dollar amounts).
      - Uses real Keeps Google Play screenshots (keeps_real_dashboard.png, keeps_real_scan.png)
        and optionally real Costco refund receipts (costco_refund_4356.jpg, costco_refund_1634.jpg).
      - Clean studio-EQ human voiceover with NO cheesy synthetic commercial jingle.
    """
    import base64
    import html as html_lib

    t0 = time.time()
    W, H, fps = 1080, 1920, 30

    def esc(val: Any, fallback: str = "") -> str:
        s = str(val if val is not None else fallback).strip()
        return html_lib.escape(s or fallback)

    def load_b64(fname: str, mime: str) -> str:
        p = os.path.join(os.path.dirname(__file__), fname)
        if os.path.exists(p):
            with open(p, "rb") as f:
                return f"data:{mime};base64," + base64.b64encode(f.read()).decode("ascii")
        return ""

    app_icon_b64 = load_b64("keeps_icon.png", "image/png")
    real_dash_b64 = load_b64("keeps_real_dashboard.png", "image/png")
    real_scan_b64 = load_b64("keeps_real_scan.png", "image/png")
    r4356_b64 = load_b64("costco_refund_4356.jpg", "image/jpeg")
    r1634_b64 = load_b64("costco_refund_1634.jpg", "image/jpeg")

    include_costco_receipts = bool(
        r4356_b64
        and r1634_b64
        and (payload.get("includeRealCostcoReceipts") or payload.get("styleKey") == "COSTCO_POLICY_PROOF")
    )

    kicker = esc(payload.get("kicker"), "CONSUMER POLICY GUIDE  •  COSTCO")
    headline = esc(
        payload.get("headline"),
        "Costco has a 30-day price adjustment policy. Most members never use it.",
    )
    subhead = esc(
        payload.get("subhead"),
        "If an item drops in price within 30 days of purchase, you can request the difference at the membership desk — without returning the item.",
    )
    policy_steps = payload.get("policySteps") or [
        {"label": "Step 1", "title": "Buy & Keep the Receipt", "detail": "Applies to in-warehouse and Costco.com purchases."},
        {"label": "Step 2", "title": "Price Drops Within 30 Days", "detail": "Watch for monthly coupon books or markdowns."},
        {"label": "Step 3", "title": "Request the Adjustment", "detail": "Show your receipt at the membership desk for a card refund."},
    ]
    miss_reasons = payload.get("missReasons") or [
        {"title": "Paper receipts get lost or fade", "detail": "Thermal ink degrades inside wallets and car gloveboxes within months."},
        {"title": "Return windows pass quietly", "detail": "14 days at Target, 15 days at Best Buy, and 30 days for Costco price adjustments."},
        {"title": "Nobody checks old prices manually", "detail": "Once you bring items home, it is easy to forget what you paid."},
    ]
    founder_headline = esc(
        payload.get("founderHeadline"),
        "That is why I built Keeps — a quiet, private receipt tracker.",
    )
    store_availability = esc(
        payload.get("storeAvailability"),
        "Search \"Keeps Receipt Scanner\" on Google Play",
    )

    raw_lines = payload.get("sceneLines") or [
        "Most Costco members do not realize there is an official thirty-day price adjustment policy.",
        "Last week, I checked my own Costco run after getting an alert and walked out with a forty-three dollar and fifty-six cent refund back on my Visa.",
        "The very next day, a second item from that trip went on sale for another sixteen dollars and thirty-four cents back — almost sixty dollars total without returning anything.",
        "The only reason people miss these policies is simple: paper receipts get buried, thermal ink fades, and nobody remembers to re-check prices.",
        "That is why I built a small, private app called Keeps. You just snap a photo of your receipt — no bank login or card linking required.",
        "It tracks your return windows, warranties, and optional price-drop alerts in one place. It is free to try on Google Play if you find it useful.",
    ]
    scene_lines = [esc(x) for x in raw_lines[:6]]
    while len(scene_lines) < 6:
        scene_lines.append("Simple receipt and return window tracking, stored privately.")

    raw_durs = payload.get("videoDurations") or [6.5, 6.5, 6.5, 6.5, 7.0, 6.0]
    seg_durations = [max(4.0, float(d)) for d in raw_durs[:6]]
    while len(seg_durations) < 6:
        seg_durations.append(6.5)
    total_dur = float(payload.get("totalAudioDuration") or sum(seg_durations))
    audio_url = str(payload.get("audio_url") or "")

    def top_bar(idx: int, label: str) -> str:
        pct = int(round((idx / 6.0) * 100))
        return f"""
  <div style="width:920px;margin-bottom:38px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <span style="font-size:21px;font-weight:700;color:#0F766E;letter-spacing:1.4px;text-transform:uppercase;">{esc(label)}</span>
      <span style="font-size:20px;font-weight:600;color:#64748B;">0{idx} / 06</span>
    </div>
    <div style="width:100%;height:5px;background:#E2E8F0;border-radius:3px;overflow:hidden;">
      <div style="width:{pct}%;height:100%;background:#0F766E;border-radius:3px;"></div>
    </div>
  </div>"""

    def caption_footer(text: str) -> str:
        return f"""
  <div style="width:920px;margin-top:auto;background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:26px;padding:24px 32px;box-shadow:0 10px 30px rgba(15,23,42,0.05);">
    <div style="font-size:26px;font-weight:600;color:#1E293B;line-height:1.38;">"{text}"</div>
  </div>"""

    # Build Policy Steps HTML
    steps_html_parts = []
    for idx_s, st in enumerate(policy_steps[:3], start=1):
        st_title = esc(st.get("title") if isinstance(st, dict) else st)
        st_detail = esc(st.get("detail") if isinstance(st, dict) else "")
        steps_html_parts.append(
            f"""
    <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:26px;padding:28px 32px;display:flex;align-items:flex-start;gap:24px;box-shadow:0 8px 24px rgba(15,23,42,0.04);">
      <div style="width:54px;height:54px;border-radius:16px;background:#F0FDFA;border:1.5px solid #99F6E4;color:#0F766E;font-size:26px;font-weight:800;display:flex;align-items:center;justify-content:center;flex-shrink:0;">{idx_s}</div>
      <div>
        <div style="font-size:30px;font-weight:800;color:#0F172A;line-height:1.2;">{st_title}</div>
        <div style="font-size:24px;font-weight:500;color:#475569;margin-top:6px;line-height:1.35;">{st_detail}</div>
      </div>
    </div>"""
        )
    steps_block = "\n".join(steps_html_parts)

    # Build Miss Reasons HTML
    miss_html_parts = []
    for idx_m, mr in enumerate(miss_reasons[:3], start=1):
        mr_title = esc(mr.get("title") if isinstance(mr, dict) else mr)
        mr_detail = esc(mr.get("detail") if isinstance(mr, dict) else "")
        miss_html_parts.append(
            f"""
    <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:28px;padding:32px 36px;box-shadow:0 10px 28px rgba(15,23,42,0.04);">
      <div style="font-size:19px;font-weight:700;color:#6366F1;letter-spacing:1.2px;text-transform:uppercase;margin-bottom:8px;">REASON 0{idx_m}</div>
      <div style="font-size:33px;font-weight:800;color:#0F172A;line-height:1.2;">{mr_title}</div>
      <div style="font-size:25px;font-weight:500;color:#475569;margin-top:10px;line-height:1.38;">{mr_detail}</div>
    </div>"""
        )
    miss_block = "\n".join(miss_html_parts)

    # Scene 1 — Clean Editorial Policy Fact
    s1_html = f"""
<div style="width:1080px;height:1920px;background:#F8F7F4;display:flex;flex-direction:column;align-items:center;padding:110px 80px 260px 80px;">
  {top_bar(1, kicker)}
  <div style="width:920px;">
    <h1 style="font-size:60px;font-weight:900;color:#0F172A;line-height:1.12;letter-spacing:-1px;">{headline}</h1>
    <p style="font-size:29px;font-weight:500;color:#475569;line-height:1.42;margin-top:24px;">{subhead}</p>
  </div>
  <div style="width:920px;margin-top:44px;display:flex;flex-direction:column;gap:26px;">
    {steps_block}
  </div>
  <div style="width:920px;margin-top:30px;background:#F0FDFA;border:1.5px solid #99F6E4;border-radius:20px;padding:20px 28px;display:flex;justify-content:space-between;align-items:center;">
    <span style="font-size:22px;font-weight:700;color:#0F766E;">Verifiable Store Policy</span>
    <span style="font-size:21px;font-weight:600;color:#115E59;">Works in-warehouse &amp; online within 30 days</span>
  </div>
  {caption_footer(scene_lines[0])}
</div>"""

    if include_costco_receipts:
        # Scene 2 — Real Unedited Costco Refund Slip #1 ($43.56)
        s2_html = f"""
<div style="width:1080px;height:1920px;background:#F8F7F4;display:flex;flex-direction:column;align-items:center;padding:110px 80px 260px 80px;">
  {top_bar(2, "REAL EXAMPLE  •  NOV 10")}
  <div style="width:920px;">
    <h1 style="font-size:54px;font-weight:900;color:#0F172A;line-height:1.12;letter-spacing:-0.8px;">What happened on my own Costco trip.</h1>
    <p style="font-size:26px;font-weight:500;color:#475569;margin-top:14px;">Unedited tender receipt from the Costco membership desk.</p>
  </div>
  <div style="width:920px;margin-top:34px;background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:32px;padding:24px;box-shadow:0 16px 40px rgba(15,23,42,0.06);display:flex;gap:28px;align-items:stretch;">
    <div style="width:450px;height:760px;border-radius:22px;overflow:hidden;border:1px solid #CBD5E1;background:#111;">
      <img src="{r4356_b64}" style="width:100%;height:100%;object-fit:cover;object-position:center 48%;" />
    </div>
    <div style="flex:1;display:flex;flex-direction:column;justify-content:center;gap:26px;padding:12px 10px;">
      <div>
        <div style="font-size:20px;font-weight:700;color:#64748B;letter-spacing:1px;">DATE &amp; LOCATION</div>
        <div style="font-size:30px;font-weight:800;color:#0F172A;margin-top:6px;">Nov 10 • Costco Desk</div>
      </div>
      <div style="height:1.5px;background:#E2E8F0;"></div>
      <div>
        <div style="font-size:20px;font-weight:700;color:#64748B;letter-spacing:1px;">TENDER RESULT</div>
        <div style="font-size:30px;font-weight:800;color:#0F172A;margin-top:6px;">Approved — Refund</div>
      </div>
      <div style="height:1.5px;background:#E2E8F0;"></div>
      <div style="background:#F0FDFA;border:1.5px solid #99F6E4;border-radius:22px;padding:22px 24px;">
        <div style="font-size:19px;font-weight:700;color:#0F766E;letter-spacing:0.8px;">CREDITED TO VISA</div>
        <div style="font-size:56px;font-weight:900;color:#0F766E;line-height:1.1;margin-top:6px;">$43.56</div>
      </div>
      <div style="font-size:22px;font-weight:500;color:#475569;line-height:1.4;">No return needed — just showed the receipt at the counter.</div>
    </div>
  </div>
  {caption_footer(scene_lines[1])}
</div>"""

        # Scene 3 — Both Real Unedited Costco Refund Slips ($43.56 + $16.34)
        s3_html = f"""
<div style="width:1080px;height:1920px;background:#F8F7F4;display:flex;flex-direction:column;align-items:center;padding:110px 80px 260px 80px;">
  {top_bar(3, "REAL EXAMPLE  •  NOV 11")}
  <div style="width:920px;">
    <h1 style="font-size:52px;font-weight:900;color:#0F172A;line-height:1.12;letter-spacing:-0.8px;">A second item dropped the next day.</h1>
    <p style="font-size:26px;font-weight:500;color:#475569;margin-top:14px;">Two real adjustment slips from the same week — $59.90 total back on Visa.</p>
  </div>
  <div style="width:920px;margin-top:34px;display:flex;gap:24px;">
    <div style="flex:1;background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:28px;padding:18px;box-shadow:0 12px 32px rgba(15,23,42,0.05);">
      <div style="height:560px;border-radius:18px;overflow:hidden;border:1px solid #CBD5E1;margin-bottom:16px;">
        <img src="{r4356_b64}" style="width:100%;height:100%;object-fit:cover;object-position:center 48%;" />
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;">
        <div>
          <div style="font-size:19px;font-weight:700;color:#64748B;">SLIP 1 • NOV 10</div>
          <div style="font-size:24px;font-weight:800;color:#0F172A;">Visa Refund</div>
        </div>
        <span style="background:#F0FDFA;border:1.5px solid #99F6E4;color:#0F766E;font-size:28px;font-weight:900;padding:8px 18px;border-radius:14px;">$43.56</span>
      </div>
    </div>
    <div style="flex:1;background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:28px;padding:18px;box-shadow:0 12px 32px rgba(15,23,42,0.05);">
      <div style="height:560px;border-radius:18px;overflow:hidden;border:1px solid #CBD5E1;margin-bottom:16px;">
        <img src="{r1634_b64}" style="width:100%;height:100%;object-fit:cover;object-position:center 42%;" />
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;">
        <div>
          <div style="font-size:19px;font-weight:700;color:#64748B;">SLIP 2 • NOV 11</div>
          <div style="font-size:24px;font-weight:800;color:#0F172A;">Visa Refund</div>
        </div>
        <span style="background:#F0FDFA;border:1.5px solid #99F6E4;color:#0F766E;font-size:28px;font-weight:900;padding:8px 18px;border-radius:14px;">$16.34</span>
      </div>
    </div>
  </div>
  <div style="width:920px;margin-top:24px;background:#FFFFFF;border:1.5px solid #99F6E4;border-radius:22px;padding:20px 30px;display:flex;justify-content:space-between;align-items:center;">
    <span style="font-size:25px;font-weight:700;color:#334155;">Combined Visa Credit (No Items Returned)</span>
    <span style="font-size:34px;font-weight:900;color:#0F766E;">$59.90</span>
  </div>
  {caption_footer(scene_lines[2])}
</div>"""
    else:
        # Non-Costco editorial scenes 2 & 3 using real Keeps scan screenshot & policy comparison
        s2_html = f"""
<div style="width:1080px;height:1920px;background:#F8F7F4;display:flex;flex-direction:column;align-items:center;padding:110px 80px 260px 80px;">
  {top_bar(2, "VERIFIED STORE POLICIES")}
  <div style="width:920px;">
    <h1 style="font-size:54px;font-weight:900;color:#0F172A;line-height:1.12;letter-spacing:-0.8px;">Standard return &amp; adjustment windows.</h1>
    <p style="font-size:26px;font-weight:500;color:#475569;margin-top:14px;">Published policies you can verify on each retailer's website.</p>
  </div>
  <div style="width:920px;margin-top:42px;display:flex;flex-direction:column;gap:22px;">
    <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:26px;padding:30px 34px;display:flex;justify-content:space-between;align-items:center;">
      <div>
        <div style="font-size:32px;font-weight:800;color:#0F172A;">Costco</div>
        <div style="font-size:23px;font-weight:500;color:#475569;margin-top:4px;">Price adjustment at membership desk or online</div>
      </div>
      <span style="background:#F0FDFA;border:1.5px solid #99F6E4;color:#0F766E;font-size:26px;font-weight:800;padding:10px 22px;border-radius:16px;">30 Days</span>
    </div>
    <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:26px;padding:30px 34px;display:flex;justify-content:space-between;align-items:center;">
      <div>
        <div style="font-size:32px;font-weight:800;color:#0F172A;">Best Buy</div>
        <div style="font-size:23px;font-weight:500;color:#475569;margin-top:4px;">Standard return &amp; price-match eligibility window</div>
      </div>
      <span style="background:#EEF2FF;border:1.5px solid #C7D2FE;color:#4338CA;font-size:26px;font-weight:800;padding:10px 22px;border-radius:16px;">15 Days</span>
    </div>
    <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:26px;padding:30px 34px;display:flex;justify-content:space-between;align-items:center;">
      <div>
        <div style="font-size:32px;font-weight:800;color:#0F172A;">Target</div>
        <div style="font-size:23px;font-weight:500;color:#475569;margin-top:4px;">Post-purchase price match with receipt</div>
      </div>
      <span style="background:#FFFBEB;border:1.5px solid #FDE68A;color:#B45309;font-size:26px;font-weight:800;padding:10px 22px;border-radius:16px;">14 Days</span>
    </div>
    <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:26px;padding:30px 34px;display:flex;justify-content:space-between;align-items:center;">
      <div>
        <div style="font-size:32px;font-weight:800;color:#0F172A;">Manufacturer Warranties</div>
        <div style="font-size:23px;font-weight:500;color:#475569;margin-top:4px;">Require a legible proof-of-purchase receipt</div>
      </div>
      <span style="background:#F1F5F9;border:1.5px solid #CBD5E1;color:#334155;font-size:26px;font-weight:800;padding:10px 22px;border-radius:16px;">1–2 Years</span>
    </div>
  </div>
  {caption_footer(scene_lines[1])}
</div>"""

        s3_html = f"""
<div style="width:1080px;height:1920px;background:#F8F7F4;display:flex;flex-direction:column;align-items:center;padding:110px 80px 260px 80px;">
  {top_bar(3, "HOW TO KEEP RECEIPTS ORGANIZED")}
  <div style="width:920px;">
    <h1 style="font-size:54px;font-weight:900;color:#0F172A;line-height:1.12;letter-spacing:-0.8px;">A simple 2-second habit right after checkout.</h1>
    <p style="font-size:26px;font-weight:500;color:#475569;margin-top:14px;">Digitize the receipt before thermal paper fades or gets tossed.</p>
  </div>
  <div style="width:920px;margin-top:36px;display:flex;gap:34px;align-items:center;">
    <div style="width:410px;height:820px;border-radius:48px;border:10px solid #0F172A;overflow:hidden;box-shadow:0 24px 60px rgba(15,23,42,0.16);background:#FFFFFF;flex-shrink:0;">
      <img src="{real_scan_b64}" style="width:100%;height:100%;object-fit:cover;" />
    </div>
    <div style="flex:1;display:flex;flex-direction:column;gap:24px;">
      <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:24px;padding:24px 26px;">
        <div style="font-size:25px;font-weight:800;color:#0F172A;">Snap Once</div>
        <div style="font-size:22px;font-weight:500;color:#475569;margin-top:6px;line-height:1.38;">Saves the receipt copy so faded ink never blocks a warranty claim.</div>
      </div>
      <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:24px;padding:24px 26px;">
        <div style="font-size:25px;font-weight:800;color:#0F172A;">Auto Return Dates</div>
        <div style="font-size:22px;font-weight:500;color:#475569;margin-top:6px;line-height:1.38;">Logs the purchase date and reminds you before the return cutoff.</div>
      </div>
      <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:24px;padding:24px 26px;">
        <div style="font-size:25px;font-weight:800;color:#0F172A;">Local-First Privacy</div>
        <div style="font-size:22px;font-weight:500;color:#475569;margin-top:6px;line-height:1.38;">Stored on your phone — no bank account credentials needed.</div>
      </div>
    </div>
  </div>
  {caption_footer(scene_lines[2])}
</div>"""

    # Scene 4 — Why Most Shoppers Miss These Policies
    s4_html = f"""
<div style="width:1080px;height:1920px;background:#F8F7F4;display:flex;flex-direction:column;align-items:center;padding:110px 80px 260px 80px;">
  {top_bar(4, "THE EVERYDAY PROBLEM")}
  <div style="width:920px;">
    <h1 style="font-size:56px;font-weight:900;color:#0F172A;line-height:1.12;letter-spacing:-0.8px;">Nobody has time to track old receipts manually.</h1>
    <p style="font-size:27px;font-weight:500;color:#475569;margin-top:16px;">Even when you know the store policy, three small things get in the way.</p>
  </div>
  <div style="width:920px;margin-top:48px;display:flex;flex-direction:column;gap:30px;">
    {miss_block}
  </div>
  <div style="width:920px;margin-top:32px;background:#EEF2FF;border:1.5px solid #C7D2FE;border-radius:20px;padding:22px 28px;text-align:center;">
    <span style="font-size:23px;font-weight:700;color:#3730A3;">Keeping receipts organized shouldn't require handing over your bank login.</span>
  </div>
  {caption_footer(scene_lines[3])}
</div>"""

    # Scene 5 — Honest Founder Intro + Real Keeps App Dashboard Screenshot
    s5_html = f"""
<div style="width:1080px;height:1920px;background:#F8F7F4;display:flex;flex-direction:column;align-items:center;padding:110px 80px 260px 80px;">
  {top_bar(5, "WHY I BUILT KEEPS")}
  <div style="width:920px;">
    <h1 style="font-size:52px;font-weight:900;color:#0F172A;line-height:1.12;letter-spacing:-0.8px;">{founder_headline}</h1>
  </div>
  <div style="width:920px;margin-top:34px;display:flex;gap:34px;align-items:center;">
    <div style="width:410px;height:820px;border-radius:48px;border:10px solid #0F172A;overflow:hidden;box-shadow:0 24px 60px rgba(15,23,42,0.16);background:#FFFFFF;flex-shrink:0;">
      <img src="{real_dash_b64}" style="width:100%;height:100%;object-fit:cover;" />
    </div>
    <div style="flex:1;display:flex;flex-direction:column;gap:22px;">
      <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:24px;padding:24px 26px;">
        <div style="font-size:18px;font-weight:700;color:#0F766E;letter-spacing:1px;">PRIVACY FIRST</div>
        <div style="font-size:26px;font-weight:800;color:#0F172A;margin-top:6px;">No Bank Login Needed</div>
        <div style="font-size:21px;font-weight:500;color:#475569;margin-top:6px;line-height:1.38;">Never asks for your bank or credit card passwords. Just scan your receipt.</div>
      </div>
      <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:24px;padding:24px 26px;">
        <div style="font-size:18px;font-weight:700;color:#4F46E5;letter-spacing:1px;">SIMPLE TRACKING</div>
        <div style="font-size:26px;font-weight:800;color:#0F172A;margin-top:6px;">Returns &amp; Warranties</div>
        <div style="font-size:21px;font-weight:500;color:#475569;margin-top:6px;line-height:1.38;">Keeps every receipt legible in one dashboard with return countdowns.</div>
      </div>
      <div style="background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:24px;padding:24px 26px;">
        <div style="font-size:18px;font-weight:700;color:#0F766E;letter-spacing:1px;">OPTIONAL ALERTS</div>
        <div style="font-size:26px;font-weight:800;color:#0F172A;margin-top:6px;">Price Drop Reminders</div>
        <div style="font-size:21px;font-weight:500;color:#475569;margin-top:6px;line-height:1.38;">Get a quiet email or push reminder if a tracked item drops in price.</div>
      </div>
    </div>
  </div>
  {caption_footer(scene_lines[4])}
</div>"""

    # Scene 6 — Quiet, Credible Minimalist Brand Card (Zero Scammy Hype)
    s6_html = f"""
<div style="width:1080px;height:1920px;background:#F8F7F4;display:flex;flex-direction:column;align-items:center;padding:110px 80px 260px 80px;">
  {top_bar(6, "KEEPS  •  RECEIPT & RETURN TRACKER")}
  <div style="flex:1;width:920px;display:flex;flex-direction:column;align-items:center;justify-content:center;">
    <div style="width:100%;background:#FFFFFF;border:1.5px solid #E2E8F0;border-radius:42px;padding:64px 56px;box-shadow:0 24px 60px rgba(15,23,42,0.06);display:flex;flex-direction:column;align-items:center;text-align:center;">
      <img src="{app_icon_b64}" style="width:176px;height:176px;border-radius:40px;box-shadow:0 16px 36px rgba(99,102,241,0.22);margin-bottom:34px;" />
      <h1 style="font-size:58px;font-weight:900;color:#0F172A;line-height:1.12;letter-spacing:-1px;">Keeps: Receipt Scanner Tracker</h1>
      <p style="font-size:29px;font-weight:500;color:#475569;line-height:1.45;margin-top:20px;max-width:740px;">
        Organize receipts, track return windows and warranties, and catch store price adjustments — without linking your bank account.
      </p>
      <div style="width:100%;height:1.5px;background:#E2E8F0;margin:40px 0;"></div>
      <div style="display:flex;gap:18px;flex-wrap:wrap;justify-content:center;margin-bottom:36px;">
        <span style="background:#F8FAFC;border:1.5px solid #CBD5E1;color:#1E293B;font-size:22px;font-weight:700;padding:12px 24px;border-radius:16px;">Local-First Privacy</span>
        <span style="background:#F8FAFC;border:1.5px solid #CBD5E1;color:#1E293B;font-size:22px;font-weight:700;padding:12px 24px;border-radius:16px;">No Bank Login</span>
        <span style="background:#F8FAFC;border:1.5px solid #CBD5E1;color:#1E293B;font-size:22px;font-weight:700;padding:12px 24px;border-radius:16px;">Free to Start</span>
      </div>
      <div style="background:#0F172A;color:#FFFFFF;font-size:26px;font-weight:700;padding:22px 42px;border-radius:20px;">
        {store_availability}
      </div>
    </div>
  </div>
  {caption_footer(scene_lines[5])}
</div>"""

    work_dir = tempfile.mkdtemp(prefix="keeps_ed_")
    try:
        card_htmls = [s1_html, s2_html, s3_html, s4_html, s5_html, s6_html]
        seg_files: List[str] = []
        for idx, (chtml, dur) in enumerate(zip(card_htmls, seg_durations), start=1):
            png_path = os.path.join(work_dir, f"ed_{idx}.png")
            _render_chrome_card_png(chtml, png_path, transparent=False)
            out_seg = os.path.join(work_dir, f"seg_{idx}.mp4")
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loop",
                    "1",
                    "-i",
                    png_path,
                    "-t",
                    f"{dur:.2f}",
                    "-vf",
                    "fps=30,fade=t=in:st=0:d=0.25,format=yuv420p",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "21",
                    out_seg,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            seg_files.append(out_seg)

        concat_txt = os.path.join(work_dir, "concat.txt")
        with open(concat_txt, "w") as f:
            for sf in seg_files:
                f.write(f"file '{sf}'\n")

        os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)
        vo_path = download_url_to_temp(audio_url, suffix="_vo.mp3") if audio_url else None
        try:
            if vo_path and os.path.exists(vo_path):
                # Clean, warm studio-podcast vocal EQ — NO cheesy synthetic marimba jingle!
                fade_start = max(0.0, total_dur - 0.6)
                cmd_final = [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    concat_txt,
                    "-i",
                    vo_path,
                    "-af",
                    f"highpass=f=75,equalizer=f=2400:t=q:w=1.2:g=1.8,"
                    f"acompressor=threshold=-20dB:ratio=2.2:attack=8:release=80:makeup=3dB,"
                    f"alimiter=limit=0.95,apad=whole_dur={total_dur:.2f},afade=t=out:st={fade_start:.2f}:d=0.60",
                    "-map",
                    "0:v",
                    "-map",
                    "1:a",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-t",
                    f"{total_dur:.2f}",
                    "-movflags",
                    "+faststart",
                    output_mp4_path,
                ]
            else:
                cmd_final = [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    concat_txt,
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=44100",
                    "-map",
                    "0:v",
                    "-map",
                    "1:a",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-t",
                    f"{total_dur:.2f}",
                    "-movflags",
                    "+faststart",
                    output_mp4_path,
                ]
            subprocess.run(cmd_final, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            if vo_path and os.path.exists(vo_path):
                try:
                    os.unlink(vo_path)
                except OSError:
                    pass
    finally:
        import shutil

        shutil.rmtree(work_dir, ignore_errors=True)

    return {
        "width": W,
        "height": H,
        "frame_rate": fps,
        "duration": total_dur,
        "file_size": os.path.getsize(output_mp4_path),
        "render_time_seconds": round(time.time() - t0, 2),
    }


def _render_keeps_story_commercial_to_mp4(payload: Dict[str, Any], output_mp4_path: str) -> Dict[str, Any]:
    """
    Render a professional 6-scene, story-driven Keeps App commercial (1080x1920, 30fps):
      - Persistent Keeps App icon + brand header from 0.0s across all 6 scenes
      - App-first storytelling: Scene 1 (Story Hook + Immediate Keeps Reveal) ->
        Scene 2 (Live Keeps Scanner iPhone UI) -> Scene 3 (Populated Keeps Dashboard UI) ->
        Scene 4 (Keeps Push Alert & Story Payoff) -> Scene 5 (4-Benefit Bento Grid) ->
        Scene 6 (Google Play & Apple App Store Search + Download Guide)
      - Subtle Ken Burns motion + 0.35s smooth crossfades
      - Broadcast ElevenLabs voiceover + whisper-light commercial BGM with 6:1 sidechain ducking
    """
    import base64
    import html as html_lib
    import shutil

    t0 = time.time()
    W, H, fps = 1080, 1920, 30

    def esc(val: Any, fallback: str = "") -> str:
        s = str(val if val is not None else fallback).strip()
        return html_lib.escape(s or fallback)

    icon_path = os.path.join(os.path.dirname(__file__), "keeps_icon.png")
    app_icon_b64 = ""
    if os.path.exists(icon_path):
        with open(icon_path, "rb") as f:
            app_icon_b64 = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")

    st = payload.get("story") or {}
    char_name = esc(st.get("characterName"), "Maya")
    hook_top = esc(st.get("hookTop"), f"Meet {char_name}.")
    hook_line2 = esc(st.get("hookLine2"), "She Almost Threw Away")
    hook_highlight = esc(st.get("hookHighlight"), "$70.")
    hook_subhead = esc(
        st.get("hookSubhead"),
        "Most receipts end up crumpled in a bag. Here is how the Keeps App turned one receipt into cash back.",
    )
    before_result = esc(st.get("beforeResult"), "Missed price drops & expired returns")
    after_result = esc(st.get("afterResult"), "Saved $70 back to her card")
    store_name = esc(st.get("storeName"), "BEST BUY")
    item_name = esc(st.get("itemName"), "Sony WH-1000XM5")
    paid_price = esc(st.get("paidPrice"), "$349.99")
    new_price = esc(st.get("newPrice"), "$279.99")
    saved_amount = esc(st.get("savedAmount"), "$70.00")
    return_window = esc(st.get("returnWindow"), "30 days")

    alert_title = esc(st.get("alertTitle"), "5 Days Later:")
    alert_highlight = esc(st.get("alertHighlight"), "Keeps Pinged Her Phone!")
    alert_subhead = esc(st.get("alertSubhead"), "Her item went on sale — before her return window closed.")
    notif_type = esc(st.get("notifType"), "Price Drop Alert")
    notif_headline = esc(st.get("notifHeadline"), f"{item_name} dropped {saved_amount}!")
    notif_body = esc(st.get("notifBody"), "Tap to open your saved receipt & claim your price adjustment.")
    payoff_badge = esc(st.get("payoffBadge"), "✓ REFUND CLAIMED")
    payoff_banner = esc(
        st.get("payoffBanner"),
        f"💰 +{saved_amount} Back on {char_name}'s Card — Without Returning Anything!",
    )

    raw_lines = payload.get("sceneLines") or [
        f"Meet {char_name}. After buying new headphones, she almost tossed the paper receipt — until she scanned it with the Keeps App.",
        "She opened the Keeps App and snapped one quick photo. In two seconds, Keeps saved the receipt, return deadline, and warranty.",
        f"While {char_name} went about her week, Keeps tracked her return countdown and monitored prices automatically in the background.",
        f"Five days later, Keeps sent an instant alert. {char_name} showed her saved receipt in the app and got {saved_amount} refunded back to her card.",
        "Receipts, warranties, return countdowns, and price-drop alerts — all inside one private app with no bank login required.",
        "Stop letting receipts cost you money. Search Keeps Receipt Scanner on Google Play or the App Store and try it free today.",
    ]
    scene_lines = [esc(x) for x in raw_lines[:6]]
    while len(scene_lines) < 6:
        scene_lines.append("Protect every purchase with the Keeps App — free on Google Play & the App Store.")

    raw_durs = payload.get("videoDurations") or [6.5, 7.0, 6.5, 7.0, 6.5, 6.5]
    seg_durations = [max(4.0, float(d)) for d in raw_durs[:6]]
    while len(seg_durations) < 6:
        seg_durations.append(6.5)
    total_dur = float(payload.get("totalAudioDuration") or sum(seg_durations))
    audio_url = str(payload.get("audio_url") or "")

    def brand_header(step_num: int, step_label: str) -> str:
        pct = int(round((step_num / 6.0) * 100))
        return f"""
  <div style="position:relative;z-index:5;width:940px;margin-bottom:34px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
      <div style="display:flex;align-items:center;gap:16px;background:rgba(255,255,255,0.09);border:1.5px solid rgba(255,255,255,0.18);border-radius:26px;padding:10px 24px 10px 12px;">
        <img src="{app_icon_b64}" style="width:52px;height:52px;border-radius:14px;box-shadow:0 6px 16px rgba(124,111,249,0.45);" />
        <div>
          <div style="font-size:25px;font-weight:900;color:#FFFFFF;line-height:1.05;letter-spacing:-0.3px;">Keeps App</div>
          <div style="font-size:15px;font-weight:700;color:#C4B5FD;letter-spacing:0.3px;">AI Receipt &amp; Refund Tracker</div>
        </div>
      </div>
      <div style="background:rgba(124,111,249,0.22);border:1.5px solid #8B5CF6;border-radius:24px;padding:12px 24px;">
        <span style="font-size:20px;font-weight:800;color:#E9D5FF;letter-spacing:1.1px;">0{step_num} • {esc(step_label)}</span>
      </div>
    </div>
    <div style="width:100%;height:6px;background:rgba(255,255,255,0.12);border-radius:4px;overflow:hidden;">
      <div style="width:{pct}%;height:100%;background:linear-gradient(90deg, #7C6FF9 0%, #10B981 100%);border-radius:4px;"></div>
    </div>
  </div>"""

    def subtitle_pill(caption_text: str) -> str:
        return f"""
  <div style="position:relative;z-index:5;width:940px;margin-top:auto;background:rgba(15,23,42,0.84);border:1.5px solid rgba(167,139,250,0.35);border-radius:28px;padding:24px 34px;box-shadow:0 16px 40px rgba(0,0,0,0.4);">
    <div style="font-size:26px;font-weight:700;color:#F8FAFC;line-height:1.35;text-align:center;">{caption_text}</div>
  </div>"""

    s1_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 28%, #2E1B69 0%, #130B2E 52%, #090517 100%);display:flex;flex-direction:column;align-items:center;padding:110px 70px 210px 70px;position:relative;">
  <div style="position:absolute;top:420px;width:820px;height:820px;background:radial-gradient(circle, rgba(124,111,249,0.28) 0%, transparent 70%);z-index:0;"></div>
  {brand_header(1, "THE STORY")}
  <div style="position:relative;z-index:2;width:940px;text-align:center;">
    <div style="display:inline-block;background:rgba(16,185,129,0.18);border:1.5px solid #10B981;border-radius:40px;padding:10px 28px;margin-bottom:24px;">
      <span style="font-size:22px;font-weight:800;color:#6EE7B7;letter-spacing:1.2px;">REAL SHOPPER STORY • POWERED BY KEEPS</span>
    </div>
    <h1 style="font-size:72px;font-weight:900;color:#FFFFFF;line-height:1.08;letter-spacing:-1.5px;">
      {hook_top}<br/>{hook_line2} <span style="color:#34D399;">{hook_highlight}</span>
    </h1>
    <p style="font-size:30px;font-weight:500;color:#CBD5E1;line-height:1.38;margin-top:22px;padding:0 24px;">
      {hook_subhead}
    </p>
  </div>
  <div style="position:relative;z-index:2;width:940px;margin-top:46px;display:flex;align-items:center;justify-content:space-between;gap:24px;">
    <div style="width:390px;background:rgba(255,255,255,0.06);border:1.5px solid rgba(244,63,94,0.45);border-radius:34px;padding:34px 28px;text-align:center;">
      <div style="font-size:18px;font-weight:800;color:#FDA4AF;letter-spacing:1.2px;margin-bottom:16px;">WITHOUT KEEPS</div>
      <div style="background:#FFFBEB;border-radius:20px;padding:26px 22px;color:#334155;text-align:left;box-shadow:0 14px 30px rgba(0,0,0,0.4);transform:rotate(-2deg);">
        <div style="font-size:20px;font-weight:900;color:#0F172A;border-bottom:2px dashed #CBD5E1;padding-bottom:10px;margin-bottom:12px;">STORE RECEIPT</div>
        <div style="font-size:19px;font-weight:700;display:flex;justify-content:space-between;"><span>{item_name[:18]}</span><span>{paid_price}</span></div>
        <div style="font-size:17px;color:#94A3B8;margin-top:8px;">Return window: {return_window}</div>
        <div style="font-size:17px;color:#EF4444;font-weight:800;margin-top:12px;">✗ Faded &amp; forgotten</div>
      </div>
      <div style="margin-top:22px;font-size:22px;font-weight:700;color:#FECDD3;">{before_result}</div>
    </div>
    <div style="width:76px;height:76px;border-radius:38px;background:linear-gradient(135deg,#7C6FF9,#10B981);display:flex;align-items:center;justify-content:center;font-size:38px;font-weight:900;color:#FFFFFF;flex-shrink:0;box-shadow:0 12px 30px rgba(124,111,249,0.5);">→</div>
    <div style="width:426px;background:linear-gradient(155deg, rgba(124,111,249,0.28) 0%, rgba(16,185,129,0.18) 100%);border:2.5px solid #8B5CF6;border-radius:34px;padding:34px 28px;text-align:center;box-shadow:0 24px 60px rgba(124,111,249,0.32);">
      <div style="font-size:18px;font-weight:800;color:#6EE7B7;letter-spacing:1.2px;margin-bottom:16px;">WITH THE KEEPS APP</div>
      <div style="background:#FFFFFF;border-radius:24px;padding:24px;text-align:left;box-shadow:0 16px 36px rgba(0,0,0,0.45);">
        <div style="display:flex;align-items:center;gap:14px;margin-bottom:16px;">
          <img src="{app_icon_b64}" style="width:58px;height:58px;border-radius:15px;" />
          <div>
            <div style="font-size:23px;font-weight:900;color:#0F172A;">Keeps App</div>
            <div style="font-size:16px;font-weight:700;color:#059669;">● Active Protection</div>
          </div>
        </div>
        <div style="background:#F0FDF4;border:1.5px solid #86EFAC;border-radius:16px;padding:14px 16px;margin-bottom:10px;font-size:19px;font-weight:800;color:#065F46;">✓ 2-Sec Receipt Vault</div>
        <div style="background:#EEF2FF;border:1.5px solid #C7D2FE;border-radius:16px;padding:14px 16px;font-size:19px;font-weight:800;color:#3730A3;">✓ Auto Price &amp; Return Watch</div>
      </div>
      <div style="margin-top:20px;font-size:22px;font-weight:800;color:#FFFFFF;">{after_result}</div>
    </div>
  </div>
  {subtitle_pill(scene_lines[0])}
</div>"""

    s2_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 38%, #2B1966 0%, #140B33 55%, #090517 100%);display:flex;flex-direction:column;align-items:center;padding:110px 70px 210px 70px;position:relative;">
  <div style="position:absolute;top:520px;width:820px;height:820px;background:radial-gradient(circle, rgba(56,189,248,0.22) 0%, transparent 70%);z-index:0;"></div>
  {brand_header(2, "STEP 1 • SNAP RECEIPT")}
  <div style="position:relative;z-index:2;width:940px;text-align:center;">
    <h1 style="font-size:66px;font-weight:900;color:#FFFFFF;line-height:1.08;letter-spacing:-1.2px;">
      Snap Any Receipt in <span style="color:#38BDF8;">2 Seconds.</span>
    </h1>
    <p style="font-size:28px;font-weight:500;color:#CBD5E1;margin-top:14px;">
      Keeps AI reads every detail automatically — no typing, no bank login.
    </p>
  </div>
  <div style="position:relative;z-index:2;width:940px;margin-top:38px;display:flex;align-items:center;gap:34px;">
    <div style="width:490px;height:960px;background:#0F172A;border-radius:58px;border:12px solid #272244;box-shadow:0 32px 80px rgba(0,0,0,0.65), 0 0 0 2px rgba(167,139,250,0.35);overflow:hidden;display:flex;flex-direction:column;flex-shrink:0;">
      <div style="background:linear-gradient(135deg, #7C6FF9 0%, #6355E8 100%);padding:20px 24px 18px 24px;color:#FFFFFF;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
          <span style="font-size:19px;font-weight:700;">11:20</span>
          <div style="width:124px;height:30px;background:#09090B;border-radius:16px;"></div>
          <span style="font-size:17px;font-weight:700;">5G 100%</span>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;">
            <img src="{app_icon_b64}" style="width:36px;height:36px;border-radius:9px;" />
            <span style="font-size:26px;font-weight:900;">Keeps Scanner</span>
          </div>
          <span style="background:rgba(16,185,129,0.9);color:#022C22;font-size:14px;font-weight:900;padding:5px 12px;border-radius:12px;">AI ACTIVE</span>
        </div>
      </div>
      <div style="flex:1;background:#111827;padding:24px;display:flex;flex-direction:column;align-items:center;justify-content:center;position:relative;">
        <div style="width:360px;background:#FFFFFF;border-radius:18px;padding:24px;color:#0F172A;box-shadow:0 20px 50px rgba(0,0,0,0.5);position:relative;border:3px solid #38BDF8;">
          <div style="position:absolute;left:-10px;right:-10px;top:175px;height:5px;background:#10B981;box-shadow:0 0 20px 6px rgba(16,185,129,0.75);border-radius:4px;"></div>
          <div style="text-align:center;border-bottom:2px dashed #CBD5E1;padding-bottom:12px;margin-bottom:14px;">
            <div style="font-size:24px;font-weight:900;letter-spacing:1px;">{store_name}</div>
            <div style="font-size:15px;color:#64748B;margin-top:2px;">Receipt Digitized</div>
          </div>
          <div style="font-size:18px;font-weight:800;display:flex;justify-content:space-between;margin-bottom:10px;">
            <span>{item_name[:20]}</span><span>{paid_price}</span>
          </div>
          <div style="font-size:16px;color:#64748B;display:flex;justify-content:space-between;margin-bottom:14px;">
            <span>Return Window</span><span>{return_window}</span>
          </div>
          <div style="border-top:2px dashed #CBD5E1;padding-top:12px;font-size:21px;font-weight:900;display:flex;justify-content:space-between;">
            <span>TOTAL</span><span>{paid_price}</span>
          </div>
          <div style="margin-top:16px;background:#ECFDF5;border:1.5px solid #10B981;border-radius:12px;padding:10px 12px;text-align:center;font-size:16px;font-weight:800;color:#047857;">
            ✓ Extracted in 1.8 seconds
          </div>
        </div>
        <div style="margin-top:30px;background:linear-gradient(90deg,#7C6FF9,#6355E8);color:#FFFFFF;font-size:22px;font-weight:900;padding:16px 40px;border-radius:36px;box-shadow:0 10px 28px rgba(124,111,249,0.5);">
          📷 Receipt Saved to Vault
        </div>
      </div>
    </div>
    <div style="flex:1;display:flex;flex-direction:column;gap:24px;">
      <div style="background:rgba(255,255,255,0.08);border:1.5px solid rgba(56,189,248,0.5);border-radius:28px;padding:26px 28px;">
        <div style="font-size:17px;font-weight:800;color:#38BDF8;letter-spacing:1px;">EXTRACTED #1</div>
        <div style="font-size:28px;font-weight:900;color:#FFFFFF;margin-top:6px;">Store, Item &amp; Price</div>
        <div style="font-size:21px;font-weight:500;color:#CBD5E1;margin-top:6px;line-height:1.35;">Saves a crisp digital copy before paper ink fades.</div>
      </div>
      <div style="background:rgba(255,255,255,0.08);border:1.5px solid rgba(245,158,11,0.5);border-radius:28px;padding:26px 28px;">
        <div style="font-size:17px;font-weight:800;color:#FBBF24;letter-spacing:1px;">EXTRACTED #2</div>
        <div style="font-size:28px;font-weight:900;color:#FFFFFF;margin-top:6px;">Return Deadline</div>
        <div style="font-size:21px;font-weight:500;color:#CBD5E1;margin-top:6px;line-height:1.35;">Automatically sets your 14-day or 30-day countdown.</div>
      </div>
      <div style="background:rgba(255,255,255,0.08);border:1.5px solid rgba(16,185,129,0.5);border-radius:28px;padding:26px 28px;">
        <div style="font-size:17px;font-weight:800;color:#34D399;letter-spacing:1px;">EXTRACTED #3</div>
        <div style="font-size:28px;font-weight:900;color:#FFFFFF;margin-top:6px;">Warranty Vault</div>
        <div style="font-size:21px;font-weight:500;color:#CBD5E1;margin-top:6px;line-height:1.35;">Locked safely on your phone — zero bank login needed.</div>
      </div>
    </div>
  </div>
  {subtitle_pill(scene_lines[1])}
</div>"""

    s3_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 42%, #311B6E 0%, #150B36 55%, #090517 100%);display:flex;flex-direction:column;align-items:center;padding:110px 70px 210px 70px;position:relative;">
  <div style="position:absolute;top:520px;width:850px;height:850px;background:radial-gradient(circle, rgba(16,185,129,0.22) 0%, transparent 70%);z-index:0;"></div>
  {brand_header(3, "STEP 2 • AUTO TRACKING")}
  <div style="position:relative;z-index:2;width:940px;text-align:center;">
    <h1 style="font-size:66px;font-weight:900;color:#FFFFFF;line-height:1.08;letter-spacing:-1.2px;">
      Keeps Watches Prices <span style="color:#34D399;">While You Sleep.</span>
    </h1>
    <p style="font-size:28px;font-weight:500;color:#CBD5E1;margin-top:14px;">
      One clean dashboard for all your receipts, return dates, and price checks.
    </p>
  </div>
  <div style="position:relative;z-index:2;margin-top:34px;width:620px;height:985px;background:#F8FAFC;border-radius:60px;border:13px solid #1E1B2E;box-shadow:0 34px 90px rgba(0,0,0,0.65), 0 0 0 3px rgba(167,139,250,0.38);overflow:hidden;display:flex;flex-direction:column;">
    <div style="background:linear-gradient(135deg, #7C6FF9 0%, #6355E8 100%);padding:18px 26px 20px 26px;color:#FFFFFF;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <span style="font-size:20px;font-weight:700;">11:21</span>
        <div style="width:140px;height:32px;background:#09090B;border-radius:18px;"></div>
        <span style="font-size:18px;font-weight:700;">5G 100%</span>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div style="display:flex;align-items:center;gap:12px;">
          <img src="{app_icon_b64}" style="width:44px;height:44px;border-radius:12px;" />
          <div>
            <div style="font-size:32px;font-weight:900;line-height:1;">Keeps</div>
            <div style="font-size:17px;opacity:0.92;margin-top:2px;">Dashboard • Local &amp; Private</div>
          </div>
        </div>
        <span style="background:rgba(255,255,255,0.22);font-size:15px;font-weight:800;padding:7px 14px;border-radius:14px;">🟢 WATCHING</span>
      </div>
    </div>
    <div style="margin:18px 22px 0 22px;background:#0F172A;border-radius:22px;padding:16px 20px;display:flex;align-items:center;justify-content:space-between;">
      <div style="display:flex;align-items:center;gap:12px;">
        <span style="font-size:24px;">⚡</span>
        <div>
          <div style="font-size:19px;font-weight:800;color:#34D399;">24/7 Auto Price &amp; Return Watch</div>
          <div style="font-size:15px;font-weight:600;color:#94A3B8;">Monitoring 12 receipts across 5 stores</div>
        </div>
      </div>
    </div>
    <div style="padding:18px 22px;display:grid;grid-template-columns:1fr 1fr;gap:16px;">
      <div style="background:linear-gradient(135deg, #3B82F6 0%, #2563EB 100%);border-radius:26px;padding:22px;color:#FFFFFF;">
        <div style="font-size:24px;margin-bottom:10px;">🧾</div>
        <div style="font-size:50px;font-weight:900;line-height:1;">12</div>
        <div style="font-size:19px;font-weight:600;opacity:0.92;margin-top:6px;">Total Receipts</div>
      </div>
      <div style="background:linear-gradient(135deg, #10B981 0%, #059669 100%);border-radius:26px;padding:22px;color:#FFFFFF;">
        <div style="font-size:24px;margin-bottom:10px;">💵</div>
        <div style="font-size:48px;font-weight:900;line-height:1;">$486</div>
        <div style="font-size:19px;font-weight:600;opacity:0.92;margin-top:6px;">Returnable Value</div>
      </div>
      <div style="background:linear-gradient(135deg, #F59E0B 0%, #D97706 100%);border-radius:26px;padding:22px;color:#FFFFFF;">
        <div style="font-size:24px;margin-bottom:10px;">⏰</div>
        <div style="font-size:50px;font-weight:900;line-height:1;">2</div>
        <div style="font-size:19px;font-weight:600;opacity:0.92;margin-top:6px;">Expiring Soon</div>
      </div>
      <div style="background:linear-gradient(135deg, #8B5CF6 0%, #6D28D9 100%);border-radius:26px;padding:22px;color:#FFFFFF;">
        <div style="font-size:19px;font-weight:800;margin-bottom:10px;">📊 Active Stores</div>
        <div style="font-size:17px;font-weight:700;line-height:1.45;">
          • {store_name.title()} ({paid_price})<br/>
          • Target ($84)<br/>
          • Costco ($53)
        </div>
      </div>
    </div>
    <div style="margin:0 22px 16px 22px;background:#FFFFFF;border-radius:22px;padding:16px 20px;border:2px solid #C7D2FE;display:flex;justify-content:space-between;align-items:center;box-shadow:0 8px 20px rgba(15,23,42,0.06);">
      <div>
        <div style="font-size:20px;font-weight:900;color:#0F172A;">{item_name[:24]}</div>
        <div style="font-size:16px;font-weight:600;color:#4F46E5;">Return window: {return_window} • Watching</div>
      </div>
      <span style="background:#EEF2FF;color:#4338CA;font-size:16px;font-weight:900;padding:8px 14px;border-radius:12px;">ACTIVE</span>
    </div>
    <div style="margin-top:auto;background:linear-gradient(135deg, #7C6FF9 0%, #6355E8 100%);padding:16px 40px;display:flex;justify-content:space-between;color:#FFFFFF;font-size:18px;font-weight:800;">
      <span>🏠 Home</span>
      <span style="opacity:0.8;">🧾 Receipt</span>
      <span style="opacity:0.8;">📦 Items</span>
    </div>
  </div>
  {subtitle_pill(scene_lines[2])}
</div>"""

    s4_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 42%, #113B3B 0%, #140B33 55%, #090517 100%);display:flex;flex-direction:column;align-items:center;padding:110px 70px 210px 70px;position:relative;">
  <div style="position:absolute;top:460px;width:860px;height:740px;background:radial-gradient(circle, rgba(16,185,129,0.32) 0%, transparent 70%);z-index:0;"></div>
  {brand_header(4, "STEP 3 • INSTANT ALERT")}
  <div style="position:relative;z-index:2;width:940px;text-align:center;">
    <h1 style="font-size:66px;font-weight:900;color:#FFFFFF;line-height:1.08;letter-spacing:-1.2px;">
      {alert_title} <span style="color:#34D399;">{alert_highlight}</span>
    </h1>
    <p style="font-size:28px;font-weight:500;color:#CBD5E1;margin-top:14px;">
      {alert_subhead}
    </p>
  </div>
  <div style="position:relative;z-index:2;width:940px;margin-top:46px;background:rgba(255,255,255,0.97);border-radius:38px;padding:34px 36px;box-shadow:0 30px 80px rgba(0,0,0,0.6), 0 0 0 4px rgba(16,185,129,0.55);display:flex;align-items:center;gap:26px;">
    <img src="{app_icon_b64}" style="width:108px;height:108px;border-radius:26px;box-shadow:0 12px 28px rgba(124,111,249,0.45);flex-shrink:0;" />
    <div style="flex:1;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
        <span style="font-size:24px;font-weight:900;color:#4F46E5;">Keeps App • {notif_type}</span>
        <span style="font-size:20px;font-weight:700;color:#64748B;">just now</span>
      </div>
      <div style="font-size:30px;font-weight:900;color:#0F172A;line-height:1.18;">{notif_headline}</div>
      <div style="font-size:23px;font-weight:600;color:#475569;margin-top:6px;">{notif_body}</div>
    </div>
  </div>
  <div style="position:relative;z-index:2;width:940px;margin-top:34px;background:rgba(15,23,42,0.88);border:2.5px solid #10B981;border-radius:40px;padding:42px 46px;box-shadow:0 24px 70px rgba(0,0,0,0.55);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:26px;">
      <span style="font-size:25px;font-weight:800;color:#94A3B8;">KEEPS RECEIPT SUMMARY</span>
      <span style="background:#059669;color:#FFFFFF;font-size:22px;font-weight:900;padding:10px 22px;border-radius:20px;">{payoff_badge}</span>
    </div>
    <div style="display:flex;align-items:center;justify-content:space-between;gap:20px;margin-bottom:32px;">
      <div style="flex:1;background:rgba(255,255,255,0.06);border-radius:24px;padding:24px;text-align:center;">
        <div style="font-size:20px;font-weight:700;color:#94A3B8;">ORIGINAL PRICE</div>
        <div style="font-size:44px;font-weight:800;color:#CBD5E1;text-decoration:line-through;margin-top:6px;">{paid_price}</div>
      </div>
      <div style="font-size:40px;font-weight:900;color:#34D399;">→</div>
      <div style="flex:1;background:rgba(16,185,129,0.14);border:1.5px solid #10B981;border-radius:24px;padding:24px;text-align:center;">
        <div style="font-size:20px;font-weight:800;color:#6EE7B7;">PROTECTED VALUE</div>
        <div style="font-size:44px;font-weight:900;color:#FFFFFF;margin-top:6px;">{new_price}</div>
      </div>
    </div>
    <div style="width:100%;background:linear-gradient(90deg, #10B981 0%, #059669 100%);border-radius:28px;padding:28px;text-align:center;font-size:36px;font-weight:900;color:#FFFFFF;box-shadow:0 14px 34px rgba(16,185,129,0.35);">
      {payoff_banner}
    </div>
  </div>
  {subtitle_pill(scene_lines[3])}
</div>"""

    s5_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 42%, #2F1B6B 0%, #140B33 55%, #090517 100%);display:flex;flex-direction:column;align-items:center;padding:110px 70px 210px 70px;position:relative;">
  <div style="position:absolute;top:520px;width:850px;height:750px;background:radial-gradient(circle, rgba(124,111,249,0.28) 0%, transparent 70%);z-index:0;"></div>
  {brand_header(5, "WHY KEEPS")}
  <div style="position:relative;z-index:2;width:940px;text-align:center;">
    <h1 style="font-size:66px;font-weight:900;color:#FFFFFF;line-height:1.08;letter-spacing:-1.2px;">
      One Smart App for <span style="color:#A78BFA;">Every Store</span> You Shop At.
    </h1>
    <p style="font-size:28px;font-weight:500;color:#CBD5E1;margin-top:14px;">
      Everything you need to protect your purchases — in one private app.
    </p>
  </div>
  <div style="position:relative;z-index:2;width:940px;margin-top:42px;display:grid;grid-template-columns:1fr 1fr;gap:26px;">
    <div style="background:rgba(255,255,255,0.07);border:1.5px solid rgba(56,189,248,0.45);border-radius:34px;padding:36px 32px;">
      <div style="width:74px;height:74px;border-radius:22px;background:rgba(56,189,248,0.2);display:flex;align-items:center;justify-content:center;font-size:38px;margin-bottom:22px;">📷</div>
      <div style="font-size:31px;font-weight:900;color:#FFFFFF;line-height:1.15;">2-Second Receipt Vault</div>
      <div style="font-size:23px;font-weight:500;color:#CBD5E1;margin-top:12px;line-height:1.38;">Snap paper or digital receipts before thermal ink fades or gets lost.</div>
    </div>
    <div style="background:rgba(255,255,255,0.07);border:1.5px solid rgba(16,185,129,0.45);border-radius:34px;padding:36px 32px;">
      <div style="width:74px;height:74px;border-radius:22px;background:rgba(16,185,129,0.2);display:flex;align-items:center;justify-content:center;font-size:38px;margin-bottom:22px;">📉</div>
      <div style="font-size:31px;font-weight:900;color:#FFFFFF;line-height:1.15;">Auto Price-Drop Alerts</div>
      <div style="font-size:23px;font-weight:500;color:#CBD5E1;margin-top:12px;line-height:1.38;">Get pinged when an item drops in price so you can claim cash back.</div>
    </div>
    <div style="background:rgba(255,255,255,0.07);border:1.5px solid rgba(245,158,11,0.45);border-radius:34px;padding:36px 32px;">
      <div style="width:74px;height:74px;border-radius:22px;background:rgba(245,158,11,0.2);display:flex;align-items:center;justify-content:center;font-size:38px;margin-bottom:22px;">⏰</div>
      <div style="font-size:31px;font-weight:900;color:#FFFFFF;line-height:1.15;">Return Countdowns</div>
      <div style="font-size:23px;font-weight:500;color:#CBD5E1;margin-top:12px;line-height:1.38;">Automatic reminders before 14-day or 30-day return windows close.</div>
    </div>
    <div style="background:rgba(255,255,255,0.07);border:1.5px solid rgba(167,139,250,0.45);border-radius:34px;padding:36px 32px;">
      <div style="width:74px;height:74px;border-radius:22px;background:rgba(167,139,250,0.2);display:flex;align-items:center;justify-content:center;font-size:38px;margin-bottom:22px;">🔒</div>
      <div style="font-size:31px;font-weight:900;color:#FFFFFF;line-height:1.15;">Private — No Bank Login</div>
      <div style="font-size:23px;font-weight:500;color:#CBD5E1;margin-top:12px;line-height:1.38;">Never asks for your bank or credit card passwords. Just scan &amp; save.</div>
    </div>
  </div>
  <div style="position:relative;z-index:2;width:940px;margin-top:30px;background:rgba(255,255,255,0.06);border:1.5px solid rgba(255,255,255,0.16);border-radius:26px;padding:22px 32px;text-align:center;">
    <span style="font-size:24px;font-weight:800;color:#E2E8F0;">Works with ANY store receipt • Target • Best Buy • Costco • Amazon • Walmart &amp; more</span>
  </div>
  {subtitle_pill(scene_lines[4])}
</div>"""

    s6_html = f"""
<div style="width:1080px;height:1920px;background:radial-gradient(circle at 50% 38%, #3B1F82 0%, #190C3E 55%, #090517 100%);display:flex;flex-direction:column;align-items:center;padding:110px 70px 210px 70px;position:relative;">
  <div style="position:absolute;top:360px;width:780px;height:780px;background:radial-gradient(circle, rgba(139,92,246,0.38) 0%, transparent 70%);z-index:0;"></div>
  {brand_header(6, "GET KEEPS FREE")}
  <div style="position:relative;z-index:2;width:940px;text-align:center;margin-bottom:32px;">
    <h1 style="font-size:66px;font-weight:900;color:#FFFFFF;line-height:1.08;letter-spacing:-1.2px;">
      Download the <span style="color:#34D399;">Keeps App</span><br/>Free Today.
    </h1>
    <p style="font-size:27px;font-weight:500;color:#CBD5E1;margin-top:12px;">
      Available on Google Play &amp; Apple App Store • No Bank Login Needed
    </p>
  </div>
  <div style="position:relative;z-index:2;width:940px;background:rgba(255,255,255,0.08);border:2px solid rgba(167,139,250,0.45);border-radius:34px;padding:26px 34px;margin-bottom:24px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
      <span style="background:#7C6FF9;color:#FFFFFF;font-size:20px;font-weight:900;padding:7px 20px;border-radius:18px;">STEP 1 • SEARCH IN STORE</span>
      <span style="font-size:21px;font-weight:700;color:#CBD5E1;">Google Play &amp; App Store</span>
    </div>
    <div style="width:100%;background:#FFFFFF;border-radius:24px;padding:18px 26px;display:flex;align-items:center;justify-content:space-between;border:3px solid #38BDF8;">
      <div style="display:flex;align-items:center;gap:16px;">
        <span style="font-size:34px;">🔍</span>
        <span style="font-size:36px;font-weight:900;color:#0F172A;">Keeps Receipt Scanner</span>
      </div>
      <div style="background:#2563EB;color:#FFFFFF;font-size:22px;font-weight:800;padding:12px 26px;border-radius:16px;">Search</div>
    </div>
  </div>
  <div style="position:relative;z-index:2;width:940px;background:rgba(255,255,255,0.08);border:2px solid rgba(16,185,129,0.55);border-radius:34px;padding:26px 34px;margin-bottom:28px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
      <span style="background:#10B981;color:#022C22;font-size:20px;font-weight:900;padding:7px 20px;border-radius:18px;">STEP 2 • TAP INSTALL</span>
      <span style="font-size:21px;font-weight:800;color:#6EE7B7;">✓ Free to Start</span>
    </div>
    <div style="width:100%;background:#FFFFFF;border-radius:26px;padding:24px 28px;display:flex;align-items:center;gap:24px;">
      <img src="{app_icon_b64}" style="width:134px;height:134px;border-radius:30px;box-shadow:0 12px 26px rgba(124,111,249,0.45);flex-shrink:0;" />
      <div style="flex:1;">
        <div style="font-size:31px;font-weight:900;color:#0F172A;line-height:1.15;">Keeps: Receipt Scanner Tracker</div>
        <div style="font-size:21px;font-weight:700;color:#6366F1;margin-top:6px;">Receipt Vault • Return Alerts • Price Watch</div>
        <div style="font-size:20px;font-weight:700;color:#059669;margin-top:8px;">🔒 Local-First Privacy • No Bank Login</div>
      </div>
      <div style="display:flex;flex-direction:column;gap:12px;">
        <div style="background:#007AFF;color:#FFFFFF;font-size:24px;font-weight:900;padding:11px 30px;border-radius:24px;width:146px;text-align:center;">GET</div>
        <div style="background:#059669;color:#FFFFFF;font-size:22px;font-weight:900;padding:11px 24px;border-radius:24px;width:146px;text-align:center;">Install</div>
      </div>
    </div>
  </div>
  <div style="position:relative;z-index:2;display:flex;gap:24px;width:940px;margin-bottom:24px;">
    <div style="flex:1;background:#FFFFFF;border-radius:26px;padding:18px 26px;display:flex;align-items:center;gap:18px;">
      <div style="width:56px;height:56px;border-radius:15px;background:linear-gradient(135deg,#38BDF8,#2563EB);display:flex;align-items:center;justify-content:center;flex-shrink:0;">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="white"><path d="M5 3l14 9-14 9V3z"/></svg>
      </div>
      <div>
        <div style="font-size:16px;font-weight:800;color:#64748B;">GET IT ON</div>
        <div style="font-size:32px;font-weight:900;color:#0F172A;line-height:1.08;">Google Play</div>
      </div>
    </div>
    <div style="flex:1;background:#FFFFFF;border-radius:26px;padding:18px 26px;display:flex;align-items:center;gap:18px;">
      <div style="width:56px;height:56px;border-radius:15px;background:#7C6FF9;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
        <svg width="30" height="30" viewBox="0 0 24 24" fill="white"><path d="M18.71 19.5c-.83 1.24-1.71 2.45-3.05 2.47-1.34.03-1.77-.79-3.29-.79-1.53 0-2 .77-3.27.82-1.31.05-2.3-1.32-3.14-2.53C4.25 17 2.94 12.45 4.7 9.39c.87-1.52 2.43-2.48 4.12-2.51 1.28-.02 2.5.87 3.29.87.78 0 2.26-1.07 3.81-.91.65.03 2.47.26 3.64 1.98-.09.06-2.17 1.28-2.15 3.81.03 3.02 2.65 4.03 2.68 4.04-.03.07-.42 1.44-1.38 2.83M15.97 6.33c.64-.78 1.08-1.86.96-2.94-.93.04-2.06.62-2.72 1.4-.58.68-1.1 1.79-.96 2.84 1.04.08 2.08-.52 2.72-1.3z"/></svg>
      </div>
      <div>
        <div style="font-size:16px;font-weight:800;color:#64748B;">DOWNLOAD ON THE</div>
        <div style="font-size:32px;font-weight:900;color:#0F172A;line-height:1.08;">App Store</div>
      </div>
    </div>
  </div>
  {subtitle_pill(scene_lines[5])}
</div>"""

    work_dir = tempfile.mkdtemp(prefix="keeps_story_")
    try:
        card_htmls = [s1_html, s2_html, s3_html, s4_html, s5_html, s6_html]
        xfade_d = 0.35
        seg_mp4s: List[str] = []
        for idx, (chtml, dur) in enumerate(zip(card_htmls, seg_durations), start=1):
            png_path = os.path.join(work_dir, f"story_{idx}.png")
            _render_chrome_card_png(chtml, png_path, transparent=False)
            clip_dur = dur + (xfade_d if idx < len(card_htmls) else 0.4)
            frames = int(round(clip_dur * fps))
            out_seg = os.path.join(work_dir, f"seg_{idx}.mp4")
            vf = (
                f"scale=1200:2133:flags=bilinear,"
                f"zoompan=z='1+0.03*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={fps},"
                f"format=yuv420p"
            )
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    png_path,
                    "-vf",
                    vf,
                    "-t",
                    f"{clip_dur:.2f}",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "21",
                    out_seg,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            seg_mp4s.append(out_seg)

        xf_inputs: List[str] = []
        for sp in seg_mp4s:
            xf_inputs.extend(["-i", sp])
        xf_filters: List[str] = []
        offset = 0.0
        prev_label = "[0:v]"
        for i in range(1, len(seg_mp4s)):
            offset += seg_durations[i - 1]
            out_label = f"[v{i}]" if i < len(seg_mp4s) - 1 else "[vout]"
            xf_filters.append(f"{prev_label}[{i}:v]xfade=transition=fade:duration={xfade_d:.2f}:offset={offset:.2f}{out_label}")
            prev_label = out_label

        video_only = os.path.join(work_dir, "video_xfade.mp4")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                *xf_inputs,
                "-filter_complex",
                ";".join(xf_filters),
                "-map",
                "[vout]",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                video_only,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)
        bgm_path = _ensure_keeps_light_commercial_bgm()
        vo_path = download_url_to_temp(audio_url, suffix="_vo.mp3") if audio_url else None
        try:
            if vo_path and os.path.exists(vo_path):
                fade_start = max(0.0, total_dur - 1.5)
                cmd_final = [
                    "ffmpeg",
                    "-y",
                    "-i",
                    video_only,
                    "-i",
                    vo_path,
                    "-stream_loop",
                    "-1",
                    "-i",
                    bgm_path,
                    "-filter_complex",
                    f"[1:a]highpass=f=80,equalizer=f=2600:t=q:w=1.2:g=2.5,"
                    f"acompressor=threshold=-22dB:ratio=2.8:attack=5:release=65:makeup=4dB,"
                    f"alimiter=limit=0.96,apad=whole_dur={total_dur:.2f},asplit=2[vo_main][vo_sc];"
                    f"[2:a]highpass=f=110,lowpass=f=2200,equalizer=f=1400:t=q:w=1.0:g=-8,"
                    f"volume=0.055,afade=t=in:st=0:d=0.8,afade=t=out:st={fade_start:.2f}:d=1.50[bgm_pre];"
                    f"[bgm_pre][vo_sc]sidechaincompress=threshold=0.015:ratio=6:attack=10:release=250[bgm_ducked];"
                    f"[vo_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                    f"alimiter=limit=0.97[aout]",
                    "-map",
                    "0:v",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-t",
                    f"{total_dur:.2f}",
                    "-movflags",
                    "+faststart",
                    output_mp4_path,
                ]
            else:
                cmd_final = [
                    "ffmpeg",
                    "-y",
                    "-i",
                    video_only,
                    "-stream_loop",
                    "-1",
                    "-i",
                    bgm_path,
                    "-map",
                    "0:v",
                    "-map",
                    "1:a",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-t",
                    f"{total_dur:.2f}",
                    "-movflags",
                    "+faststart",
                    output_mp4_path,
                ]
            subprocess.run(cmd_final, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            if vo_path and os.path.exists(vo_path):
                try:
                    os.unlink(vo_path)
                except OSError:
                    pass
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    return {
        "width": W,
        "height": H,
        "frame_rate": fps,
        "duration": total_dur,
        "file_size": os.path.getsize(output_mp4_path),
        "render_time_seconds": round(time.time() - t0, 2),
    }


def _synthesize_word_timings(spoken_script: str, total_dur: float) -> List[Dict[str, Any]]:
    """Fallback even word timing distribution when ElevenLabs alignment is unavailable."""
    words = [w for w in str(spoken_script or "").split() if w.strip()]
    if not words:
        return []
    step = max(0.12, (total_dur - 0.15) / float(len(words)))
    timings: List[Dict[str, Any]] = []
    t_cur = 0.05
    for w in words:
        t_end = min(total_dur, t_cur + step * 0.92)
        timings.append({"word": w, "start": round(t_cur, 3), "end": round(t_end, 3)})
        t_cur += step
    return timings


def _group_caption_chunks(word_timings: List[Dict[str, Any]], words_per_chunk: int = 3) -> List[Dict[str, Any]]:
    """Group word timings into 3-word active-highlight caption chunks."""
    chunks: List[Dict[str, Any]] = []
    cleaned = [w for w in (word_timings or []) if str(w.get("word") or "").strip()]
    for idx in range(0, len(cleaned), words_per_chunk):
        group = cleaned[idx : idx + words_per_chunk]
        next_start = float(cleaned[idx + words_per_chunk]["start"]) if (idx + words_per_chunk) < len(cleaned) else None
        c_start = float(group[0].get("start") or 0.0)
        c_end = next_start if next_start is not None else float(group[-1].get("end") or (c_start + 0.6)) + 0.25
        chunks.append({"words": group, "start": c_start, "end": max(c_start + 0.15, c_end)})
    return chunks


def _draw_cyber_reel_overlay(
    W: int,
    strip_h: int,
    strip_y: int,
    hook_text: str,
    fix_badge: str,
    show_hook: bool,
    show_fix: bool,
    active_chunk: Optional[Dict[str, Any]],
    active_word_idx: int,
) -> bytes:
    """Render crisp RGBA overlay strip (hook banner + burned-in active-highlight captions)."""
    ov = Image.new("RGBA", (W, strip_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov, "RGBA")

    if show_hook and hook_text:
        font_alert = get_font("Inter", "700", 26)
        font_hook = get_font("InterDisplay", "900", 54)
        hook_lines = wrap_text_lines(hook_text.upper(), font_hook, W - 220)[:3]
        box_h = 84 + len(hook_lines) * 64 + 34
        top_y = 260 - strip_y
        draw.rounded_rectangle(
            [70, top_y, W - 70, top_y + box_h],
            radius=28,
            fill=(10, 15, 28, 224),
            outline=(239, 68, 68, 240),
            width=4,
        )
        alert_lbl = "SECURITY ALERT"
        ab = draw.textbbox((0, 0), alert_lbl, font=font_alert)
        alert_pill_w = (ab[2] - ab[0]) + 40
        draw.rounded_rectangle([104, top_y + 22, 104 + alert_pill_w, top_y + 64], radius=18, fill=(220, 38, 38, 245))
        draw.text((124, top_y + 28), alert_lbl, font=font_alert, fill=(255, 255, 255, 255))
        cur_y = top_y + 84
        for line in hook_lines:
            draw.text((104, cur_y), line, font=font_hook, fill=(255, 255, 255, 255))
            cur_y += 64

    if show_fix and fix_badge:
        font_fix_lbl = get_font("Inter", "800", 24)
        font_fix = get_font("InterDisplay", "800", 38)
        fix_lines = wrap_text_lines(fix_badge.upper(), font_fix, W - 200)[:2]
        box_h = 46 + len(fix_lines) * 46 + 24
        top_y = 270 - strip_y
        draw.rounded_rectangle(
            [70, top_y, W - 70, top_y + box_h],
            radius=24,
            fill=(6, 24, 32, 220),
            outline=(34, 211, 238, 235),
            width=3,
        )
        draw.text((102, top_y + 18), "ACTION TO TAKE", font=font_fix_lbl, fill=(34, 211, 238, 255))
        cur_y = top_y + 52
        for line in fix_lines:
            draw.text((102, cur_y), line, font=font_fix, fill=(248, 250, 252, 255))
            cur_y += 46

    if active_chunk and active_chunk.get("words"):
        font_cap = get_font("InterDisplay", "900", 58)
        words = active_chunk["words"]
        gap = 20
        word_boxes: List[Tuple[str, int, int, int]] = []
        total_w = 0
        max_h = 68
        for i, w_obj in enumerate(words):
            w_txt = str(w_obj.get("word") or "").strip().upper()
            bbox = draw.textbbox((0, 0), w_txt, font=font_cap)
            tw = max(12, bbox[2] - bbox[0])
            th = max(40, bbox[3] - bbox[1])
            max_h = max(max_h, th)
            word_boxes.append((w_txt, tw, th, i))
            total_w += tw + (gap if i < len(words) - 1 else 0)

        max_allowed = W - 180
        if total_w > max_allowed:
            font_cap = get_font("InterDisplay", "900", 46)
            word_boxes = []
            total_w = 0
            gap = 14
            for i, w_obj in enumerate(words):
                w_txt = str(w_obj.get("word") or "").strip().upper()
                bbox = draw.textbbox((0, 0), w_txt, font=font_cap)
                tw = max(10, bbox[2] - bbox[0])
                th = max(36, bbox[3] - bbox[1])
                word_boxes.append((w_txt, tw, th, i))
                total_w += tw + (gap if i < len(words) - 1 else 0)

        cap_center_x = 525
        cap_top = 1210 - strip_y
        pill_pad_x, pill_pad_y = 32, 22
        pill_left = max(44, cap_center_x - total_w // 2 - pill_pad_x)
        pill_right = min(W - 110, cap_center_x + total_w // 2 + pill_pad_x)
        draw.rounded_rectangle(
            [pill_left, cap_top, pill_right, cap_top + max_h + pill_pad_y * 2],
            radius=24,
            fill=(8, 12, 24, 210),
        )
        cur_x = (pill_left + pill_right - total_w) // 2
        text_y = cap_top + pill_pad_y - 6
        for w_txt, tw, _th, idx_w in word_boxes:
            is_active = idx_w == active_word_idx
            fill_col = (56, 189, 248, 255) if is_active else (248, 250, 252, 255)
            draw.text((cur_x + 3, text_y + 3), w_txt, font=font_cap, fill=(0, 0, 0, 220))
            draw.text((cur_x, text_y), w_txt, font=font_cap, fill=fill_col)
            cur_x += tw + gap

    return ov.tobytes()


def _render_cyber_single_reel_to_mp4(payload: Dict[str, Any], output_mp4_path: str) -> Dict[str, Any]:
    """
    Render a fast-paced 20-35s Cybersecurity Single-Threat Reel (1080x1920, 30fps):
      - Immediate 0.0s hook banner (no title cards, no dates)
      - Portrait Pexels B-roll cuts every ~4.5s (or dark grid background fallback)
      - Word-by-word active-highlight burned-in captions driven by ElevenLabs timestamps
    """
    import shutil

    t0 = time.time()
    W, H, fps = 1080, 1920, 30
    hook_text = str(payload.get("hookText") or "STOP DOING THIS ONLINE").strip()
    fix_badge = str(payload.get("fixBadge") or "").strip()
    spoken_script = str(payload.get("spokenScript") or "").strip()
    video_urls = [str(u).strip() for u in (payload.get("video_urls") or []) if str(u).strip()]
    audio_url = str(payload.get("audio_url") or "").strip()
    total_dur = max(1.0, float(payload.get("totalAudioDuration") or 28.0))

    work_dir = tempfile.mkdtemp(prefix="cyber_reel_")
    os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)
    try:
        vo_path = download_url_to_temp(audio_url, suffix=".mp3") if audio_url else None
        if vo_path and os.path.exists(vo_path):
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    vo_path,
                ],
                capture_output=True,
                text=True,
            )
            try:
                probed_dur = float((probe.stdout or "").strip())
                if probed_dur > 0.5:
                    total_dur = max(probed_dur + 0.15, total_dur if payload.get("totalAudioDuration") else probed_dur + 0.15)
            except ValueError:
                pass

        word_timings = payload.get("wordTimings") or []
        if not word_timings and spoken_script:
            word_timings = _synthesize_word_timings(spoken_script, total_dur)
        chunks = _group_caption_chunks(word_timings, words_per_chunk=3)

        # Download & normalize portrait B-roll segments (4.5s each)
        clip_paths: List[str] = []
        for idx, v_url in enumerate(video_urls[:4]):
            raw_v = download_url_to_temp(v_url, suffix=".mp4")
            if raw_v and os.path.exists(raw_v):
                clip_paths.append(raw_v)

        bg_mp4 = os.path.join(work_dir, "bg.mp4")
        if clip_paths:
            cut_dur = 4.5
            n_segments = max(1, int(math.ceil(total_dur / cut_dur)))
            seg_files: List[str] = []
            for s_idx in range(n_segments):
                src_clip = clip_paths[s_idx % len(clip_paths)]
                seg_out = os.path.join(work_dir, f"seg_{s_idx}.mp4")
                this_dur = min(cut_dur, max(0.5, total_dur - s_idx * cut_dur))
                cmd_seg = [
                    "ffmpeg",
                    "-y",
                    "-stream_loop",
                    "-1",
                    "-i",
                    src_clip,
                    "-t",
                    f"{this_dur:.3f}",
                    "-vf",
                    f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps},setsar=1,eq=brightness=-0.10:contrast=1.10",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "22",
                    "-pix_fmt",
                    "yuv420p",
                    seg_out,
                ]
                subprocess.run(cmd_seg, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                seg_files.append(seg_out)

            concat_txt = os.path.join(work_dir, "concat.txt")
            with open(concat_txt, "w", encoding="utf-8") as cf:
                for sf in seg_files:
                    cf.write(f"file '{sf}'\n")
            subprocess.run(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", bg_mp4],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for cp in clip_paths:
                try:
                    os.unlink(cp)
                except OSError:
                    pass
        else:
            bg_img = Image.new("RGB", (W, H), (10, 17, 32))
            draw_bg = ImageDraw.Draw(bg_img)
            for x in range(0, W, 60):
                draw_bg.line([(x, 0), (x, H)], fill=(18, 32, 56), width=1)
            for y in range(0, H, 60):
                draw_bg.line([(0, y), (W, y)], fill=(18, 32, 56), width=1)
            bg_png = os.path.join(work_dir, "fallback_bg.png")
            bg_img.save(bg_png)
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loop",
                    "1",
                    "-i",
                    bg_png,
                    "-t",
                    f"{total_dur:.3f}",
                    "-vf",
                    f"fps={fps},format=yuv420p",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "23",
                    bg_mp4,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        strip_y = 240
        strip_h = 1220
        ov_fps = 12
        n_ov_frames = max(1, int(math.ceil(total_dur * ov_fps)))
        hook_end = min(3.5, total_dur * 0.45) if total_dur > 4.0 else total_dur * 0.65
        fix_start = max(hook_end + 0.3, total_dur * 0.62)

        ffmpeg_cmd = [
            "ffmpeg",
            "-y",
            "-i",
            bg_mp4,
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{W}x{strip_h}",
            "-r",
            str(ov_fps),
            "-i",
            "-",
        ]
        if vo_path and os.path.exists(vo_path):
            fade_st = max(0.0, total_dur - 0.5)
            ffmpeg_cmd.extend(
                [
                    "-i",
                    vo_path,
                    "-filter_complex",
                    f"[0:v][1:v]overlay=0:{strip_y}:shortest=1[vout];"
                    f"[2:a]apad=whole_dur={total_dur:.3f},afade=t=out:st={fade_st:.3f}:d=0.5[aout]",
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                ]
            )
        else:
            ffmpeg_cmd.extend(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=44100",
                    "-filter_complex",
                    f"[0:v][1:v]overlay=0:{strip_y}:shortest=1[vout]",
                    "-map",
                    "[vout]",
                    "-map",
                    "2:a",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                ]
            )
        ffmpeg_cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                "-t",
                f"{total_dur:.3f}",
                "-movflags",
                "+faststart",
                output_mp4_path,
            ]
        )

        proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        cache_state: Optional[Tuple[bool, bool, int, int]] = None
        cached_bytes: bytes = b""
        try:
            for f_idx in range(n_ov_frames):
                t_cur = f_idx / float(ov_fps)
                show_hook = t_cur <= hook_end
                show_fix = bool(fix_badge) and (t_cur >= fix_start)

                c_idx = -1
                w_idx = -1
                cur_chunk = None
                for ci, ch in enumerate(chunks):
                    if ch["start"] <= t_cur <= ch["end"]:
                        c_idx = ci
                        cur_chunk = ch
                        words = ch["words"]
                        for wi, w_obj in enumerate(words):
                            if t_cur >= float(w_obj.get("start") or 0.0):
                                w_idx = wi
                        break

                state = (show_hook, show_fix, c_idx, w_idx)
                if state != cache_state:
                    cached_bytes = _draw_cyber_reel_overlay(
                        W,
                        strip_h,
                        strip_y,
                        hook_text,
                        fix_badge,
                        show_hook,
                        show_fix,
                        cur_chunk,
                        w_idx,
                    )
                    cache_state = state
                assert proc.stdin is not None
                proc.stdin.write(cached_bytes)
            assert proc.stdin is not None
            proc.stdin.close()
        except BrokenPipeError:
            pass
        stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed ({ret}): {stderr_out[-500:]}")
        if vo_path and os.path.exists(vo_path):
            try:
                os.unlink(vo_path)
            except OSError:
                pass
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    return {
        "width": W,
        "height": H,
        "frame_rate": fps,
        "duration": round(total_dur, 3),
        "file_size": os.path.getsize(output_mp4_path),
        "render_time_seconds": round(time.time() - t0, 2),
    }




