"""将终章空想树讨伐统计渲染为交错式深空星象主题长图。"""
from io import BytesIO
from pathlib import Path
from typing import Dict, Tuple
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
import base64
import math
import random

from .image_gen import _find_font
from .pillars import PillarProgress, PillarReport

# 使用超采样抗锯齿（SSAA）绘制圆弧、圆角矩形、星芒等矢量元素，最后以 LANCZOS 缩回目标分辨率。
SSAA = 3
S = SSAA

WIDTH = 1080
CARD_WIDTH = 690
CARD_HEIGHT = 158
CARD_GAP = 26
SIDE_MARGIN = 52
TOP_CARDS_Y = 396
FOOTER_HEIGHT = 106
HEIGHT = TOP_CARDS_Y + 8 * CARD_HEIGHT + 7 * CARD_GAP + FOOTER_HEIGHT

W = WIDTH * S
H = HEIGHT * S

GOLD = "#F0C85B"
GOLD_SOFT = "#D8B454"
INK_LIGHT = "#F2F6FC"
MUTED = "#8FA5C4"
MUTED_DIM = "#4B5D78"
CARD_ACTIVE = (14, 24, 44, 214)
CARD_IDLE = (11, 19, 34, 184)
SPINE_COLOR = (130, 165, 214, 72)


def _hex_to_rgb(color: str) -> Tuple[int, int, int]:
    value = color.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _hex_rgba(color: str, alpha: int) -> Tuple[int, int, int, int]:
    r, g, b = _hex_to_rgb(color)
    return (r, g, b, alpha)


def _lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    return (
        round(c1[0] + (c2[0] - c1[0]) * t),
        round(c1[1] + (c2[1] - c1[1]) * t),
        round(c1[2] + (c2[2] - c1[2]) * t),
    )


def _draw_four_point_star(
    draw: ImageDraw.ImageDraw, cx: float, cy: float, outer_r: float, inner_r: float, fill
) -> None:
    draw.polygon(
        (
            (cx, cy - outer_r),
            (cx + inner_r, cy - inner_r),
            (cx + outer_r, cy),
            (cx + inner_r, cy + inner_r),
            (cx, cy + outer_r),
            (cx - inner_r, cy + inner_r),
            (cx - outer_r, cy),
            (cx - inner_r, cy - inner_r),
        ),
        fill=fill,
    )


def _build_background(width: int, height: int, res_dir: str) -> Image.Image:
    """加载内置空想树星象背景图，叠加柔和暗幕、矢量星象与四角装饰线。"""
    bg_path = Path(res_dir) / "pillar_background.png"
    with Image.open(bg_path) as source:
        bg = ImageOps.fit(source.convert("RGBA"), (width, height), method=Image.Resampling.LANCZOS)

    # 垂直可读性暗幕：按 1×HEIGHT 1px 宽条带生成再拉伸，既平滑又高效
    scrim_strip = Image.new("RGBA", (1, HEIGHT), (0, 0, 0, 0))
    mid_y = HEIGHT * 0.5
    for y in range(HEIGHT):
        dist = abs(y - mid_y) / mid_y
        alpha = round(122 - 34 * dist)
        if y > HEIGHT - 140:
            # 页脚区域平滑压暗，避免树枝高光干扰小字阅读
            t = (y - (HEIGHT - 140)) / 140
            alpha = max(alpha, round(96 + 74 * t))
        scrim_strip.putpixel((0, y), (8, 14, 28, alpha))
    scrim = scrim_strip.resize((width, height), Image.Resampling.BILINEAR)
    bg = Image.alpha_composite(bg, scrim)

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 中段微弱星象仪同心圆环，串联上下背景中的星象元素
    for cx, cy, radii, tint in (
        (width // 2, int(height * 0.52), (255 * S, 365 * S, 480 * S), (240, 200, 91)),
    ):
        for idx, radius in enumerate(radii):
            draw.ellipse(
                (cx - radius, cy - radius, cx + radius, cy + radius),
                outline=(*tint, max(10, 24 - idx * 6)),
                width=S,
            )

    # 确定性细微星点分布
    rng = random.Random(20261226)
    for _ in range(95):
        sx = rng.randint(24, WIDTH - 24) * S
        sy = rng.randint(24, HEIGHT - 24) * S
        sr = rng.choice((1, 1, 1, 2)) * S
        alpha = rng.randint(32, 96)
        star_color = rng.choice(((220, 235, 255), (240, 215, 140), (170, 220, 250)))
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*star_color, alpha))

    # 外框四角细金 L 形折角与小星芒
    inset = 22 * S
    arm = 34 * S
    bracket_color = _hex_rgba(GOLD, 118)
    corners = (
        (inset, inset, 1, 1),
        (width - inset, inset, -1, 1),
        (inset, height - inset, 1, -1),
        (width - inset, height - inset, -1, -1),
    )
    for cx, cy, dx, dy in corners:
        draw.line((cx, cy, cx + dx * arm, cy), fill=bracket_color, width=2 * S)
        draw.line((cx, cy, cx, cy + dy * arm), fill=bracket_color, width=2 * S)
        _draw_four_point_star(draw, cx + dx * 6 * S, cy + dy * 6 * S, 4.5 * S, 1.3 * S, _hex_rgba(GOLD, 165))

    return Image.alpha_composite(bg, overlay)


