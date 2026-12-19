"""影法师大阿尔卡纳，每个 QQ 每个自然日固定一张牌和方向。"""
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Tuple
from PIL import Image
import base64
import json

ROOT = Path(__file__).resolve().parents[1]
MEANINGS = ROOT.parent / "tarot_plugin" / "tarot_data" / "tarots.json"


def daily_fortune(account: str, day: date) -> Tuple[str, str]:
    # 固定输入仅包含功能名、账号与日期，跨群、私聊和进程重启保持一致。
    digest = sha256(f"fgo:fortune:{account}:{day.isoformat()}".encode()).digest()
    number, reverse = divmod(int.from_bytes(digest, "big") % 44, 2)
    card = json.loads(MEANINGS.read_text(encoding="utf-8"))[str(number)]
    meaning = card["info"]["reverseDescription" if reverse else "description"]
    direction = "逆位" if reverse else "正位"
    text = f"今日运势 · {day:%m月%d日}\n{card['name']} · {direction}\n{meaning}"

    # 皇帝与月亮保留 PNG 格式，其余卡面使用 JPEG。
    suffix = "png" if number in (4, 18) else "jpg"
    path = ROOT / "res" / "star_tarot" / f"{number}.{suffix}"
    if reverse:
        with Image.open(path) as source, BytesIO() as output:
            source.transpose(Image.Transpose.ROTATE_180).save(output, format="PNG")
            data = output.getvalue()
    else:
        data = path.read_bytes()
    return text, base64.b64encode(data).decode("ascii")
