"""将冠位从者、冠位礼装及各职阶最高难度钻研战次数渲染为 3×3 统计海报。"""
from io import BytesIO
from pathlib import Path
from typing import Dict, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont, ImageOps
import base64
import random

from .box_image import GRAND_ICON_ALIASES, _grand_portrait, _np_icon
from .grand import GrandEquip, GrandReport, GrandSlotReport
from .image_gen import _find_font

# 使用 2x 超采样抗锯齿（SSAA）绘制圆角、边框和徽章，最后以 LANCZOS 缩回目标分辨率。
SSAA = 2
S = SSAA

WIDTH = 1440
SIDE_MARGIN = 44
COL_GAP = 22
ROW_GAP = 22
CARD_W = (WIDTH - 2 * SIDE_MARGIN - 2 * COL_GAP) // 3  # 436
CARD_H = 348
HEADER_H = 176
FOOTER_H = 82
HEIGHT = HEADER_H + 3 * CARD_H + 2 * ROW_GAP + FOOTER_H  # 1346

W = WIDTH * S
H = HEIGHT * S

GOLD = "#F0C85B"
GOLD_SOFT = "#D8B454"
CYAN = "#5EE2FF"
INK_LIGHT = "#F2F6FC"
MUTED = "#8FA5C4"
MUTED_DIM = "#5A6E8C"
CARD_BG = (12, 22, 42, 218)
CARD_IDLE_BG = (10, 17, 32, 190)
GLASS_BG = (8, 15, 29, 206)

SLOT_LABELS: Tuple[str, str, str] = ("常规", "羁绊", "奖励")


def _hex_to_rgb(color: str) -> Tuple[int, int, int]:
    value = color.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _hex_rgba(color: str, alpha: int) -> Tuple[int, int, int, int]:
    r, g, b = _hex_to_rgb(color)
    return (r, g, b, alpha)


def _draw_four_point_star(
    draw: ImageDraw.ImageDraw, cx: float, cy: float, outer_r: float, inner_r: float, fill,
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


def _draw_five_point_star(
    draw: ImageDraw.ImageDraw, cx: float, cy: float, outer_r: float, inner_r: float, fill,
) -> None:
    import math

    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        radius = outer_r if i % 2 == 0 else inner_r
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=fill)


def _truncate_text(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: float,
) -> str:
    if draw.textlength(text, font=font) <= max_width:
        return text
    ellipsis = "…"
    trimmed = text
    while trimmed and draw.textlength(trimmed + ellipsis, font=font) > max_width:
        trimmed = trimmed[:-1]
    return (trimmed + ellipsis) if trimmed else ellipsis


def _rounded_crop(image: Image.Image, size: Tuple[int, int], radius: int) -> Image.Image:
    fitted = ImageOps.contain(image.convert("RGBA"), size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    canvas.paste(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2), fitted)
    mask_hi = Image.new("L", (size[0] * 2, size[1] * 2), 0)
    ImageDraw.Draw(mask_hi).rounded_rectangle(
        (0, 0, mask_hi.width - 1, mask_hi.height - 1), radius=radius * 2, fill=255,
    )
    mask = mask_hi.resize(size, Image.Resampling.LANCZOS)
    alpha = canvas.getchannel("A")
    combined = Image.new("L", size, 0)
    combined.paste(alpha, mask=mask)
    canvas.putalpha(combined)
    return canvas