def _load_class_icons(res_dir: str, report: PillarReport) -> Dict[int, Image.Image]:
    icons: Dict[int, Image.Image] = {}
    icon_dir = Path(res_dir) / "class_icons"
    target = 32 * S
    for item in report.pillars:
        cid = item.spec.class_id
        if cid in icons:
            continue
        with Image.open(icon_dir / f"class-{cid}.png") as source:
            icon = source.convert("RGBA")
            icon.thumbnail((target, target), Image.Resampling.LANCZOS)
            icons[cid] = icon
    return icons


def _load_enemy_faces(res_dir: str, report: PillarReport) -> Dict[str, Image.Image]:
    faces: Dict[str, Image.Image] = {}
    face_dir = Path(res_dir) / "pillar_faces"
    size = 84 * S
    # 在更高倍率上生成圆角遮罩再缩回 size，保证头像切角顺滑
    mask_scale = 2
    hi_size = size * mask_scale
    hi_mask = Image.new("L", (hi_size, hi_size), 0)
    ImageDraw.Draw(hi_mask).rounded_rectangle(
        (0, 0, hi_size - 1, hi_size - 1), radius=14 * S * mask_scale, fill=255
    )
    mask = hi_mask.resize((size, size), Image.Resampling.LANCZOS)
    for item in report.pillars:
        filename = item.spec.enemy_face
        if filename in faces:
            continue
        with Image.open(face_dir / filename) as source:
            portrait = source.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
            alpha = Image.eval(portrait.getchannel("A"), lambda a: a)
            combined_mask = Image.new("L", (size, size), 0)
            combined_mask.paste(alpha, (0, 0), mask)
            portrait.putalpha(combined_mask)
            faces[filename] = portrait
    return faces


def _draw_center_text(draw: ImageDraw.ImageDraw, text: str, cx: float, y: float, font: ImageFont.FreeTypeFont, fill) -> None:
    width = draw.textlength(text, font=font)
    draw.text((cx - width / 2, y), text, font=font, fill=fill)


def _draw_right_text(draw: ImageDraw.ImageDraw, text: str, rx: float, y: float, font: ImageFont.FreeTypeFont, fill) -> None:
    width = draw.textlength(text, font=font)
    draw.text((rx - width, y), text, font=font, fill=fill)


