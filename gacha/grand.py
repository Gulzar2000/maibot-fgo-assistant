"""冠位戴冠战（冠位从者、冠位礼装及钻研战最高难度）统计，仅处理内存中的 toplogin。"""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import json
import time

from .box import INDEX_MAX_AGE, INDEX_MIN_AGE
from .credentials import atomic_write
from .downloader import _fetch_bytes_sync
from .pool_fetcher import CHINA_TZ
from .real_statistics import count, table

EQUIP_INDEX_URL = "https://api.atlasacademy.io/export/CN/basic_equip.json"


@dataclass(frozen=True)
class DrillBranchSpec:
    label: str
    # 同一钻研战关卡在活动期与常驻期会有重复 ID，clearNum 镜像一致，取 max 不可相加。
    quest_ids: Tuple[int, ...]


@dataclass(frozen=True)
class GrandSlotSpec:
    grand_graph_id: int
    class_name: str
    en_name: str
    class_id: int
    war_id: int
    cert_quest_id: int
    branches: Tuple[DrillBranchSpec, ...]
    accent: str


@dataclass(frozen=True)
class GrandEquip:
    slot: int
    svt_id: int
    number: int
    name: str
    lv: int
    limit_count: int
    face_url: str


@dataclass(frozen=True)
class GrandServantInfo:
    svt_id: int
    number: int
    name: str
    class_id: int
    rarity: int
    lv: int
    np_level: int
    skills: Tuple[int, int, int]
    face_url: str
    equips: Tuple[Optional[GrandEquip], Optional[GrandEquip], Optional[GrandEquip]]
    bond_skill_changed: bool


@dataclass(frozen=True)
class DrillBranchProgress:
    label: str
    clears: int


@dataclass(frozen=True)
class GrandSlotReport:
    spec: GrandSlotSpec
    servant: Optional[GrandServantInfo]
    certified: bool
    branches: Tuple[DrillBranchProgress, ...]

    @property
    def total_clears(self) -> int:
        return sum(branch.clears for branch in self.branches)


@dataclass(frozen=True)
class GrandReport:
    master_name: str
    uid: str
    captured_at: datetime
    slots: Tuple[GrandSlotReport, ...]

    @property
    def appointed_count(self) -> int:
        return sum(1 for slot in self.slots if slot.servant is not None)

    @property
    def total_clears(self) -> int:
        return sum(slot.total_clears for slot in self.slots)

    @property
    def top_slot(self) -> Optional[GrandSlotReport]:
        if self.total_clears <= 0:
            return None
        return max(self.slots, key=lambda slot: slot.total_clears)

    def summary(self) -> str:
        top = self.top_slot
        top_text = f"，最多为{top.spec.class_name}（{top.total_clears:,} 场）" if top is not None else ""
        return (
            f"冠位从者与钻研战统计：已戴冠 {self.appointed_count}/9，"
            f"钻研战Ⅶ累计 {self.total_clears:,} 场{top_text}。"
        )


