"""冠位从者与钻研战统计测试：使用合成数据与本地现存 toplogin 快照，不发起真实抓包。"""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Tuple
from unittest.mock import AsyncMock, MagicMock, patch
from PIL import Image
import asyncio
import base64
import json
import tempfile
import unittest

from test_accounts import TOP
from test_pool_query import ROOT, plugin
from gacha.accounts import AccountStore
from gacha.box import load_box_index
from gacha.grand import build_grand_report, extract_grand_ids, load_equip_index
from gacha.grand_image import render_grand_report

LOCAL_SNAPSHOT = Path(
    r"C:\Users\erwub\AppData\Local\FGO-Capture-Kit\userdata\toplogin\toplogin_CN_Android_20261226_172228.json"
)
SYNTHETIC_SVT_INDEX = {
    103700: {
        "id": 103700, "collectionNo": 234, "name": "红阎魔",
        "classId": 1, "rarity": 5, "face": "https://example.invalid/svt234.png",
    },
    4000100: {
        "id": 4000100, "collectionNo": 444, "name": "Ｕ－奥尔加玛丽",
        "classId": 40, "rarity": 5, "face": "https://example.invalid/svt444.png",
    },
}
SYNTHETIC_EQUIP_INDEX = {
    9401970: {
        "id": 9401970, "collectionNo": 330, "name": "迦勒底午餐时光",
        "face": "https://example.invalid/ce330.png",
    },
    9303530: {
        "id": 9303530, "collectionNo": 935, "name": "面容如春",
        "face": "https://example.invalid/ce935.png",
    },
    9403520: {
        "id": 9403520, "collectionNo": 910, "name": "迦勒底午茶时光",
        "face": "https://example.invalid/ce910.png",
    },
}


def make_synthetic_toplogin() -> dict:
    root = deepcopy(TOP)
    root["cache"]["serverTime"] = 1798276950
    tables = root["cache"]["replaced"]
    tables["userGame"][0].update(name="藤丸立香", friendCode="001234567")
    tables["userQuest"] = [
        # 剑士 Ⅶ 有两个别名 ID，clearNum 镜像为 15，必须取 max 而非 30。
        {"questId": "94145407", "clearNum": "15"},
        {"questId": "94145437", "clearNum": "15"},
        {"questId": "94145410", "clearNum": "1"},
        # 剑士低难度 Ⅵ 不应计入统计。
        {"questId": "94145406", "clearNum": "99"},
        # 额外职阶Ⅰ 双分支：火Ⅶ=20（镜像ID取max）、地Ⅶ=5
        {"questId": "94148907", "clearNum": "20"},
        {"questId": "94148937", "clearNum": "20"},
        {"questId": "94148917", "clearNum": "5"},
        {"questId": "94148947", "clearNum": "5"},
        # 额外职阶Ⅱ 仅水Ⅶ=7
        {"questId": "94149017", "clearNum": "7"},
    ]
    tables["userSvtGrand"] = [
        {
            "grandGraphId": "10001",
            "svtId": "103700",
            "lv": "120",
            "treasureDeviceLv": "2",
            "skillLv1": "10",
            "skillLv2": "10",
            "skillLv3": "10",
            "equipTarget1": {"svtId": "9401970", "lv": "100", "limitCount": "4"},
            "equipTarget2": {"svtId": "9303530", "lv": "80", "limitCount": "4"},
            "equipTarget3": None,
            "script": [],
        },
        {
            "grandGraphId": "10009",
            "svtId": "4000100",
            "lv": "120",
            "treasureDeviceLv": "5",
            "skillLv1": "10",
            "skillLv2": "10",
            "skillLv3": "10",
            "equipTarget1": {"svtId": "9401970", "lv": "100", "limitCount": "4"},
            "equipTarget2": {"svtId": "9303530", "lv": "80", "limitCount": "4"},
            "equipTarget3": {"svtId": "9403520", "lv": "15", "limitCount": "4"},
            "script": {"equipTarget2SkillChange": 1},
        },
    ]
    return root


def make_placeholder_images(directory: Path) -> Tuple[dict, dict, dict]:
    svt_path = directory / "svt.png"
    face_path = directory / "face.png"
    ce_path = directory / "ce.png"
    Image.new("RGBA", (132, 144), (40, 80, 140, 255)).save(svt_path)
    Image.new("RGBA", (128, 128), (60, 100, 160, 255)).save(face_path)
    Image.new("RGBA", (128, 140), (160, 120, 60, 255)).save(ce_path)
    return (
        {234: svt_path, 444: svt_path},
        {234: face_path, 444: face_path},
        {330: ce_path, 935: ce_path, 910: ce_path},
    )


class GrandTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)
        self.store = AccountStore(
            self.path / "bindings",
            self.path / "private",
            ROOT / "res/gacha_metadata_cn.json",
        )
        self.client = SimpleNamespace(
            server="android",
            toplogin=MagicMock(return_value=make_synthetic_toplogin()),
        )
        self.store.client = MagicMock(return_value=self.client)

    def credentials(self):
        return {"uid": "1", "access_key": "synthetic"}

    def test_synthetic_deduplicates_aliases_and_parses_equips(self):
        root = make_synthetic_toplogin()
        svt_ids, eq_ids = extract_grand_ids(root)
        self.assertEqual(svt_ids, [103700, 4000100])
        self.assertEqual(set(eq_ids), {9401970, 9303530, 9403520})

        report = build_grand_report(root, SYNTHETIC_SVT_INDEX, SYNTHETIC_EQUIP_INDEX)
        self.assertEqual(report.master_name, "藤丸立香")
        self.assertEqual(report.uid, "001234567")
        self.assertEqual(report.appointed_count, 2)
        self.assertEqual([s.total_clears for s in report.slots], [15, 0, 0, 0, 0, 0, 0, 25, 7])
        self.assertEqual(report.total_clears, 47)
        self.assertTrue(report.slots[0].certified)
        self.assertFalse(report.slots[1].certified)

        # 剑士槽位：无羁绊切换，3 号礼装为空
        saber = report.slots[0].servant
        self.assertIsNotNone(saber)
        self.assertFalse(saber.bond_skill_changed)
        self.assertIsNotNone(saber.equips[0])
        self.assertIsNotNone(saber.equips[1])
        self.assertIsNone(saber.equips[2])

        # 额外职阶Ⅰ 双分支
        self.assertEqual(
            [(b.label, b.clears) for b in report.slots[7].branches],
            [("火Ⅶ", 20), ("地Ⅶ", 5)],
        )
        # 额外职阶Ⅱ 兽阶 40 + 羁绊技能切换
        ex2 = report.slots[8].servant
        self.assertIsNotNone(ex2)
        self.assertEqual(ex2.class_id, 40)
        self.assertTrue(ex2.bond_skill_changed)
        self.assertEqual(ex2.equips[2].number, 910)

    def test_invalid_toplogin_raises_value_error(self):
        bad = make_synthetic_toplogin()
        bad["response"][0]["fail"] = {"detail": "error"}
        with self.assertRaises(ValueError):
            build_grand_report(bad, SYNTHETIC_SVT_INDEX, SYNTHETIC_EQUIP_INDEX)

    def test_render_smoke_synthetic(self):
        report = build_grand_report(make_synthetic_toplogin(), SYNTHETIC_SVT_INDEX, SYNTHETIC_EQUIP_INDEX)
        svt_art, grand_faces, ce_art = make_placeholder_images(self.path)
        image_b64 = render_grand_report(report, str(ROOT / "res"), svt_art, grand_faces, ce_art)
        with Image.open(BytesIO(base64.b64decode(image_b64))) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.width, 1440)
            image.verify()

    def test_local_snapshot_counts(self):
        if not LOCAL_SNAPSHOT.is_file():
            self.skipTest(f"本地快照不存在：{LOCAL_SNAPSHOT}")
        data = json.loads(LOCAL_SNAPSHOT.read_text(encoding="utf-8"))
        svt_ids, eq_ids = extract_grand_ids(data)
        servant_index = load_box_index(self.path / "box_servants_cn.json", svt_ids)
        equip_index = load_equip_index(self.path / "grand_equips_cn.json", eq_ids)
        report = build_grand_report(data, servant_index, equip_index)
        self.assertEqual(report.appointed_count, 9)
        self.assertEqual(
            [s.total_clears for s in report.slots],
            [204, 126, 386, 199, 768, 202, 361, 471, 358],
        )
        self.assertEqual(report.total_clears, 3075)
        self.assertEqual(
            [(b.label, b.clears) for b in report.slots[7].branches],
            [("火Ⅶ", 411), ("地Ⅶ", 60)],
        )
        self.assertEqual(
            [(b.label, b.clears) for b in report.slots[8].branches],
            [("风Ⅶ", 1), ("水Ⅶ", 357)],
        )

    async def test_command_clears_credentials_and_sends_hybrid_png(self):
        instance = plugin.FgoGachaPlugin()
        store = plugin.AccountStore(self.store.directory, self.store.profile_dir, self.store.metadata)
        instance._accounts = store
        instance._icon_dir = str(self.path / "icons")
        send = SimpleNamespace(text=AsyncMock(return_value=True), hybrid=AsyncMock(return_value=True))
        instance._set_context(SimpleNamespace(send=send, paths=SimpleNamespace(data_dir=str(self.path))))

        report = build_grand_report(make_synthetic_toplogin(), SYNTHETIC_SVT_INDEX, SYNTHETIC_EQUIP_INDEX)
        svt_art, grand_faces, ce_art = make_placeholder_images(self.path)
        fake_index = {
            "svt": {"234": {"url": "u", "star": 5}, "444": {"url": "u", "star": 5}},
            "ce": {"330": {"url": "u", "star": 5}, "935": {"url": "u", "star": 4}, "910": {"url": "u", "star": 5}},
        }
        saved = {"server": "android", "user": self.credentials()}
        with (
            patch.object(store, "load", return_value=saved),
            patch.object(store, "query_grand", return_value=report) as mock_query,
            patch.object(plugin, "load_thumbnail_index", AsyncMock(return_value=fake_index)),
            patch.object(plugin, "load_framed_servant", AsyncMock(side_effect=lambda n, *_: svt_art[int(n)])),
            patch.object(plugin, "load_grand_face", AsyncMock(side_effect=lambda n, *_: grand_faces[int(n)])),
            patch.object(plugin, "download_result_card", AsyncMock(return_value=True)),
            patch.object(plugin, "result_card_path", side_effect=lambda _, __, n: ce_art[int(n)]),
        ):
            self.assertEqual(await instance.cmd_grand("stream", "12345678", "qq"), (True, "", True))
            await asyncio.gather(*instance._account_jobs.values())

        mock_query.assert_called_once()
        self.assertEqual(saved["user"], {})
        send.hybrid.assert_awaited_once()
        segments, stream_id = send.hybrid.await_args.args
        self.assertEqual(stream_id, "stream")
        self.assertIn("已戴冠 2/9", segments[0]["content"])
        self.assertIn("47 场", segments[0]["content"])
        with Image.open(BytesIO(base64.b64decode(segments[1]["binary_data_base64"]))) as image:
            self.assertEqual(image.format, "PNG")
            image.verify()