def _build_background(res_dir: str) -> Image.Image:
    bg_path = Path(res_dir) / "pillar_background.png"
    with Image.open(bg_path) as source:
        bg = ImageOps.fit(source.convert("RGBA"), (W, H), method=Image.Resampling.LANCZOS)

    scrim = Image.new("RGBA", (W, H), (8, 14, 28, 198))
    bg = Image.alpha_composite(bg, scrim)

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 居中星象同心圆装饰
    cx, cy = W // 2, H // 2
    for idx, radius in enumerate((380 * S, 540 * S, 700 * S)):
        draw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            outline=_hex_rgba(GOLD, max(12, 26 - idx * 6)),
            width=S,
        )

    # 确定性微星点
    rng = random.Random(20261227)
    for _ in range(110):
        sx = rng.randint(24, WIDTH - 24) * S
        sy = rng.randint(24, HEIGHT - 24) * S
        sr = rng.choice((1, 1, 2)) * S
        alpha = rng.randint(28, 86)
        tint = rng.choice(((210, 232, 255), (240, 212, 138), (156, 224, 255)))
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*tint, alpha))

    # 四角细金折角
    inset = 20 * S
    arm = 32 * S
    bracket_color = _hex_rgba(GOLD, 128)
    for bx, by, dx, dy in (
        (inset, inset, 1, 1),
        (W - inset, inset, -1, 1),
        (inset, H - inset, 1, -1),
        (W - inset, H - inset, -1, -1),
    ):
        draw.line((bx, by, bx + dx * arm, by), fill=bracket_color, width=2 * S)
        draw.line((bx, by, bx, by + dy * arm), fill=bracket_color, width=2 * S)
        _draw_four_point_star(draw, bx + dx * 6 * S, by + dy * 6 * S, 4 * S, 1.2 * S, _hex_rgba(GOLD, 175))

    return Image.alpha_composite(bg, overlay)


def _load_grand_badge(res_dir: str, class_id: int, cache: Dict[int, Image.Image]) -> Image.Image:
    resolved = GRAND_ICON_ALIASES.get(class_id, class_id)
    if resolved not in cache:
        with Image.open(Path(res_dir) / "box_grand" / f"class3_{10000 + resolved}.png") as source:
            cache[resolved] = source.convert("RGBA")
    return cache[resolved]


def _draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    color: Tuple[int, int, int, int],
    dash: int,
    width: int,
) -> None:
    x0, y0, x1, y1 = box
    step = dash * 2
    for x in range(x0, x1, step):
        draw.line((x, y0, min(x + dash, x1), y0), fill=color, width=width)
        draw.line((x, y1, min(x + dash, x1), y1), fill=color, width=width)
    for y in range(y0, y1, step):
        draw.line((x0, y, x0, min(y + dash, y1)), fill=color, width=width)
        draw.line((x1, y, x1, min(y + dash, y1)), fill=color, width=width)


