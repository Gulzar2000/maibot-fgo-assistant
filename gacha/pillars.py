"""终章八柱子（空想树讨伐战）通关次数统计，仅处理内存中的 toplogin。"""
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Tuple

from .pool_fetcher import CHINA_TZ
from .real_statistics import count, table

TIER_LABELS: Tuple[str, ...] = ("ζ", "ε", "δ", "γ", "β", "α")


@dataclass(frozen=True)
class PillarSpec:
    index: int
    lostbelt: str
    subtitle: str
    name: str
    class_id: int
    class_label: str
    quest_ids: Tuple[int, ...]
    finish_quest_id: int
    accent: str
    enemy_face: str


# 关卡与敌方职阶来源于 Atlas Academy 国服 war/407（终章）数据。
FINAL_PILLARS: Tuple[PillarSpec, ...] = (
    PillarSpec(
        index=1,
        lostbelt="LB1",
        subtitle="Lostbelt No.1",
        name="大蛇·冻土",
        class_id=7,
        class_label="狂阶",
        quest_ids=(4000801, 4000802, 4000803, 4000804, 4000805, 4000806),
        finish_quest_id=4000751,
        accent="#66C7E8",
        enemy_face="99469901.png",
    ),
    PillarSpec(
        index=2,
        lostbelt="LB2",
        subtitle="Lostbelt No.2",
        name="阔边帽·默示录",
        class_id=4,
        class_label="骑阶",
        quest_ids=(4000807, 4000808, 4000809, 4000810, 4000811, 4000812),
        finish_quest_id=4000752,
        accent="#E6A15C",
        enemy_face="99470001.png",
    ),
    PillarSpec(
        index=3,
        lostbelt="LB3",
        subtitle="Lostbelt No.3",
        name="马亚尔·永恒",
        class_id=5,
        class_label="术阶",
        quest_ids=(4000813, 4000814, 4000815, 4000816, 4000817, 4000818),
        finish_quest_id=4000753,
        accent="#5CD1AE",
        enemy_face="99470101.png",
    ),
    PillarSpec(
        index=4,
        lostbelt="LB4",
        subtitle="Lostbelt No.4",
        name="旋涡·剃刀",
        class_id=6,
        class_label="杀阶",
        quest_ids=(4000819, 4000820, 4000821, 4000822, 4000823, 4000824),
        finish_quest_id=4000754,
        accent="#B887F0",
        enemy_face="99470201.png",
    ),
    PillarSpec(
        index=5,
        lostbelt="LB5",
        subtitle="Lostbelt No.5",
        name="麦哲伦·星路",
        class_id=2,
        class_label="弓阶",
        quest_ids=(4000825, 4000826, 4000827, 4000828, 4000829, 4000830),
        finish_quest_id=4000755,
        accent="#6FA6F7",
        enemy_face="99470301.png",
    ),
    PillarSpec(
        index=6,
        lostbelt="LB6",
        subtitle="Lostbelt No.6",
        name="赛弗特·聚光灯下",
        class_id=1,
        class_label="剑阶",
        quest_ids=(4000831, 4000832, 4000833, 4000834, 4000835, 4000836),
        finish_quest_id=4000756,
        accent="#F0C85B",
        enemy_face="99470401.png",
    ),
    PillarSpec(
        index=7,
        lostbelt="LB7",
        subtitle="Lostbelt No.7",
        name="类星体·创世记",
        class_id=3,
        class_label="枪阶",
        quest_ids=(4000837, 4000838, 4000839, 4000840, 4000841, 4000842),
        finish_quest_id=4000757,
        accent="#EE7682",
        enemy_face="99470501.png",
    ),
    PillarSpec(
        index=8,
        lostbelt="EX",
        subtitle="Lostbelt NO_No.",
        name="M·光谱",
        class_id=28,
        class_label="伪阶",
        quest_ids=(4000843, 4000844, 4000845, 4000846, 4000847, 4000848),
        finish_quest_id=4000758,
        accent="#D188FF",
        enemy_face="99473401.png",
    ),
)


@dataclass(frozen=True)
class PillarProgress:
    spec: PillarSpec
    clears: int
    breakdown: Tuple[Tuple[str, int], ...]
    finished: bool


@dataclass(frozen=True)
class PillarReport:
    name: str
    friend_code: str
    captured_at: str
    pillars: Tuple[PillarProgress, ...]
    total_clears: int
    active_pillars: int
    max_clears: int

    def summary(self) -> str:
        return f"终章空想树讨伐统计：合计 {self.total_clears:,} 次（已讨伐 {self.active_pillars}/8 柱）。"


def build_pillar_report(root: dict) -> PillarReport:
    """从成功的 toplogin 响应提取终章八柱子追忆战（ζ～α）通关次数。"""
    if not any(
        row.get("nid") == "login" and str(row.get("resCode")) in ("0", "00") and not row.get("fail")
        for row in root["response"]
    ):
        raise ValueError("不是成功的 toplogin 响应")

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

    if "serverTime" in cache:
        captured_dt = datetime.fromtimestamp(count(cache, "serverTime"), tz=CHINA_TZ)
    else:
        captured_dt = datetime.now(CHINA_TZ)

    # 与 Chaldea 口径一致：按 userQuest.clearNum 统计各个关卡的通关次数。
    quest_clears: Dict[int, int] = {
        count(row, "questId"): count(row, "clearNum")
        for row in table(cache, "userQuest", "questId")
    }

    pillars: List[PillarProgress] = []
    for spec in FINAL_PILLARS:
        if len(spec.quest_ids) != len(TIER_LABELS):
            raise ValueError(f"柱子关卡定义不完整：{spec.name}")
        tier_counts: List[Tuple[str, int]] = []
        clears = 0
        for label, quest_id in reversed(list(zip(TIER_LABELS, spec.quest_ids))):
            num = quest_clears.get(quest_id, 0)
            if num > 0:
                tier_counts.append((label, num))
                clears += num
        finished = quest_clears.get(spec.finish_quest_id, 0) > 0
        pillars.append(
            PillarProgress(
                spec=spec,
                clears=clears,
                breakdown=tuple(tier_counts),
                finished=finished,
            )
        )

    total_clears = sum(item.clears for item in pillars)
    active_pillars = sum(1 for item in pillars if item.clears > 0)
    max_clears = max((item.clears for item in pillars), default=0)

    return PillarReport(
        name=name,
        friend_code=friend_code,
        captured_at=captured_dt.isoformat(),
        pillars=tuple(pillars),
        total_clears=total_clears,
        active_pillars=active_pillars,
        max_clears=max_clears,
    )
