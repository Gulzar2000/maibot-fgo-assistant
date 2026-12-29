"""与 Capture Kit 相同的国服出率口径，仅处理内存中的 toplogin。"""
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, NamedTuple, Optional, Tuple
from urllib.request import Request, urlopen
import gzip
import json
import logging
import time

from .credentials import atomic_write, json_bytes
from .statistics import format_draw_statistics

logger = logging.getLogger(__name__)
CN_GACHA_URL = "https://api.atlasacademy.io/repo/CN/master/mstGacha.json"
GACHA_REFRESH_COOLDOWN_SECONDS = 1800
REGULAR_GACHA_MIN = 5_000_000
DASH_GACHA_MIN = 59_000_000


class CaptureRate(NamedTuple):
    total_draws: int
    ssr_count: int
    estimated: bool


def find_unknown_new_gacha_ids(root: dict, metadata: dict) -> List[int]:
    """找出 userGacha 中高于已知常规段或冲刺福袋段上界的未知新卡池 ID。"""
    cache = root["cache"]
    meta_gachas = metadata["gachas"]
    max_regular = max(
        (int(row["id"]) for row in meta_gachas if REGULAR_GACHA_MIN <= int(row["id"]) < DASH_GACHA_MIN),
        default=0,
    )
    max_dash = max(
        (int(row["id"]) for row in meta_gachas if int(row["id"]) >= DASH_GACHA_MIN),
        default=0,
    )
    known_ids = {int(row["id"]) for row in meta_gachas}
    for row in table(cache, "mstGacha", "id", False):
        if "type" in row:
            known_ids.add(count(row, "id"))
    new_ids = set()
    for row in table(cache, "userGacha", "gachaId", False):
        ident = count(row, "gachaId")
        if ident < 100 or ident in known_ids:
            continue
        is_new_regular = max_regular > 0 and REGULAR_GACHA_MIN <= ident < DASH_GACHA_MIN and ident > max_regular
        is_new_dash = max_dash > 0 and ident >= DASH_GACHA_MIN and ident > max_dash
        if is_new_regular or is_new_dash:
            new_ids.add(ident)
    return sorted(new_ids)


def download_cn_gachas(timeout: int = 30) -> List[Dict[str, int]]:
    """拉取 Atlas Academy 国服 mstGacha 主表并仅提取 id 与 type。"""
    request = Request(CN_GACHA_URL, headers={"Accept-Encoding": "gzip", "User-Agent": "MaiBot-FGOGacha/1.0"})
    with urlopen(request, timeout=timeout) as response:
        raw = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
    source = json.loads(raw)
    if not isinstance(source, list):
        raise ValueError("国服卡池主表格式无效")
    gachas = [
        {"id": int(row["id"]), "type": int(row["type"])}
        for row in source
        if isinstance(row, dict) and "id" in row and "type" in row
    ]
    if len(gachas) < 100:
        raise ValueError("国服卡池主表数据不完整")
    return gachas


