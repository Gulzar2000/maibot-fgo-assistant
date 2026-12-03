"""把按星级和职阶排序的从者画在一张图中。"""
from io import BytesIO
from itertools import groupby
from pathlib import Path
from typing import Dict, List, Tuple
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
import base64

from .box import BoxCard
from .image_gen import _find_font

COLUMNS = 14
CARD_WIDTH = 132
CARD_HEIGHT = 144
GAP = 8
MARGIN = 24
HEADER = 105
SECTION_HEADER = 43
SECTION_GAP = 14
RARITY_COLORS = ("#A881CF", "#C58A64", "#C58A64", "#AABBCB", "#E8C477", "#F4D580")
# 这三个兽阶使用游戏中的同一枚冠位职阶图标。
GRAND_ICON_ALIASES = {38: 33, 40: 33}
GRAND_BADGE_SIZE = 40


def _np_icon(res_dir: str) -> Image.Image:
    with Image.open(Path(res_dir) / "icon_nplv.png") as source:
        icon = ImageOps.expand(source.convert("RGBA"), border=3)
    glow = Image.new("RGBA", icon.size, "white")
    glow.putalpha(icon.getchannel("A").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1)))
    return Image.alpha_composite(glow, icon)


def _grand_portrait(face: Image.Image, raw: Image.Image, badge: Image.Image) -> Image.Image:
    # 只给 Mooncell 成品的边缘和底栏改色，保留中间的立绘与星星。
    mask = Image.new("L", (CARD_WIDTH, CARD_HEIGHT))
    outline = ImageDraw.Draw(mask)
    outline.polygon([(9, 0), (122, 0), (131, 9), (131, 143), (0, 143), (0, 9)], fill=255)
    outline.polygon([(11, 4), (120, 4), (127, 11), (127, 128), (4, 128), (4, 11)], fill=0)
    blue = ImageOps.colorize(
        face.convert("L"), black="#072A4A", mid="#169DD1", white="#CDFBFF", midpoint=169,
    )
    face.paste(blue, mask=mask.resize(face.size, Image.Resampling.LANCZOS))

    # Mooncell 把 128×128 的立绘放在 (2, 1)。用同一立绘补上被普通徽章挡住的区域。
    old_badge = Image.new("L", mask.size)
    ImageDraw.Draw(old_badge).polygon([(19, -2), (42, 19), (19, 42), (-3, 19)], fill=255)
    old_badge = old_badge.filter(ImageFilter.GaussianBlur(1))
    repair = ImageChops.subtract(old_badge, mask)
    portrait = Image.new("RGBA", mask.size)
    portrait.paste(raw.resize((128, 128), Image.Resampling.LANCZOS), (2, 1))
    face.paste(portrait.resize(face.size, Image.Resampling.LANCZOS),
               mask=repair.resize(face.size, Image.Resampling.LANCZOS))
    # 旧徽章的尖角也盖住了边框，用对侧对应的边框纹理补齐。
    frame_repair = ImageChops.multiply(old_badge, mask)
    face.paste(ImageOps.mirror(blue), mask=frame_repair.resize(face.size, Image.Resampling.LANCZOS))

    size = round(GRAND_BADGE_SIZE * face.width / CARD_WIDTH)
    face.alpha_composite(badge.resize((size, size), Image.Resampling.LANCZOS))
    return face


def render_box(
    cards: List[BoxCard], artwork: Dict[int, Tuple[Path, int]], res_dir: str, grand_faces: Dict[int, Path],
) -> str:
    # 用带框图本身的星级分区，保持前面已经排好的职阶和图鉴编号顺序。
    def rarity(card: BoxCard) -> int:
        return artwork[card.number][1]

    groups = [(star, list(group)) for star, group in groupby(sorted(cards, key=rarity, reverse=True), key=rarity)]
    columns = min(COLUMNS, max(len(group) for _, group in groups))
    width = max(640, 2 * MARGIN + columns * (CARD_WIDTH + GAP) - GAP)
    heights = [SECTION_HEADER + ((len(group) + columns - 1) // columns) * (CARD_HEIGHT + GAP) + SECTION_GAP
               for _, group in groups]
    image = Image.new("RGB", (width, HEADER + sum(heights) + MARGIN), "#121923")
    draw = ImageDraw.Draw(image)
    font_path = _find_font(res_dir)
    title, subtitle, heading, detail, compact = (
        ImageFont.truetype(font_path, size) for size in (34, 18, 23, 16, 14)
    )
    np_icon = _np_icon(res_dir)
    grand_badges: Dict[int, Image.Image] = {}
    draw.text((MARGIN, 18), "持有从者图鉴", font=title, fill="#F5F7FA")
    draw.text((MARGIN, 65), f"{len(cards)} 种从者  ·  宝具与等级 / 再临-主动技能 / 追加技能（- 未解锁）",
              font=subtitle, fill="#BDCBDB")

    top = HEADER
    for (star, group), height in zip(groups, heights):
        color = RARITY_COLORS[star]
        draw.line((MARGIN, top, width - MARGIN, top), fill="#465262")
        draw.text((MARGIN, top + 7), f"{star} 星  ·  {len(group)} 种", font=heading, fill=color)
        for index, card in enumerate(group):
            row, column = divmod(index, columns)
            x = MARGIN + column * (CARD_WIDTH + GAP)
            y = top + SECTION_HEADER + row * (CARD_HEIGHT + GAP)
            with Image.open(artwork[card.number][0]) as portrait:
                face = ImageOps.contain(portrait.convert("RGBA"), (CARD_WIDTH, CARD_HEIGHT), Image.Resampling.LANCZOS)
                if card.is_grand:
                    class_id = GRAND_ICON_ALIASES.get(card.class_id, card.class_id)
                    if class_id not in grand_badges:
                        with Image.open(Path(res_dir) / "box_grand" / f"class3_{10000 + class_id}.png") as badge:
                            grand_badges[class_id] = badge.convert("RGBA")
                    with Image.open(grand_faces[card.number]) as raw:
                        face = _grand_portrait(face, raw.convert("RGBA"), grand_badges[class_id])
                image.paste(face, (x + (CARD_WIDTH - face.width) // 2, y + (CARD_HEIGHT - face.height) // 2), face)

            # 和 Chaldea 一样从左下角排版，有追加技能时才占用第三行。
            left = x + 7
            bottom = y + CARD_HEIGHT - 8
            line_height = 17
            has_append = any(card.append)
            first_line = bottom - line_height * (2 if has_append else 1)
            image.paste(np_icon, (left - 3, first_line - np_icon.height + 6), np_icon)
            np_level = str(card.np_level)
            number_x = left + np_icon.width - 3
            level_x = number_x + draw.textlength(np_level, font=detail) + 8
            active = "/".join(map(str, card.skills))
            labels = [
                (number_x, first_line, np_level, detail),
                (level_x, first_line, f"Lv.{card.level}", detail),
                (left, first_line + line_height, f"{card.ascension}-{active}", detail),
            ]
            if has_append:
                append = "/".join(str(level) if level else "-" for level in card.append)
                labels.append((left, bottom, append, compact))
            for label_x, label_y, value, font in labels:
                draw.text((label_x, label_y), value, anchor="lb", font=font,
                          fill="black", stroke_width=2, stroke_fill="white")
        top += height

    output = BytesIO()
    image.save(output, format="JPEG", quality=88, optimize=True)
    return base64.b64encode(output.getvalue()).decode("ascii")
