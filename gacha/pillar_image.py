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

WIDTH = 1080
CARD_WIDTH = 690
CARD_HEIGHT = 158
CARD_GAP = 26
SIDE_MARGIN = 52
TOP_CARDS_Y = 396
FOOTER_HEIGHT = 106
HEIGHT = TOP_CARDS_Y + 8 * CARD_HEIGHT + 7 * CARD_GAP + FOOTER_HEIGHT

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

    # 垂直可读性暗幕：上下保留星象仪与晶簇树枝细节，中段与页脚文字区略深保证锐利可读
    scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scrim_draw = ImageDraw.Draw(scrim)
    mid_y = height * 0.5
    for y in range(height):
        dist = abs(y - mid_y) / mid_y
        alpha = round(122 - 34 * dist)
        if y > height - 140:
            # 页脚区域平滑压暗，避免树枝高光干扰小字阅读
            t = (y - (height - 140)) / 140
            alpha = max(alpha, round(96 + 74 * t))
        scrim_draw.line((0, y, width, y), fill=(8, 14, 28, alpha))
    bg = Image.alpha_composite(bg, scrim)

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 中段微弱星象仪同心圆环，串联上下背景中的星象元素
    for cx, cy, radii, tint in (
        (width // 2, int(height * 0.52), (255, 365, 480), (240, 200, 91)),
    ):
        for idx, radius in enumerate(radii):
            draw.ellipse(
                (cx - radius, cy - radius, cx + radius, cy + radius),
                outline=(*tint, max(10, 24 - idx * 6)),
                width=1,
            )

    # 确定性细微星点分布
    rng = random.Random(20261226)
    for _ in range(95):
        sx = rng.randint(24, width - 24)
        sy = rng.randint(24, height - 24)
        sr = rng.choice((1, 1, 1, 2))
        alpha = rng.randint(32, 96)
        star_color = rng.choice(((220, 235, 255), (240, 215, 140), (170, 220, 250)))
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*star_color, alpha))

    # 外框四角细金 L 形折角与小星芒
    inset = 22
    arm = 34
    bracket_color = _hex_rgba(GOLD, 118)
    corners = (
        (inset, inset, 1, 1),
        (width - inset, inset, -1, 1),
        (inset, height - inset, 1, -1),
        (width - inset, height - inset, -1, -1),
    )
    for cx, cy, dx, dy in corners:
        draw.line((cx, cy, cx + dx * arm, cy), fill=bracket_color, width=2)
        draw.line((cx, cy, cx, cy + dy * arm), fill=bracket_color, width=2)
        _draw_four_point_star(draw, cx + dx * 6, cy + dy * 6, 4.5, 1.3, _hex_rgba(GOLD, 165))

    return Image.alpha_composite(bg, overlay)


def _load_class_icons(res_dir: str, report: PillarReport) -> Dict[int, Image.Image]:
    icons: Dict[int, Image.Image] = {}
    icon_dir = Path(res_dir) / "class_icons"
    for item in report.pillars:
        cid = item.spec.class_id
        if cid in icons:
            continue
        with Image.open(icon_dir / f"class-{cid}.png") as source:
            icon = source.convert("RGBA")
            icon.thumbnail((32, 32), Image.Resampling.LANCZOS)
            icons[cid] = icon
    return icons


def _load_enemy_faces(res_dir: str, report: PillarReport) -> Dict[str, Image.Image]:
    faces: Dict[str, Image.Image] = {}
    face_dir = Path(res_dir) / "pillar_faces"
    size = 84
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=14, fill=255)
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


def _draw_center_text(draw: ImageDraw.ImageDraw, text: str, cx: int, y: int, font: ImageFont.FreeTypeFont, fill) -> None:
    width = draw.textlength(text, font=font)
    draw.text((cx - width / 2, y), text, font=font, fill=fill)


def _draw_right_text(draw: ImageDraw.ImageDraw, text: str, rx: int, y: int, font: ImageFont.FreeTypeFont, fill) -> None:
    width = draw.textlength(text, font=font)
    draw.text((rx - width, y), text, font=font, fill=fill)