def _draw_header(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    report: PillarReport,
    fonts: Dict[int, ImageFont.FreeTypeFont],
) -> None:
    # 顶部金色渐变饰条
    accent_strip = Image.new("RGBA", (WIDTH, 1), (0, 0, 0, 0))
    for x in range(WIDTH):
        t = x / max(1, WIDTH - 1)
        if t < 0.5:
            rgb = _lerp_color(_hex_to_rgb("#66C7E8"), _hex_to_rgb(GOLD), t * 2)
        else:
            rgb = _lerp_color(_hex_to_rgb(GOLD), _hex_to_rgb("#D188FF"), (t - 0.5) * 2)
        accent_strip.putpixel((x, 0), (*rgb, 240))
    accent_bar = accent_strip.resize((W, 6 * S), Image.Resampling.BILINEAR)
    canvas.alpha_composite(accent_bar, (0, 0))

    # 标题区
    draw.text((SIDE_MARGIN * S, 46 * S), "FGO  ·  SECOND PART FINAL CHAPTER  ·  RAID RECORD", font=fonts[16], fill="#7CCBE8")
    draw.text((SIDE_MARGIN * S, 78 * S), "终章空想树讨伐统计", font=fonts[50], fill=INK_LIGHT)
    # 模拟轻微加粗，提升标题分量感
    draw.text(((SIDE_MARGIN + 1) * S, 78 * S), "终章空想树讨伐统计", font=fonts[50], fill=INK_LIGHT)

    captured = report.captured_at[:16].replace("T", " ")
    draw.text((SIDE_MARGIN * S, 150 * S), f"{report.name}  ·  ID {report.friend_code}", font=fonts[22], fill="#CBD8EA")
    snap_text = f"快照  {captured}  UTC+8"
    snap_w = int(round(draw.textlength(snap_text, font=fonts[18])))
    draw.rounded_rectangle(
        ((WIDTH - SIDE_MARGIN) * S - snap_w - 18 * S, 148 * S, (WIDTH - SIDE_MARGIN + 2) * S, 179 * S),
        radius=9 * S,
        fill=(10, 16, 30, 155),
    )
    _draw_right_text(draw, snap_text, (WIDTH - SIDE_MARGIN - 8) * S, 153 * S, fonts[18], "#C8D6EA")

    # 三栏磨砂玻璃总览卡片
    box_left = SIDE_MARGIN * S
    box_right = (WIDTH - SIDE_MARGIN) * S
    box_top = 202 * S
    box_bottom = 336 * S
    draw.rounded_rectangle(
        (box_left, box_top, box_right, box_bottom),
        radius=20 * S,
        fill=(14, 24, 44, 206),
        outline=(118, 154, 204, 88),
        width=2 * S,
    )

    # 总览卡片四角金色短刻度线
    tick = 14 * S
    tick_color = _hex_rgba(GOLD, 165)
    for tx, ty, dx, dy in (
        (box_left + 14 * S, box_top + 14 * S, 1, 1),
        (box_right - 14 * S, box_top + 14 * S, -1, 1),
        (box_left + 14 * S, box_bottom - 14 * S, 1, -1),
        (box_right - 14 * S, box_bottom - 14 * S, -1, -1),
    ):
        draw.line((tx, ty, tx + dx * tick, ty), fill=tick_color, width=2 * S)
        draw.line((tx, ty, tx, ty + dy * tick), fill=tick_color, width=2 * S)

    inner_w = (WIDTH - 2 * SIDE_MARGIN) * S
    col_w = inner_w / 3
    for idx in (1, 2):
        lx = round(SIDE_MARGIN * S + col_w * idx)
        draw.line((lx, box_top + 26 * S, lx, box_bottom - 26 * S), fill=(118, 154, 204, 62), width=S)

    c1 = round(SIDE_MARGIN * S + col_w * 0.5)
    c2 = round(SIDE_MARGIN * S + col_w * 1.5)
    c3 = round(SIDE_MARGIN * S + col_w * 2.5)

    _draw_center_text(draw, "总讨伐次数", c1, box_top + 20 * S, fonts[18], MUTED)
    _draw_center_text(draw, f"{report.total_clears:,}", c1, box_top + 52 * S, fonts[46], GOLD)

    _draw_center_text(draw, "参战柱数", c2, box_top + 20 * S, fonts[18], MUTED)
    _draw_center_text(draw, f"{report.active_pillars} / 8", c2, box_top + 54 * S, fonts[42], INK_LIGHT)

    _draw_center_text(draw, "最高单柱", c3, box_top + 20 * S, fonts[18], MUTED)
    if report.max_clears > 0:
        top_pillar = max(report.pillars, key=lambda p: (p.clears, -p.spec.index))
        _draw_center_text(draw, top_pillar.spec.name, c3, box_top + 56 * S, fonts[26], INK_LIGHT)
        _draw_center_text(draw, f"{top_pillar.clears:,} 次", c3, box_top + 92 * S, fonts[21], GOLD_SOFT)
    else:
        _draw_center_text(draw, "—", c3, box_top + 56 * S, fonts[42], MUTED_DIM)

    # 顶部与主体卡片区之间的分隔线（两侧渐隐细线 + 四角星）
    label = "LOSTBELT FANTASY TREES"
    label_font = fonts[15]
    label_w = draw.textlength(label, font=label_font)
    label_y = 356 * S
    _draw_center_text(draw, label, W // 2, label_y, label_font, (170, 192, 224, 195))
    star_cy = label_y + 9 * S
    left_star_x = W // 2 - label_w / 2 - 22 * S
    right_star_x = W // 2 + label_w / 2 + 22 * S
    for star_cx in (left_star_x, right_star_x):
        _draw_four_point_star(draw, star_cx, star_cy, 7 * S, 2 * S, _hex_rgba(GOLD, 195))

    # 渐隐水平引导线
    rule_len = 190
    rule_layer = Image.new("RGBA", (W, 4 * S), (0, 0, 0, 0))
    rl_draw = ImageDraw.Draw(rule_layer)
    for step in range(rule_len):
        alpha = round(105 * (1 - step / rule_len))
        lx = round(left_star_x - (18 + step) * S)
        rx = round(right_star_x + (18 + step) * S)
        if lx >= SIDE_MARGIN * S:
            rl_draw.rectangle((lx - S + 1, S, lx, 2 * S), fill=_hex_rgba(GOLD, alpha))
        if rx <= (WIDTH - SIDE_MARGIN) * S:
            rl_draw.rectangle((rx, S, rx + S - 1, 2 * S), fill=_hex_rgba(GOLD, alpha))
    canvas.alpha_composite(rule_layer, (0, int(star_cy) - S))


def _draw_opposite_badge(
    draw: ImageDraw.ImageDraw,
    item: PillarProgress,
    is_left: bool,
    cy: int,
    fonts: Dict[int, ImageFont.FreeTypeFont],
) -> None:
    """在对侧空白区域绘制异闻带星图圆章、编号水印与特异点代号。"""
    active = item.clears > 0
    num_text = f"{item.spec.index:02d}"
    lb_text = item.spec.lostbelt
    accent_dim = _hex_rgba(item.spec.accent, 185 if active else 82)
    num_color = (232, 240, 252, 86 if active else 38)
    orbit_r = 54 * S

    if is_left:
        # 卡片在左，星图章在右
        cx = 899 * S
        conn_start = (SIDE_MARGIN + CARD_WIDTH) * S
        conn_end = cx - orbit_r - 12 * S
        outer_dir = 1
    else:
        # 卡片在右，星图章在左
        cx = 181 * S
        conn_start = (WIDTH - SIDE_MARGIN - CARD_WIDTH) * S
        conn_end = cx + orbit_r + 12 * S
        outer_dir = -1

    # 连接线与端点小圆点
    line_color = _hex_rgba(item.spec.accent, 108 if active else 46)
    draw.line((conn_start, cy, conn_end, cy), fill=line_color, width=2 * S)
    dot_r = 4 * S
    draw.ellipse(
        (conn_end - dot_r, cy - dot_r, conn_end + dot_r, cy + dot_r),
        fill=_hex_rgba(item.spec.accent, 235 if active else 100),
    )

    # 轨道外环与细内环（半透明深色底盘确保编号在亮色树枝上依然清晰）
    ring_alpha = 118 if active else 56
    draw.ellipse(
        (cx - orbit_r, cy - orbit_r, cx + orbit_r, cy + orbit_r),
        fill=(10, 16, 30, 172),
        outline=_hex_rgba(item.spec.accent, ring_alpha),
        width=(2 if active else 1) * S,
    )
    draw.ellipse(
        (cx - orbit_r - 7 * S, cy - orbit_r - 7 * S, cx + orbit_r + 7 * S, cy + orbit_r + 7 * S),
        outline=_hex_rgba(GOLD if active else item.spec.accent, 42 if active else 20),
        width=S,
    )

    # 四方位星象刻度
    for angle in (0, 90, 180, 270):
        rad = math.radians(angle)
        x1, y1 = cx + math.cos(rad) * (orbit_r - 4 * S), cy + math.sin(rad) * (orbit_r - 4 * S)
        x2, y2 = cx + math.cos(rad) * (orbit_r + 4 * S), cy + math.sin(rad) * (orbit_r + 4 * S)
        draw.line((x1, y1, x2, y2), fill=_hex_rgba(item.spec.accent, 128 if active else 46), width=S)

    # 外缘星芒节点（活跃为实心四角星，未参战为空心小圆）
    marker_x = cx + outer_dir * orbit_r
    if active:
        _draw_four_point_star(draw, marker_x, cy, 7.5 * S, 2.2 * S, _hex_rgba(GOLD, 220))
    else:
        mr = 4 * S
        draw.ellipse(
            (marker_x - mr, cy - mr, marker_x + mr, cy + mr),
            fill=(10, 16, 30, 255),
            outline=_hex_rgba(item.spec.accent, 95),
            width=S,
        )

    _draw_center_text(draw, num_text, cx, cy - 35 * S, fonts[46], num_color)
    _draw_center_text(draw, lb_text, cx, cy + 16 * S, fonts[17], accent_dim)


def _draw_pillar_card(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    item: PillarProgress,
    is_left: bool,
    top_y: int,
    max_clears: int,
    total_clears: int,
    icon: Image.Image,
    face: Image.Image,
    fonts: Dict[int, ImageFont.FreeTypeFont],
) -> None:
    cw = CARD_WIDTH * S
    ch = CARD_HEIGHT * S
    x1 = SIDE_MARGIN * S if is_left else (WIDTH - SIDE_MARGIN - CARD_WIDTH) * S
    x2 = x1 + cw
    y1 = top_y
    y2 = top_y + ch

    is_top = max_clears > 0 and item.clears == max_clears
    active = item.clears > 0

    fill_color = CARD_ACTIVE if active else CARD_IDLE
    if is_top:
        border_color = _hex_rgba(GOLD, 198)
        border_width = 2 * S
    elif active:
        border_color = _hex_rgba(item.spec.accent, 132)
        border_width = 2 * S
    else:
        border_color = (96, 120, 155, 68)
        border_width = S

    # 轻微外投影增强层次感
    sp = 8 * S
    shadow = Image.new("RGBA", (cw + 2 * sp, ch + 2 * sp), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (sp, 10 * S, cw + sp, ch + 10 * S), radius=24 * S, fill=(2, 6, 14, 124)
    )
    canvas.alpha_composite(shadow, (x1 - sp, y1 - 4 * S))

    draw.rounded_rectangle((x1, y1, x2, y2), radius=22 * S, fill=fill_color, outline=border_color, width=border_width)

    # 外侧强调竖条
    strip_alpha = 240 if active else 90
    if is_left:
        draw.rounded_rectangle((x1 + 3 * S, y1 + 18 * S, x1 + 9 * S, y2 - 18 * S), radius=3 * S, fill=_hex_rgba(item.spec.accent, strip_alpha))
    else:
        draw.rounded_rectangle((x2 - 9 * S, y1 + 18 * S, x2 - 3 * S, y2 - 18 * S), radius=3 * S, fill=_hex_rgba(item.spec.accent, strip_alpha))

    # 内部水平基准布局：左侧敌人缩略图+职阶角标 -> 名称/信息 -> 右侧大数字
    pad_l = x1 + (30 if is_left else 24) * S
    pad_r = x2 - (26 if is_left else 32) * S

    face_size = face.width
    bx = pad_l
    by = y1 + (ch - face_size - 10 * S) // 2

    # 活跃柱子头像背后叠加柔和径向光晕
    if active:
        glow_pad = 18 * S
        glow_size = face_size + glow_pad * 2
        glow = Image.new("RGBA", (glow_size, glow_size), (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle(
            (glow_pad - 2 * S, glow_pad - 2 * S, glow_size - glow_pad + 2 * S, glow_size - glow_pad + 2 * S),
            radius=18 * S,
            fill=_hex_rgba(GOLD if is_top else item.spec.accent, 118),
        )
        glow = glow.filter(ImageFilter.GaussianBlur(radius=10 * S))
        canvas.alpha_composite(glow, (bx - glow_pad, by - glow_pad))

    ring_alpha = 215 if active else 82
    frame_pad = 2 * S
    draw.rounded_rectangle(
        (bx - frame_pad, by - frame_pad, bx + face_size + frame_pad, by + face_size + frame_pad),
        radius=16 * S,
        fill=(12, 20, 36, 240),
        outline=_hex_rgba(GOLD if is_top else item.spec.accent, ring_alpha),
        width=2 * S,
    )
    if active:
        canvas.alpha_composite(face, (bx, by))
    else:
        faded_face = face.copy()
        faded_face.putalpha(faded_face.getchannel("A").point(lambda a: int(a * 0.42)))
        canvas.alpha_composite(faded_face, (bx, by))

    badge_d = 40 * S
    badge_x = bx + face_size - badge_d + 10 * S
    badge_y = by + face_size - badge_d + 8 * S
    draw.ellipse(
        (badge_x, badge_y, badge_x + badge_d, badge_y + badge_d),
        fill=(12, 20, 36, 248),
        outline=_hex_rgba(item.spec.accent, 215 if active else 88),
        width=2 * S,
    )
    ix = badge_x + (badge_d - icon.width) // 2
    iy = badge_y + (badge_d - icon.height) // 2
    if active:
        canvas.alpha_composite(icon, (ix, iy))
    else:
        faded = icon.copy()
        alpha_ch = faded.getchannel("A").point(lambda a: int(a * 0.48))
        faded.putalpha(alpha_ch)
        canvas.alpha_composite(faded, (ix, iy))

    # 右侧讨伐次数
    count_str = f"{item.clears:,}"
    count_font = fonts[46] if len(count_str) <= 5 else fonts[38]
    unit_font = fonts[20]
    unit_w = draw.textlength("次", font=unit_font)
    count_w = draw.textlength(count_str, font=count_font)
    count_color = GOLD if is_top else (INK_LIGHT if active else MUTED_DIM)
    unit_color = MUTED if active else MUTED_DIM

    count_y = y1 + (46 if len(count_str) <= 5 else 52) * S
    draw.text((pad_r - unit_w, count_y + (20 if len(count_str) <= 5 else 14) * S), "次", font=unit_font, fill=unit_color)
    draw.text((pad_r - unit_w - 8 * S - count_w, count_y), count_str, font=count_font, fill=count_color)

    if is_top:
        tag_text = "MOST"
        tag_font = fonts[14]
        tw = int(round(draw.textlength(tag_text, font=tag_font)))
        tx2 = int(pad_r)
        tx1 = tx2 - tw - 20 * S
        ty1 = int(y1 + 16 * S)
        ty2 = ty1 + 22 * S
        draw.rounded_rectangle(
            (tx1, ty1, tx2, ty2),
            radius=7 * S,
            fill=(62, 52, 28, 245),
            outline=_hex_rgba(GOLD, 215),
            width=S,
        )
        draw.text(((tx1 + tx2) / 2, (ty1 + ty2) / 2), tag_text, font=tag_font, fill=GOLD, anchor="mm")

    # 名称与元信息
    text_x = bx + face_size + 22 * S
    name_color = INK_LIGHT if active else "#8A9BB5"
    name_max_w = (pad_r - unit_w - count_w - 28 * S) - text_x
    name_font = fonts[30] if draw.textlength(item.spec.name, font=fonts[30]) <= name_max_w else fonts[25]
    draw.text((text_x, y1 + 26 * S), item.spec.name, font=name_font, fill=name_color)

    meta_text = f"{item.spec.subtitle} · {item.spec.class_label}"
    draw.text((text_x, y1 + 68 * S), meta_text, font=fonts[17], fill=MUTED if active else MUTED_DIM)

    # 难度明细 / 已决断徽章 / 占比百分比
    detail_y = y1 + 98 * S
    cur_x = text_x
    if item.finished:
        badge_label = "已决断"
        bw = int(round(draw.textlength(badge_label, font=fonts[14]))) + 18 * S
        by1 = int(detail_y)
        by2 = by1 + 24 * S
        draw.rounded_rectangle(
            (int(cur_x), by1, int(cur_x) + bw, by2),
            radius=7 * S,
            fill=(26, 66, 64, 235),
            outline=(92, 209, 174, 185),
            width=S,
        )
        draw.text((int(cur_x) + bw / 2, (by1 + by2) / 2), badge_label, font=fonts[14], fill="#83E5C8", anchor="mm")
        cur_x += bw + 10 * S

    if item.breakdown:
        breakdown_text = " · ".join(f"{tier} {num:,}" for tier, num in item.breakdown)
        draw.text((cur_x, detail_y + 2 * S), breakdown_text, font=fonts[16], fill="#B4C6DE")
    elif not item.finished:
        draw.text((cur_x, detail_y + 2 * S), "暂无讨伐记录", font=fonts[16], fill=MUTED_DIM)

    if active and total_clears > 0:
        share_text = f"占比 {item.clears / total_clears * 100:.1f}%"
        _draw_right_text(draw, share_text, pad_r, detail_y + 4 * S, fonts[15], _hex_rgba(item.spec.accent, 215))

    # 底部相对占比进度条
    bar_x1 = pad_l
    bar_x2 = pad_r
    bar_y1 = y2 - 19 * S
    bar_y2 = y2 - 13 * S
    draw.rounded_rectangle((bar_x1, bar_y1, bar_x2, bar_y2), radius=3 * S, fill=(44, 62, 92, 136))
    if active and max_clears > 0:
        ratio = item.clears / max_clears
        bar_end = max(bar_x1 + 10 * S, round(bar_x1 + (bar_x2 - bar_x1) * ratio))
        bar_color = GOLD if is_top else item.spec.accent
        draw.rounded_rectangle((bar_x1, bar_y1, bar_end, bar_y2), radius=3 * S, fill=_hex_rgba(bar_color, 232))


def render_pillar_report(report: PillarReport, res_dir: str) -> str:
    """绘制终章空想树讨伐统计长图，返回 base64 编码的 PNG 字符串。"""
    font_path = _find_font(res_dir)
    fonts = {
        size: ImageFont.truetype(font_path, size * S)
        for size in (14, 15, 16, 17, 18, 20, 21, 22, 25, 26, 30, 38, 42, 46, 50, 56)
    }
    icons = _load_class_icons(res_dir, report)
    faces = _load_enemy_faces(res_dir, report)

    canvas = _build_background(W, H, res_dir)
    draw = ImageDraw.Draw(canvas, "RGBA")

    _draw_header(canvas, draw, report, fonts)

    # 中轴时间线
    spine_x = W // 2
    first_cy = (TOP_CARDS_Y + CARD_HEIGHT // 2) * S
    last_cy = (TOP_CARDS_Y + 7 * (CARD_HEIGHT + CARD_GAP) + CARD_HEIGHT // 2) * S
    draw.line((spine_x, first_cy - 18 * S, spine_x, last_cy + 18 * S), fill=SPINE_COLOR, width=2 * S)

    for idx, item in enumerate(report.pillars):
        is_left = idx % 2 == 0
        top_y = (TOP_CARDS_Y + idx * (CARD_HEIGHT + CARD_GAP)) * S
        cy = top_y + (CARD_HEIGHT * S) // 2

        _draw_opposite_badge(draw, item, is_left, cy, fonts)
        _draw_pillar_card(
            canvas,
            draw,
            item,
            is_left,
            top_y,
            report.max_clears,
            report.total_clears,
            icons[item.spec.class_id],
            faces[item.spec.enemy_face],
            fonts,
        )

    # 页脚装饰分割线与菱形徽标
    divider_y = (TOP_CARDS_Y + 8 * CARD_HEIGHT + 7 * CARD_GAP + 20) * S
    half_line = 220 * S
    draw.line((W // 2 - half_line, divider_y, W // 2 - 14 * S, divider_y), fill=_hex_rgba(GOLD, 86), width=S)
    draw.line((W // 2 + 14 * S, divider_y, W // 2 + half_line, divider_y), fill=_hex_rgba(GOLD, 86), width=S)
    _draw_four_point_star(draw, W // 2, divider_y, 6 * S, 2 * S, _hex_rgba(GOLD, 165))

    footer_y = divider_y + 18 * S
    _draw_center_text(
        draw,
        "统计口径：终章空想树追忆战（ζ～α）userQuest 通关次数合计 · 不含一次性决断战",
        W // 2,
        footer_y,
        fonts[17],
        "#BCCBE0",
    )
    _draw_center_text(
        draw,
        "数据来源：FGO 国服 toplogin 快照  ·  关卡映射：Atlas Academy / Chaldea 口径",
        W // 2,
        footer_y + 28 * S,
        fonts[15],
        (168, 186, 214, 220),
    )

    final = canvas.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    output = BytesIO()
    final.save(output, format="PNG")
    return base64.b64encode(output.getvalue()).decode("ascii")