# 关卡与认定战 ID 来源于 Atlas Academy 国服 war/8396..8407 数据。
GRAND_SLOTS: Tuple[GrandSlotSpec, ...] = (
    GrandSlotSpec(
        grand_graph_id=10001,
        class_name="剑士",
        en_name="SABER",
        class_id=1,
        war_id=8396,
        cert_quest_id=94145410,
        branches=(DrillBranchSpec("Ⅶ", (94145407, 94145437)),),
        accent="#5CC8FF",
    ),
    GrandSlotSpec(
        grand_graph_id=10002,
        class_name="弓兵",
        en_name="ARCHER",
        class_id=2,
        war_id=8406,
        cert_quest_id=94150810,
        branches=(DrillBranchSpec("Ⅶ", (94150807, 94150817, 94150847)),),
        accent="#6AA3FF",
    ),
    GrandSlotSpec(
        grand_graph_id=10003,
        class_name="枪兵",
        en_name="LANCER",
        class_id=3,
        war_id=8399,
        cert_quest_id=94146810,
        branches=(DrillBranchSpec("Ⅶ", (94146807, 94146837)),),
        accent="#5CE0C8",
    ),
    GrandSlotSpec(
        grand_graph_id=10004,
        class_name="骑兵",
        en_name="RIDER",
        class_id=4,
        war_id=8404,
        cert_quest_id=94149810,
        branches=(DrillBranchSpec("Ⅶ", (94149807, 94149837)),),
        accent="#F0B35B",
    ),
    GrandSlotSpec(
        grand_graph_id=10005,
        class_name="魔术师",
        en_name="CASTER",
        class_id=5,
        war_id=8407,
        cert_quest_id=94151210,
        branches=(DrillBranchSpec("Ⅶ", (94151207, 94151217, 94151247)),),
        accent="#B88CFF",
    ),
    GrandSlotSpec(
        grand_graph_id=10006,
        class_name="暗匿者",
        en_name="ASSASSIN",
        class_id=6,
        war_id=8405,
        cert_quest_id=94150510,
        branches=(DrillBranchSpec("Ⅶ", (94150507, 94150537)),),
        accent="#86A8F5",
    ),
    GrandSlotSpec(
        grand_graph_id=10007,
        class_name="狂战士",
        en_name="BERSERKER",
        class_id=7,
        war_id=8398,
        cert_quest_id=94146510,
        branches=(DrillBranchSpec("Ⅶ", (94146507, 94146537)),),
        accent="#F07B88",
    ),
    GrandSlotSpec(
        grand_graph_id=10008,
        class_name="额外职阶Ⅰ",
        en_name="EXTRA Ⅰ",
        class_id=9,
        war_id=8402,
        cert_quest_id=94148910,
        branches=(
            DrillBranchSpec("火Ⅶ", (94148907, 94148937)),
            DrillBranchSpec("地Ⅶ", (94148917, 94148947)),
        ),
        accent="#F5C95F",
    ),
    GrandSlotSpec(
        grand_graph_id=10009,
        class_name="额外职阶Ⅱ",
        en_name="EXTRA Ⅱ",
        class_id=28,
        war_id=8403,
        cert_quest_id=94149010,
        branches=(
            DrillBranchSpec("风Ⅶ", (94149007, 94149037)),
            DrillBranchSpec("水Ⅶ", (94149017, 94149047)),
        ),
        accent="#E08BF5",
    ),
)


def load_equip_index(path: Path, equip_ids: List[int]) -> Dict[int, dict]:
    """缓存国服概念礼装基础索引，规则与 load_box_index 保持一致。"""
    rows: Dict[int, dict] = {}
    if path.is_file():
        rows = {row["id"]: row for row in json.loads(path.read_bytes())}
        age = time.time() - path.stat().st_mtime
        if rows and (age < INDEX_MIN_AGE or (age < INDEX_MAX_AGE and all(i in rows for i in equip_ids))):
            return rows

    raw = _fetch_bytes_sync(EQUIP_INDEX_URL)
    rows = {row["id"]: row for row in json.loads(raw)}
    if not rows:
        raise ValueError("国服礼装索引为空")
    atomic_write(path, raw)
    return rows


def extract_grand_ids(root: dict) -> Tuple[List[int], List[int]]:
    """从 toplogin 的 userSvtGrand 中收集需要解析的从者与礼装 svtId。"""
    cache = root["cache"]
    grand_rows = table(cache, "userSvtGrand", "grandGraphId", required=False)
    servant_ids: List[int] = []
    equip_ids: List[int] = []
    for row in grand_rows:
        svt_id = int(row["svtId"])
        if svt_id > 0:
            servant_ids.append(svt_id)
        for slot in (1, 2, 3):
            target = row.get(f"equipTarget{slot}")
            if isinstance(target, dict) and int(target.get("svtId", 0)) > 0:
                equip_ids.append(int(target["svtId"]))
    return servant_ids, equip_ids