def _draw_header(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    report: PillarReport,
    fonts: Dict[int, ImageFont.FreeTypeFont],
) -> None:
    # 顶部金色渐变饰条
    accent_bar = Image.new("RGBA", (WIDTH, 6), (0, 0, 0, 0))
    ab_draw = ImageDraw.Draw(accent_bar)
    for x in range(WIDTH):
        t = x / max(1, WIDTH - 1)
        if t < 0.5:
            rgb = _lerp_color(_hex_to_rgb("#66C7E8"), _hex_to_rgb(GOLD), t * 2)
        else:
            rgb = _lerp_color(_hex_to_rgb(GOLD), _hex_to_rgb("#D188FF"), (t - 0.5) * 2)
        ab_draw.line((x, 0, x, 5), fill=(*rgb, 240))
    canvas.alpha_composite(accent_bar, (0, 0))

    # 标题区
    draw.text((SIDE_MARGIN, 46), "FGO  ·  SECOND PART FINAL CHAPTER  ·  RAID RECORD", font=fonts[16], fill="#7CCBE8")
    draw.text((SIDE_MARGIN, 78), "终章空想树讨伐统计", font=fonts[50], fill=INK_LIGHT)
    # 模拟轻微加粗，提升标题分量感
    draw.text((SIDE_MARGIN + 1, 78), "终章空想树讨伐统计", font=fonts[50], fill=INK_LIGHT)

    captured = report.captured_at[:16].replace("T", " ")
    draw.text((SIDE_MARGIN, 150), f"{report.name}  ·  ID {report.friend_code}", font=fonts[22], fill="#CBD8EA")
    snap_text = f"快照  {captured}  UTC+8"
    snap_w = int(round(draw.textlength(snap_text, font=fonts[18])))
    draw.rounded_rectangle(
        (WIDTH - SIDE_MARGIN - snap_w - 18, 148, WIDTH - SIDE_MARGIN + 2, 179),
        radius=9,
        fill=(10, 16, 30, 155),
    )
    _draw_right_text(draw, snap_text, WIDTH - SIDE_MARGIN - 8, 153, fonts[18], "#C8D6EA")

    # 三栏磨砂玻璃总览卡片
    box_left = SIDE_MARGIN
    box_right = WIDTH - SIDE_MARGIN
    box_top = 202
    box_bottom = 336
    draw.rounded_rectangle(
        (box_left, box_top, box_right, box_bottom),
        radius=20,
        fill=(14, 24, 44, 206),
        outline=(118, 154, 204, 88),
        width=2,
    )

    # 总览卡片四角金色短刻度线
    tick = 14
    tick_color = _hex_rgba(GOLD, 165)
    for tx, ty, dx, dy in (
        (box_left + 14, box_top + 14, 1, 1),
        (box_right - 14, box_top + 14, -1, 1),
        (box_left + 14, box_bottom - 14, 1, -1),
        (box_right - 14, box_bottom - 14, -1, -1),
    ):
        draw.line((tx, ty, tx + dx * tick, ty), fill=tick_color, width=2)
        draw.line((tx, ty, tx, ty + dy * tick), fill=tick_color, width=2)

    inner_w = WIDTH - 2 * SIDE_MARGIN
    col_w = inner_w / 3
    for idx in (1, 2):
        lx = round(SIDE_MARGIN + col_w * idx)
        draw.line((lx, box_top + 26, lx, box_bottom - 26), fill=(118, 154, 204, 62), width=1)

    c1 = round(SIDE_MARGIN + col_w * 0.5)
    c2 = round(SIDE_MARGIN + col_w * 1.5)
    c3 = round(SIDE_MARGIN + col_w * 2.5)

    _draw_center_text(draw, "总讨伐次数", c1, box_top + 20, fonts[18], MUTED)
    _draw_center_text(draw, f"{report.total_clears:,}", c1, box_top + 52, fonts[46], GOLD)

    _draw_center_text(draw, "参战柱数", c2, box_top + 20, fonts[18], MUTED)
    _draw_center_text(draw, f"{report.active_pillars} / 8", c2, box_top + 54, fonts[42], INK_LIGHT)

    _draw_center_text(draw, "最高单柱", c3, box_top + 20, fonts[18], MUTED)
    if report.max_clears > 0:
        top_pillar = max(report.pillars, key=lambda p: (p.clears, -p.spec.index))
        _draw_center_text(draw, top_pillar.spec.name, c3, box_top + 56, fonts[26], INK_LIGHT)
        _draw_center_text(draw, f"{top_pillar.clears:,} 次", c3, box_top + 92, fonts[21], GOLD_SOFT)
    else:
        _draw_center_text(draw, "—", c3, box_top + 56, fonts[42], MUTED_DIM)

    # 顶部与主体卡片区之间的分隔线（两侧渐隐细线 + 四角星）
    label = "LOSTBELT FANTASY TREES"
    label_font = fonts[15]
    label_w = draw.textlength(label, font=label_font)
    label_y = 356
    _draw_center_text(draw, label, WIDTH // 2, label_y, label_font, (170, 192, 224, 195))
    star_cy = label_y + 9
    left_star_x = WIDTH // 2 - label_w / 2 - 22
    right_star_x = WIDTH // 2 + label_w / 2 + 22
    for star_cx in (left_star_x, right_star_x):
        _draw_four_point_star(draw, star_cx, star_cy, 7, 2, _hex_rgba(GOLD, 195))

    # 渐隐水平引导线
    rule_len = 190
    rule_layer = Image.new("RGBA", (WIDTH, 4), (0, 0, 0, 0))
    rl_draw = ImageDraw.Draw(rule_layer)
    for step in range(rule_len):
        alpha = round(105 * (1 - step / rule_len))
        lx = round(left_star_x - 18 - step)
        rx = round(right_star_x + 18 + step)
        if lx >= SIDE_MARGIN:
            rl_draw.line((lx, 1, lx, 2), fill=_hex_rgba(GOLD, alpha))
        if rx <= WIDTH - SIDE_MARGIN:
            rl_draw.line((rx, 1, rx, 2), fill=_hex_rgba(GOLD, alpha))
    canvas.alpha_composite(rule_layer, (0, int(star_cy) - 1))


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
    orbit_r = 54

    if is_left:
        # 卡片在左，星图章在右
        cx = 899
        conn_start = SIDE_MARGIN + CARD_WIDTH
        conn_end = cx - orbit_r - 12
        outer_dir = 1
    else:
        # 卡片在右，星图章在左
        cx = 181
        conn_start = WIDTH - SIDE_MARGIN - CARD_WIDTH
        conn_end = cx + orbit_r + 12
        outer_dir = -1

    # 连接线与端点小圆点
    line_color = _hex_rgba(item.spec.accent, 108 if active else 46)
    draw.line((conn_start, cy, conn_end, cy), fill=line_color, width=2)
    dot_r = 4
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
        width=2 if active else 1,
    )
    draw.ellipse(
        (cx - orbit_r - 7, cy - orbit_r - 7, cx + orbit_r + 7, cy + orbit_r + 7),
        outline=_hex_rgba(GOLD if active else item.spec.accent, 42 if active else 20),
        width=1,
    )

    # 四方位星象刻度
    for angle in (0, 90, 180, 270):
        rad = math.radians(angle)
        x1, y1 = cx + math.cos(rad) * (orbit_r - 4), cy + math.sin(rad) * (orbit_r - 4)
        x2, y2 = cx + math.cos(rad) * (orbit_r + 4), cy + math.sin(rad) * (orbit_r + 4)
        draw.line((x1, y1, x2, y2), fill=_hex_rgba(item.spec.accent, 128 if active else 46), width=1)

    # 外缘星芒节点（活跃为实心四角星，未参战为空心小圆）
    marker_x = cx + outer_dir * orbit_r
    if active:
        _draw_four_point_star(draw, marker_x, cy, 7.5, 2.2, _hex_rgba(GOLD, 220))
    else:
        draw.ellipse(
            (marker_x - 4, cy - 4, marker_x + 4, cy + 4),
            fill=(10, 16, 30, 255),
            outline=_hex_rgba(item.spec.accent, 95),
            width=1,
        )

    _draw_center_text(draw, num_text, cx, cy - 35, fonts[46], num_color)
    _draw_center_text(draw, lb_text, cx, cy + 16, fonts[17], accent_dim)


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
    x1 = SIDE_MARGIN if is_left else WIDTH - SIDE_MARGIN - CARD_WIDTH
    x2 = x1 + CARD_WIDTH
    y1 = top_y
    y2 = top_y + CARD_HEIGHT

    is_top = max_clears > 0 and item.clears == max_clears
    active = item.clears > 0

    fill_color = CARD_ACTIVE if active else CARD_IDLE
    if is_top:
        border_color = _hex_rgba(GOLD, 198)
        border_width = 2
    elif active:
        border_color = _hex_rgba(item.spec.accent, 132)
        border_width = 2
    else:
        border_color = (96, 120, 155, 68)
        border_width = 1

    # 轻微外投影增强层次感
    shadow = Image.new("RGBA", (CARD_WIDTH + 16, CARD_HEIGHT + 16), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (8, 10, CARD_WIDTH + 8, CARD_HEIGHT + 10), radius=24, fill=(2, 6, 14, 124)
    )
    canvas.alpha_composite(shadow, (x1 - 8, y1 - 4))

    draw.rounded_rectangle((x1, y1, x2, y2), radius=22, fill=fill_color, outline=border_color, width=border_width)

    # 外侧强调竖条
    strip_alpha = 240 if active else 90
    if is_left:
        draw.rounded_rectangle((x1 + 3, y1 + 18, x1 + 9, y2 - 18), radius=3, fill=_hex_rgba(item.spec.accent, strip_alpha))
    else:
        draw.rounded_rectangle((x2 - 9, y1 + 18, x2 - 3, y2 - 18), radius=3, fill=_hex_rgba(item.spec.accent, strip_alpha))

    # 内部水平基准布局：左侧敌人缩略图+职阶角标 -> 名称/信息 -> 右侧大数字
    pad_l = x1 + (30 if is_left else 24)
    pad_r = x2 - (26 if is_left else 32)

    face_size = face.width
    bx = pad_l
    by = y1 + (CARD_HEIGHT - face_size - 10) // 2

    # 活跃柱子头像背后叠加柔和径向光晕
    if active:
        glow_pad = 18
        glow_size = face_size + glow_pad * 2
        glow = Image.new("RGBA", (glow_size, glow_size), (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle(
            (glow_pad - 2, glow_pad - 2, glow_size - glow_pad + 2, glow_size - glow_pad + 2),
            radius=18,
            fill=_hex_rgba(GOLD if is_top else item.spec.accent, 118),
        )
        glow = glow.filter(ImageFilter.GaussianBlur(radius=10))
        canvas.alpha_composite(glow, (bx - glow_pad, by - glow_pad))

    ring_alpha = 215 if active else 82
    frame_pad = 2
    draw.rounded_rectangle(
        (bx - frame_pad, by - frame_pad, bx + face_size + frame_pad, by + face_size + frame_pad),
        radius=16,
        fill=(12, 20, 36, 240),
        outline=_hex_rgba(GOLD if is_top else item.spec.accent, ring_alpha),
        width=2,
    )
    if active:
        canvas.alpha_composite(face, (bx, by))
    else:
        faded_face = face.copy()
        faded_face.putalpha(faded_face.getchannel("A").point(lambda a: int(a * 0.42)))
        canvas.alpha_composite(faded_face, (bx, by))

    badge_d = 40
    badge_x = bx + face_size - badge_d + 10
    badge_y = by + face_size - badge_d + 8
    draw.ellipse(
        (badge_x, badge_y, badge_x + badge_d, badge_y + badge_d),
        fill=(12, 20, 36, 248),
        outline=_hex_rgba(item.spec.accent, 215 if active else 88),
        width=2,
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

    count_y = y1 + (46 if len(count_str) <= 5 else 52)
    draw.text((pad_r - unit_w, count_y + 20 if len(count_str) <= 5 else count_y + 14), "次", font=unit_font, fill=unit_color)
    draw.text((pad_r - unit_w - 8 - count_w, count_y), count_str, font=count_font, fill=count_color)

    if is_top:
        tag_text = "MOST"
        tag_font = fonts[14]
        tw = int(round(draw.textlength(tag_text, font=tag_font)))
        tx2 = int(pad_r)
        tx1 = tx2 - tw - 20
        ty1 = int(y1 + 16)
        ty2 = ty1 + 22
        draw.rounded_rectangle(
            (tx1, ty1, tx2, ty2),
            radius=7,
            fill=(62, 52, 28, 245),
            outline=_hex_rgba(GOLD, 215),
            width=1,
        )
        draw.text(((tx1 + tx2) / 2, (ty1 + ty2) / 2), tag_text, font=tag_font, fill=GOLD, anchor="mm")

    # 名称与元信息
    text_x = bx + face_size + 22
    name_color = INK_LIGHT if active else "#8A9BB5"
    name_max_w = (pad_r - unit_w - count_w - 28) - text_x
    name_font = fonts[30] if draw.textlength(item.spec.name, font=fonts[30]) <= name_max_w else fonts[25]
    draw.text((text_x, y1 + 26), item.spec.name, font=name_font, fill=name_color)

    meta_text = f"{item.spec.subtitle} · {item.spec.class_label}"
    draw.text((text_x, y1 + 68), meta_text, font=fonts[17], fill=MUTED if active else MUTED_DIM)

    # 难度明细 / 已决断徽章 / 占比百分比
    detail_y = y1 + 98
    cur_x = text_x
    if item.finished:
        badge_label = "已决断"
        bw = int(round(draw.textlength(badge_label, font=fonts[14]))) + 18
        by1 = int(detail_y)
        by2 = by1 + 24
        draw.rounded_rectangle(
            (int(cur_x), by1, int(cur_x) + bw, by2),
            radius=7,
            fill=(26, 66, 64, 235),
            outline=(92, 209, 174, 185),
            width=1,
        )
        draw.text((int(cur_x) + bw / 2, (by1 + by2) / 2), badge_label, font=fonts[14], fill="#83E5C8", anchor="mm")
        cur_x += bw + 10

    if item.breakdown:
        breakdown_text = " · ".join(f"{tier} {num:,}" for tier, num in item.breakdown)
        draw.text((cur_x, detail_y + 2), breakdown_text, font=fonts[16], fill="#B4C6DE")
    elif not item.finished:
        draw.text((cur_x, detail_y + 2), "暂无讨伐记录", font=fonts[16], fill=MUTED_DIM)

    if active and total_clears > 0:
        share_text = f"占比 {item.clears / total_clears * 100:.1f}%"
        _draw_right_text(draw, share_text, pad_r, detail_y + 4, fonts[15], _hex_rgba(item.spec.accent, 215))

    # 底部相对占比进度条
    bar_x1 = pad_l
    bar_x2 = pad_r
    bar_y1 = y2 - 19
    bar_y2 = y2 - 13
    draw.rounded_rectangle((bar_x1, bar_y1, bar_x2, bar_y2), radius=3, fill=(44, 62, 92, 136))
    if active and max_clears > 0:
        ratio = item.clears / max_clears
        bar_end = max(bar_x1 + 10, round(bar_x1 + (bar_x2 - bar_x1) * ratio))
        bar_color = GOLD if is_top else item.spec.accent
        draw.rounded_rectangle((bar_x1, bar_y1, bar_end, bar_y2), radius=3, fill=_hex_rgba(bar_color, 232))


def render_pillar_report(report: PillarReport, res_dir: str) -> str:
    """绘制终章空想树讨伐统计长图，返回 base64 编码的 PNG 字符串。"""
    font_path = _find_font(res_dir)
    fonts = {
        size: ImageFont.truetype(font_path, size)
        for size in (14, 15, 16, 17, 18, 20, 21, 22, 25, 26, 30, 38, 42, 46, 50, 56)
    }
    icons = _load_class_icons(res_dir, report)
    faces = _load_enemy_faces(res_dir, report)

    canvas = _build_background(WIDTH, HEIGHT, res_dir)
    draw = ImageDraw.Draw(canvas, "RGBA")

    _draw_header(canvas, draw, report, fonts)

    # 中轴时间线
    spine_x = WIDTH // 2
    first_cy = TOP_CARDS_Y + CARD_HEIGHT // 2
    last_cy = TOP_CARDS_Y + 7 * (CARD_HEIGHT + CARD_GAP) + CARD_HEIGHT // 2
    draw.line((spine_x, first_cy - 18, spine_x, last_cy + 18), fill=SPINE_COLOR, width=2)

    for idx, item in enumerate(report.pillars):
        is_left = idx % 2 == 0
        top_y = TOP_CARDS_Y + idx * (CARD_HEIGHT + CARD_GAP)
        cy = top_y + CARD_HEIGHT // 2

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
    divider_y = TOP_CARDS_Y + 8 * CARD_HEIGHT + 7 * CARD_GAP + 20
    half_line = 220
    draw.line((WIDTH // 2 - half_line, divider_y, WIDTH // 2 - 14, divider_y), fill=_hex_rgba(GOLD, 86), width=1)
    draw.line((WIDTH // 2 + 14, divider_y, WIDTH // 2 + half_line, divider_y), fill=_hex_rgba(GOLD, 86), width=1)
    _draw_four_point_star(draw, WIDTH // 2, divider_y, 6, 2, _hex_rgba(GOLD, 165))

    footer_y = divider_y + 18
    _draw_center_text(
        draw,
        "统计口径：终章空想树追忆战（ζ～α）userQuest 通关次数合计 · 不含一次性决断战",
        WIDTH // 2,
        footer_y,
        fonts[17],
        "#BCCBE0",
    )
    _draw_center_text(
        draw,
        "数据来源：FGO 国服 toplogin 快照  ·  关卡映射：Atlas Academy / Chaldea 口径",
        WIDTH // 2,
        footer_y + 28,
        fonts[15],
        (168, 186, 214, 220),
    )

    output = BytesIO()
    canvas.convert("RGB").save(output, format="PNG")
    return base64.b64encode(output.getvalue()).decode("ascii")