def _draw_ce_slot(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    slot_w: int,
    ce_h: int,
    slot_idx: int,
    equip: Optional[GrandEquip],
    bond_skill_changed: bool,
    ce_art: Dict[int, Path],
    fonts: Dict[str, ImageFont.FreeTypeFont],
) -> None:
    label_font = fonts["tiny"]
    name_font = fonts["ce_name"]
    badge_font = fonts["badge"]

    # 顶部槽位标签
    label_text = SLOT_LABELS[slot_idx]
    label_color = CYAN if (slot_idx == 1 and bond_skill_changed) else MUTED
    draw.text((x + slot_w // 2, y + 6 * S), label_text, font=label_font, fill=label_color, anchor="mt")

    img_y = y + 24 * S
    if equip is None:
        _draw_dashed_rect(
            draw,
            (x + 2 * S, img_y, x + slot_w - 2 * S, img_y + ce_h),
            (108, 128, 158, 120),
            dash=6 * S,
            width=S,
        )
        draw.text(
            (x + slot_w // 2, img_y + ce_h // 2),
            "未装备",
            font=label_font,
            fill=MUTED_DIM,
            anchor="mm",
        )
        draw.text((x + slot_w // 2, img_y + ce_h + 16 * S), "—", font=name_font, fill=MUTED_DIM, anchor="mm")
        return

    ce_path = ce_art[equip.number]
    with Image.open(ce_path) as source:
        thumb = _rounded_crop(source, (slot_w, ce_h), radius=6 * S)
    canvas.alpha_composite(thumb, (x, img_y))
    # 礼装微亮边框
    draw.rounded_rectangle(
        (x, img_y, x + slot_w - 1, img_y + ce_h - 1),
        radius=6 * S,
        outline=(230, 200, 125, 115) if equip.limit_count >= 4 else (130, 155, 190, 95),
        width=S,
    )

    # 礼装等级标签（左下）
    lv_text = f"Lv.{equip.lv}"
    lv_w = int(draw.textlength(lv_text, font=badge_font)) + 8 * S
    lv_h = 16 * S
    draw.rounded_rectangle(
        (x + 3 * S, img_y + ce_h - lv_h - 3 * S, x + 3 * S + lv_w, img_y + ce_h - 3 * S),
        radius=4 * S,
        fill=(6, 12, 24, 212),
    )
    draw.text(
        (x + 3 * S + lv_w // 2, img_y + ce_h - 3 * S - lv_h // 2),
        lv_text,
        font=badge_font,
        fill=INK_LIGHT,
        anchor="mm",
    )

    # 满破星芒标识（右上）
    if equip.limit_count >= 4:
        star_cx = x + slot_w - 10 * S
        star_cy = img_y + 10 * S
        draw.ellipse(
            (star_cx - 7 * S, star_cy - 7 * S, star_cx + 7 * S, star_cy + 7 * S),
            fill=(16, 22, 34, 210),
            outline=_hex_rgba(GOLD, 220),
            width=S,
        )
        _draw_four_point_star(draw, star_cx, star_cy, 5 * S, 1.8 * S, _hex_rgba(GOLD, 255))

    # 羁绊礼装效果切换标识
    if slot_idx == 1:
        tag_text = "50%NP" if bond_skill_changed else "原效果"
        tag_bg = (12, 62, 82, 232) if bond_skill_changed else (32, 42, 60, 220)
        tag_border = _hex_rgba(CYAN, 220) if bond_skill_changed else (120, 140, 170, 120)
        tag_fg = CYAN if bond_skill_changed else "#B0C0D8"
        tag_w = int(draw.textlength(tag_text, font=badge_font)) + 10 * S
        tag_h = 16 * S
        tag_x = x + 3 * S
        tag_y = img_y + 3 * S
        draw.rounded_rectangle(
            (tag_x, tag_y, tag_x + tag_w, tag_y + tag_h),
            radius=4 * S,
            fill=tag_bg,
            outline=tag_border,
            width=S,
        )
        draw.text(
            (tag_x + tag_w // 2, tag_y + tag_h // 2),
            tag_text,
            font=badge_font,
            fill=tag_fg,
            anchor="mm",
        )

    # 礼装名称（单行截断）
    short_name = _truncate_text(draw, equip.name, name_font, slot_w - 2 * S)
    draw.text(
        (x + slot_w // 2, img_y + ce_h + 15 * S),
        short_name,
        font=name_font,
        fill="#CFDCEE",
        anchor="mm",
    )


def _draw_card(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    slot_report: GrandSlotReport,
    max_clears: int,
    is_top: bool,
    res_dir: str,
    servant_art: Dict[int, Path],
    grand_faces: Dict[int, Path],
    ce_art: Dict[int, Path],
    badge_cache: Dict[int, Image.Image],
    np_icon: Image.Image,
    fonts: Dict[str, ImageFont.FreeTypeFont],
) -> None:
    cw = CARD_W * S
    ch = CARD_H * S
    spec = slot_report.spec
    accent_rgb = _hex_to_rgb(spec.accent)
    servant = slot_report.servant

    # 卡片底板与描边
    bg_color = CARD_BG if servant is not None else CARD_IDLE_BG
    border_color = _hex_rgba(GOLD, 185) if is_top else (*accent_rgb, 118 if servant is not None else 68)
    draw.rounded_rectangle(
        (x, y, x + cw - 1, y + ch - 1),
        radius=14 * S,
        fill=bg_color,
        outline=border_color,
        width=2 * S if is_top else S,
    )

    # 顶部职阶强调细条
    bar_pad = 16 * S
    draw.rounded_rectangle(
        (x + bar_pad, y + 10 * S, x + bar_pad + 38 * S, y + 14 * S),
        radius=2 * S,
        fill=(*accent_rgb, 230),
    )

    # 卡片头部：冠位职阶徽章 + 中英文职阶名 + 已认定 / MOST 标签
    badge_class_id = servant.class_id if servant is not None else spec.class_id
    badge_img = _load_grand_badge(res_dir, badge_class_id, badge_cache)
    badge_size = 38 * S
    badge_resized = badge_img.resize((badge_size, badge_size), Image.Resampling.LANCZOS)
    header_cy = y + 40 * S
    canvas.alpha_composite(badge_resized, (x + 16 * S, header_cy - badge_size // 2))

    title_x = x + 62 * S
    draw.text((title_x, header_cy - 10 * S), spec.class_name, font=fonts["class_cn"], fill=INK_LIGHT, anchor="lm")
    draw.text((title_x, header_cy + 10 * S), spec.en_name, font=fonts["class_en"], fill=spec.accent, anchor="lm")

    right_cursor = x + cw - 16 * S
    if is_top:
        most_w = 58 * S
        most_h = 22 * S
        draw.rounded_rectangle(
            (right_cursor - most_w, header_cy - most_h // 2, right_cursor, header_cy + most_h // 2),
            radius=6 * S,
            fill=(62, 52, 28, 245),
            outline=_hex_rgba(GOLD, 225),
            width=S,
        )
        draw.text(
            (right_cursor - most_w // 2, header_cy),
            "MOST",
            font=fonts["badge"],
            fill=GOLD,
            anchor="mm",
        )
        right_cursor -= most_w + 8 * S

    if slot_report.certified:
        cert_w = 60 * S
        cert_h = 22 * S
        draw.rounded_rectangle(
            (right_cursor - cert_w, header_cy - cert_h // 2, right_cursor, header_cy + cert_h // 2),
            radius=6 * S,
            fill=(54, 46, 22, 225),
            outline=_hex_rgba(GOLD_SOFT, 195),
            width=S,
        )
        draw.text(
            (right_cursor - cert_w // 2, header_cy),
            "已认定",
            font=fonts["badge"],
            fill="#F5DA8A",
            anchor="mm",
        )

    # 头部分割线
    draw.line((x + 16 * S, y + 66 * S, x + cw - 16 * S, y + 66 * S), fill=(130, 160, 200, 52), width=S)

    # 卡片中部：从者头像 + 名称 + 3 枚礼装
    mid_top = y + 78 * S
    if servant is None:
        placeholder = (x + 16 * S, mid_top + 6 * S, x + cw - 16 * S, y + ch - 102 * S)
        draw.rounded_rectangle(
            placeholder,
            radius=10 * S,
            fill=(14, 24, 44, 150),
            outline=(100, 125, 160, 72),
            width=S,
        )
        _draw_four_point_star(
            draw,
            (placeholder[0] + placeholder[2]) // 2,
            (placeholder[1] + placeholder[3]) // 2 - 18 * S,
            10 * S,
            3 * S,
            (110, 136, 172, 130),
        )
        draw.text(
            ((placeholder[0] + placeholder[2]) // 2, (placeholder[1] + placeholder[3]) // 2 + 12 * S),
            "尚未戴冠",
            font=fonts["empty"],
            fill=MUTED,
            anchor="mm",
        )
    else:
        # 左侧：蓝框冠位从者头像（复用 box_image._grand_portrait）
        port_w = 108 * S
        port_h = 118 * S
        port_x = x + 16 * S
        port_y = mid_top + 4 * S
        with Image.open(servant_art[servant.number]) as framed_src, Image.open(grand_faces[servant.number]) as raw_src:
            framed = ImageOps.contain(framed_src.convert("RGBA"), (port_w, port_h), Image.Resampling.LANCZOS)
            portrait = _grand_portrait(framed, raw_src.convert("RGBA"), badge_img)
        canvas.alpha_composite(
            portrait,
            (port_x + (port_w - portrait.width) // 2, port_y + (port_h - portrait.height) // 2),
        )

        # 左下角叠加 NP 与 Lv
        np_size = 18 * S
        np_scaled = np_icon.resize((np_size, np_size), Image.Resampling.LANCZOS)
        info_y = port_y + port_h - 6 * S
        canvas.alpha_composite(np_scaled, (port_x + 4 * S, info_y - np_size))
        np_text = str(servant.np_level)
        draw.text(
            (port_x + 4 * S + np_size + 1 * S, info_y),
            np_text,
            font=fonts["port_meta"],
            fill="black",
            stroke_width=2 * S,
            stroke_fill="white",
            anchor="lb",
        )
        lv_x = port_x + 4 * S + np_size + int(draw.textlength(np_text, font=fonts["port_meta"])) + 6 * S
        draw.text(
            (lv_x, info_y),
            f"Lv.{servant.lv}",
            font=fonts["port_meta"],
            fill="black",
            stroke_width=2 * S,
            stroke_fill="white",
            anchor="lb",
        )

        # 头像下方：技能等级胶囊
        skill_y = port_y + port_h + 12 * S
        skill_text = "/".join(str(lv) for lv in servant.skills)
        draw.rounded_rectangle(
            (port_x + 8 * S, skill_y, port_x + port_w - 8 * S, skill_y + 22 * S),
            radius=6 * S,
            fill=(18, 30, 52, 220),
            outline=(*accent_rgb, 110),
            width=S,
        )
        draw.text(
            (port_x + port_w // 2, skill_y + 11 * S),
            f"技能 {skill_text}",
            font=fonts["badge"],
            fill="#DCE8F8",
            anchor="mm",
        )

        # 右侧：从者名称 + 3 张冠位礼装
        right_x = port_x + port_w + 14 * S
        right_w = (x + cw - 16 * S) - right_x
        name_text = _truncate_text(draw, servant.name, fonts["svt_name"], right_w - 2 * S)
        draw.text((right_x, port_y + 11 * S), name_text, font=fonts["svt_name"], fill=INK_LIGHT, anchor="lm")

        ce_gap = 8 * S
        ce_w = (right_w - 2 * ce_gap) // 3
        ce_h = int(round(ce_w * 1.08))
        ce_row_y = port_y + 26 * S
        for idx in range(3):
            _draw_ce_slot(
                canvas=canvas,
                draw=draw,
                x=right_x + idx * (ce_w + ce_gap),
                y=ce_row_y,
                slot_w=ce_w,
                ce_h=ce_h,
                slot_idx=idx,
                equip=servant.equips[idx],
                bond_skill_changed=servant.bond_skill_changed,
                ce_art=ce_art,
                fonts=fonts,
            )

    # 卡片底部：钻研战最高难度 Ⅶ 玻璃栏
    bar_x0 = x + 16 * S
    bar_x1 = x + cw - 16 * S
    bar_y0 = y + ch - 84 * S
    bar_y1 = y + ch - 16 * S
    draw.rounded_rectangle(
        (bar_x0, bar_y0, bar_x1, bar_y1),
        radius=10 * S,
        fill=GLASS_BG,
        outline=(110, 145, 195, 72),
        width=S,
    )

    row_cy = bar_y0 + 25 * S
    if len(slot_report.branches) == 1:
        label_str = f"钻研战 {slot_report.branches[0].label} (100"
        draw.text((bar_x0 + 14 * S, row_cy), label_str, font=fonts["drill_label"], fill=MUTED, anchor="lm")
        star_x = bar_x0 + 14 * S + draw.textlength(label_str, font=fonts["drill_label"]) + 6 * S
        for _ in range(3):
            _draw_five_point_star(draw, star_x, row_cy, 5 * S, 2.2 * S, _hex_rgba(GOLD, 235))
            star_x += 12 * S
        draw.text((star_x - 3 * S, row_cy), ")", font=fonts["drill_label"], fill=MUTED, anchor="lm")
    else:
        cursor = bar_x0 + 12 * S
        for branch in slot_report.branches:
            b_text = f"{branch.label} {branch.clears:,}"
            bw = int(draw.textlength(b_text, font=fonts["branch"])) + 14 * S
            bh = 24 * S
            draw.rounded_rectangle(
                (cursor, row_cy - bh // 2, cursor + bw, row_cy + bh // 2),
                radius=6 * S,
                fill=(22, 36, 62, 232),
                outline=(*accent_rgb, 128),
                width=S,
            )
            draw.text((cursor + bw // 2, row_cy), b_text, font=fonts["branch"], fill="#E2ECFA", anchor="mm")
            cursor += bw + 8 * S

    total_num = f"{slot_report.total_clears:,}"
    unit_text = " 场"
    unit_w = draw.textlength(unit_text, font=fonts["drill_unit"])
    num_color = GOLD if is_top else (INK_LIGHT if slot_report.total_clears > 0 else MUTED_DIM)
    draw.text((bar_x1 - 14 * S, row_cy + 1 * S), unit_text, font=fonts["drill_unit"], fill=MUTED, anchor="rm")
    draw.text((bar_x1 - 14 * S - unit_w, row_cy), total_num, font=fonts["drill_num"], fill=num_color, anchor="rm")

    # 进度条
    prog_x0 = bar_x0 + 14 * S
    prog_x1 = bar_x1 - 14 * S
    prog_y0 = bar_y1 - 18 * S
    prog_y1 = bar_y1 - 10 * S
    draw.rounded_rectangle((prog_x0, prog_y0, prog_x1, prog_y1), radius=4 * S, fill=(28, 42, 68, 220))
    if max_clears > 0 and slot_report.total_clears > 0:
        ratio = max(0.025, min(1.0, slot_report.total_clears / max_clears))
        fill_x1 = prog_x0 + max(8 * S, int((prog_x1 - prog_x0) * ratio))
        bar_fill = _hex_rgba(GOLD, 240) if is_top else (*accent_rgb, 235)
        draw.rounded_rectangle((prog_x0, prog_y0, fill_x1, prog_y1), radius=4 * S, fill=bar_fill)


def render_grand_report(
    report: GrandReport,
    res_dir: str,
    servant_art: Dict[int, Path],
    grand_faces: Dict[int, Path],
    ce_art: Dict[int, Path],
) -> str:
    """渲染 3×3 冠位从者与钻研战最高难度统计海报，返回 base64 PNG 字符串。"""
    canvas = _build_background(res_dir)
    draw = ImageDraw.Draw(canvas)

    font_path = _find_font(res_dir)
    fonts: Dict[str, ImageFont.FreeTypeFont] = {
        "eyebrow": ImageFont.truetype(font_path, 15 * S),
        "title": ImageFont.truetype(font_path, 42 * S),
        "subtitle": ImageFont.truetype(font_path, 17 * S),
        "stat_label": ImageFont.truetype(font_path, 14 * S),
        "stat_value": ImageFont.truetype(font_path, 26 * S),
        "class_cn": ImageFont.truetype(font_path, 19 * S),
        "class_en": ImageFont.truetype(font_path, 11 * S),
        "svt_name": ImageFont.truetype(font_path, 18 * S),
        "port_meta": ImageFont.truetype(font_path, 13 * S),
        "drill_label": ImageFont.truetype(font_path, 15 * S),
        "branch": ImageFont.truetype(font_path, 13 * S),
        "drill_num": ImageFont.truetype(font_path, 25 * S),
        "drill_unit": ImageFont.truetype(font_path, 14 * S),
        "tiny": ImageFont.truetype(font_path, 11 * S),
        "ce_name": ImageFont.truetype(font_path, 11 * S),
        "badge": ImageFont.truetype(font_path, 11 * S),
        "empty": ImageFont.truetype(font_path, 17 * S),
        "footer": ImageFont.truetype(font_path, 14 * S),
    }

    # 页眉左侧
    hx = SIDE_MARGIN * S
    draw.text((hx, 44 * S), "CHALDEA GRAND GRAPH // 冠位戴冠战", font=fonts["eyebrow"], fill=GOLD, anchor="lm")
    draw.text((hx, 88 * S), "冠位从者与钻研战统计", font=fonts["title"], fill=INK_LIGHT, anchor="lm")
    meta_parts = []
    if report.master_name:
        meta_parts.append(f"御主：{report.master_name}")
    if report.uid:
        meta_parts.append(f"UID {report.uid}")
    meta_parts.append(f"快照 {report.captured_at.strftime('%Y-%m-%d %H:%M')}")
    draw.text((hx, 132 * S), "  ·  ".join(meta_parts), font=fonts["subtitle"], fill=MUTED, anchor="lm")

    # 页眉右侧汇总玻璃卡片
    top_slot = report.top_slot
    summary_items = (
        ("已戴冠", f"{report.appointed_count}/9", INK_LIGHT),
        ("钻研战Ⅶ累计", f"{report.total_clears:,}", GOLD),
        (
            "最多职阶",
            f"{top_slot.spec.class_name} {top_slot.total_clears:,}" if top_slot is not None else "—",
            CYAN,
        ),
    )
    panel_w = 500 * S
    panel_h = 88 * S
    panel_x1 = (WIDTH - SIDE_MARGIN) * S
    panel_x0 = panel_x1 - panel_w
    panel_y0 = 44 * S
    panel_y1 = panel_y0 + panel_h
    draw.rounded_rectangle(
        (panel_x0, panel_y0, panel_x1, panel_y1),
        radius=12 * S,
        fill=(10, 18, 36, 214),
        outline=_hex_rgba(GOLD, 138),
        width=S,
    )
    col_w = panel_w // 3
    for idx, (label, value, color) in enumerate(summary_items):
        cx = panel_x0 + col_w * idx + col_w // 2
        if idx > 0:
            draw.line((panel_x0 + col_w * idx, panel_y0 + 18 * S, panel_x0 + col_w * idx, panel_y1 - 18 * S),
                      fill=(130, 160, 200, 68), width=S)
        draw.text((cx, panel_y0 + 28 * S), label, font=fonts["stat_label"], fill=MUTED, anchor="mm")
        draw.text((cx, panel_y0 + 60 * S), value, font=fonts["stat_value"], fill=color, anchor="mm")

    # 页眉底部装饰线
    draw.line(
        (SIDE_MARGIN * S, (HEADER_H - 18) * S, (WIDTH - SIDE_MARGIN) * S, (HEADER_H - 18) * S),
        fill=_hex_rgba(GOLD, 102),
        width=S,
    )

    # 3×3 冠位卡片网格
    max_clears = max((slot.total_clears for slot in report.slots), default=0)
    badge_cache: Dict[int, Image.Image] = {}
    np_icon = _np_icon(res_dir)
    for idx, slot_report in enumerate(report.slots):
        row, col = divmod(idx, 3)
        card_x = (SIDE_MARGIN + col * (CARD_W + COL_GAP)) * S
        card_y = (HEADER_H + row * (CARD_H + ROW_GAP)) * S
        is_top = top_slot is not None and slot_report is top_slot
        _draw_card(
            canvas=canvas,
            draw=draw,
            x=card_x,
            y=card_y,
            slot_report=slot_report,
            max_clears=max_clears,
            is_top=is_top,
            res_dir=res_dir,
            servant_art=servant_art,
            grand_faces=grand_faces,
            ce_art=ce_art,
            badge_cache=badge_cache,
            np_icon=np_icon,
            fonts=fonts,
        )

    # 页脚
    footer_line_y = (HEIGHT - FOOTER_H + 22) * S
    draw.line(
        (SIDE_MARGIN * S, footer_line_y, (WIDTH - SIDE_MARGIN) * S, footer_line_y),
        fill=(130, 160, 200, 62),
        width=S,
    )
    draw.text(
        (W // 2, (HEIGHT - 32) * S),
        "仅统计冠位钻研战最高难度 Ⅶ（100★★★）  ·  数据源自当前登录快照",
        font=fonts["footer"],
        fill=MUTED,
        anchor="mm",
    )

    final = canvas.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS).convert("RGB")
    output = BytesIO()
    final.save(output, format="PNG", optimize=True)
    return base64.b64encode(output.getvalue()).decode("ascii")