def _parse_grand_equip(row: dict, slot: int, equip_index: Dict[int, dict]) -> Optional[GrandEquip]:
    target = row.get(f"equipTarget{slot}")
    if not isinstance(target, dict):
        return None
    svt_id = int(target.get("svtId", 0))
    if svt_id <= 0:
        return None
    info = equip_index.get(svt_id)
    if info is None:
        raise ValueError(f"国服礼装索引中找不到 svtId={svt_id}")
    return GrandEquip(
        slot=slot,
        svt_id=svt_id,
        number=int(info["collectionNo"]),
        name=str(info["name"]),
        lv=int(target.get("lv", 1)),
        limit_count=int(target.get("limitCount", 0)),
        face_url=str(info.get("face", "")),
    )


def _parse_grand_servant(
    row: dict, servant_index: Dict[int, dict], equip_index: Dict[int, dict],
) -> GrandServantInfo:
    svt_id = count(row, "svtId")
    info = servant_index.get(svt_id)
    if info is None:
        raise ValueError(f"国服从者索引中找不到 svtId={svt_id}")
    equips: Tuple[Optional[GrandEquip], Optional[GrandEquip], Optional[GrandEquip]] = (
        _parse_grand_equip(row, 1, equip_index),
        _parse_grand_equip(row, 2, equip_index),
        _parse_grand_equip(row, 3, equip_index),
    )
    script = row.get("script")
    bond_skill_changed = isinstance(script, dict) and int(script.get("equipTarget2SkillChange", 0)) == 1
    return GrandServantInfo(
        svt_id=svt_id,
        number=int(info["collectionNo"]),
        name=str(info["name"]),
        class_id=int(info["classId"]),
        rarity=int(info["rarity"]),
        lv=count(row, "lv"),
        np_level=count(row, "treasureDeviceLv"),
        skills=(
            count(row, "skillLv1"),
            count(row, "skillLv2"),
            count(row, "skillLv3"),
        ),
        face_url=str(info.get("face", "")),
        equips=equips,
        bond_skill_changed=bond_skill_changed,
    )


def build_grand_report(
    root: dict, servant_index: Dict[int, dict], equip_index: Dict[int, dict],
) -> GrandReport:
    """从成功的 toplogin 响应构建 9 个冠位槽位及最高难度钻研战报告。"""
    if not any(
        row.get("nid") == "login" and str(row.get("resCode")) in ("0", "00") and not row.get("fail")
        for row in root["response"]
    ):
        raise ValueError("不是成功的 toplogin 响应")

    cache = root["cache"]
    master_name = ""
    uid = ""
    accounts = table(cache, "userGame", "userId", required=False)
    if len(accounts) == 1:
        account = accounts[0]
        raw_name = account.get("name", "")
        if isinstance(raw_name, str) and len(raw_name) <= 80 and all(ord(c) >= 32 for c in raw_name):
            master_name = raw_name
        raw_uid = account.get("friendCode") or account.get("userId") or ""
        if raw_uid != "":
            uid = str(raw_uid)

    if "serverTime" in cache:
        captured_at = datetime.fromtimestamp(count(cache, "serverTime"), tz=CHINA_TZ)
    else:
        captured_at = datetime.now(CHINA_TZ)

    quest_clears: Dict[int, int] = {
        count(row, "questId"): count(row, "clearNum")
        for row in table(cache, "userQuest", "questId")
    }
    grand_by_graph: Dict[int, dict] = {
        count(row, "grandGraphId"): row
        for row in table(cache, "userSvtGrand", "grandGraphId", required=False)
    }

    slots: List[GrandSlotReport] = []
    for spec in GRAND_SLOTS:
        row = grand_by_graph.get(spec.grand_graph_id)
        servant = _parse_grand_servant(row, servant_index, equip_index) if row is not None else None
        certified = quest_clears.get(spec.cert_quest_id, 0) > 0
        # 同一钻研战关卡的别名 ID 共享相同 clearNum，必须取 max 而非相加。
        branches = tuple(
            DrillBranchProgress(
                label=branch.label,
                clears=max((quest_clears.get(qid, 0) for qid in branch.quest_ids), default=0),
            )
            for branch in spec.branches
        )
        slots.append(
            GrandSlotReport(
                spec=spec,
                servant=servant,
                certified=certified,
                branches=branches,
            )
        )

    return GrandReport(
        master_name=master_name,
        uid=uid,
        captured_at=captured_at,
        slots=tuple(slots),
    )