class GachaMetadataStore:
    """合并内置元数据与数据目录卡池缓存，仅在出现未知新卡池时自动刷新。"""

    def __init__(
        self,
        bundled_path: Path,
        cache_path: Path,
        cooldown_seconds: int = GACHA_REFRESH_COOLDOWN_SECONDS,
    ):
        self.bundled_path = bundled_path
        self.cache_path = cache_path
        self.cooldown_seconds = cooldown_seconds
        self._lock = Lock()
        self._last_attempt_at: float = 0.0

    def load(self) -> dict:
        metadata = json.loads(self.bundled_path.read_bytes())
        if not self.cache_path.exists():
            return metadata
        cached = json.loads(self.cache_path.read_bytes())
        if (
            cached.get("schemaVersion") != 1
            or cached.get("region") != "CN"
            or not isinstance(cached.get("gachas"), list)
        ):
            raise ValueError("卡池元数据缓存格式无效")
        merged = {int(row["id"]): {"id": int(row["id"]), "type": int(row["type"])} for row in metadata["gachas"]}
        for row in cached["gachas"]:
            ident = int(row["id"])
            merged[ident] = {"id": ident, "type": int(row["type"])}
        result = dict(metadata)
        result["gachas"] = [merged[ident] for ident in sorted(merged)]
        return result

    def _last_fetched_at(self) -> float:
        cached_at = 0.0
        if self.cache_path.exists():
            cached = json.loads(self.cache_path.read_bytes())
            fetched_at = cached.get("fetched_at")
            if isinstance(fetched_at, (int, float)):
                cached_at = float(fetched_at)
        return max(self._last_attempt_at, cached_at)

    def load_for_capture(self, root: dict) -> dict:
        metadata = self.load()
        if not find_unknown_new_gacha_ids(root, metadata):
            return metadata
        with self._lock:
            metadata = self.load()
            new_ids = find_unknown_new_gacha_ids(root, metadata)
            if not new_ids:
                return metadata
            now = time.time()
            last_fetched = self._last_fetched_at()
            if last_fetched > 0 and now - last_fetched < self.cooldown_seconds:
                return metadata
            self._last_attempt_at = now
            try:
                fetched = download_cn_gachas()
            except (OSError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as error:
                logger.warning("自动更新国服卡池元数据失败（新卡池=%s）：%s", new_ids, error)
                return metadata
            merged = {int(row["id"]): {"id": int(row["id"]), "type": int(row["type"])} for row in metadata["gachas"]}
            for row in fetched:
                merged[row["id"]] = row
            gachas = [merged[ident] for ident in sorted(merged)]
            atomic_write(
                self.cache_path,
                json_bytes({"schemaVersion": 1, "region": "CN", "fetched_at": now, "gachas": gachas}),
            )
            logger.info("已自动更新国服卡池元数据：trigger=%s, total_gachas=%d", new_ids, len(gachas))
            result = dict(metadata)
            result["gachas"] = gachas
            return result


def table(cache: Dict[str, Any], name: str, key: str, required: bool = True) -> List[dict]:
    rows = {}
    found = False
    # 与参考工具一致：replaced 是完整表，存在时覆盖 updated。
    for section in ("updated", "replaced"):
        if name not in cache.get(section, {}):
            continue
        found = True
        if section == "replaced":
            rows.clear()
        values = cache[section][name]
        if not isinstance(values, list):
            raise ValueError("数据表无效：" + name)
        for row in values:
            rows[str(row[key])] = row
    if required and not found:
        raise ValueError("缺少统计表：" + name)
    return list(rows.values())


def count(row: dict, key: str) -> int:
    value = row[key]
    if type(value) not in (int, str) or not str(value).isascii() or not str(value).isdigit():
        raise ValueError("无效的统计计数：" + key)
    return int(value)


def calculate_ap(account: dict, cache: dict) -> Tuple[int, int]:
    max_ap = count(account, "actMax")
    seconds_to_full = max(0, count(account, "actRecoverAt") - count(cache, "serverTime"))
    # 未完成的恢复周期尚未到账，溢出 AP 单独加回。
    missing_ap = (seconds_to_full + 299) // 300
    current_ap = max(0, max_ap - missing_ap) + count(account, "carryOverActPoint")
    return current_ap, max_ap


def format_real_statistics(
    root: dict, metadata: dict
) -> str:
    report, _ = build_real_statistics(root, metadata)
    return report


def build_real_statistics(
    root: dict, metadata: dict
) -> Tuple[str, Optional[CaptureRate]]:
    if not any(row.get("nid") == "login" and str(row.get("resCode")) in ("0", "00")
               and not row.get("fail") for row in root["response"]):
        raise ValueError("不是成功的 toplogin 响应")
    if metadata["schemaVersion"] != 1 or metadata["region"] != "CN":
        raise ValueError("不支持的统计元数据")
    cache = root["cache"]
    accounts = table(cache, "userGame", "userId")
    if len(accounts) != 1:
        raise ValueError("抓包账号数量无效")
    account = accounts[0]
    name = account["name"]
    friend_code = account["friendCode"]
    if not isinstance(name, str) or not name or len(name) > 80 or any(ord(char) < 32 for char in name):
        raise ValueError("抓包账号名称无效")
    if not isinstance(friend_code, str) or not friend_code.isascii() or not friend_code.isdigit():
        raise ValueError("抓包账号好友码无效")
    # 使用本次 toplogin 的角色信息，保留好友码原文及前导零，不使用 QQ 或 SDK 昵称。
    account_header = f"昵称：{name}\n好友码：{friend_code}\n"
    # 旧抓包可能缺少 AP 字段。字段齐全时以服务器时间计算抓包瞬间的 AP。
    if "serverTime" in cache and all(key in account for key in ("actMax", "actRecoverAt", "carryOverActPoint")):
        current_ap, max_ap = calculate_ap(account, cache)
        account_header += f"当前 AP：{current_ap}/{max_ap}\n"
    gachas = {str(row["id"]): row for row in metadata["gachas"]}
    gachas.update({str(row["id"]): row for row in table(cache, "mstGacha", "id", False) if "type" in row})
    servants = {str(row["id"]): row for row in metadata["servants"]}
    pulls = ssr = bags = 0
    unknown_gacha = False
    unknown_servant_ids: List[int] = []
    for row in table(cache, "userGacha", "gachaId"):
        ident, number = count(row, "gachaId"), count(row, "num")
        gacha = gachas.get(str(ident))
        if ident < 100 or (gacha is not None and int(gacha["type"]) == 3):
            continue
        pulls += number
        if gacha is None:
            unknown_gacha = True
        elif int(gacha["type"]) == 7:
            bags += 1
    for row in table(cache, "userSvtCollection", "svtId"):
        if count(row, "status") != 2:
            continue
        ident, number = count(row, "svtId"), count(row, "totalGetNum")
        servant = servants.get(str(ident))
        if servant is None:
            unknown_servant_ids.append(ident)
        elif servant["ssr"]:
            ssr += number
    if unknown_servant_ids:
        logger.warning("统计元数据无法识别已获得图鉴：svt_ids=%s", sorted(set(unknown_servant_ids)))
        return account_header + "真实出率：无法计算，存在未知图鉴 ID，请管理员更新统计元数据。", None
    rate = CaptureRate(pulls - bags, ssr - bags, unknown_gacha)
    text = format_draw_statistics(rate.total_draws, rate.ssr_count)
    if rate.total_draws == 0:
        return account_header + "真实出率：暂无可统计的有效抽卡记录。", None
    text = text.replace("你的模拟抽卡五星出率为", "真实出率：", 1)
    if unknown_gacha:
        text += "（暂估）"
    return account_header + text, rate
