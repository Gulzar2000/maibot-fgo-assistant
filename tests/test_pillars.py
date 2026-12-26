"""终章八柱子讨伐统计测试：使用合成数据与本地现存 toplogin 快照，不发起真实抓包。"""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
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
from gacha.pillars import build_pillar_report
from gacha.pillar_image import render_pillar_report

LOCAL_SNAPSHOT = Path(
    r"C:\Users\erwub\AppData\Local\FGO-Capture-Kit\userdata\toplogin\toplogin_CN_Android_20261226_110410.json"
)


def make_synthetic_toplogin() -> dict:
    root = deepcopy(TOP)
    root["cache"]["serverTime"] = 1798254000
    tables = root["cache"]["replaced"]
    tables["userGame"][0].update(name="藤丸立香", friendCode="001234567")
    tables["userQuest"] = [
        # 大蛇·冻土：α=10, β=2, 决断战=1（决断战不计入 clears，仅标记 finished）
        {"questId": "4000806", "clearNum": "10"},
        {"questId": "4000805", "clearNum": "2"},
        {"questId": "4000751", "clearNum": "1"},
        # 阔边帽·默示录：仅完成决断战，追忆战 0 次
        {"questId": "4000752", "clearNum": "1"},
        # M·光谱：ζ=3
        {"questId": "4000843", "clearNum": "3"},
        # 其他无关关卡
        {"questId": "1000000", "clearNum": "999"},
    ]
    return root


class PillarTests(unittest.IsolatedAsyncioTestCase):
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

    def test_synthetic_sums_tiers_and_excludes_finish_quest(self):
        report = build_pillar_report(make_synthetic_toplogin())
        self.assertEqual(report.name, "藤丸立香")
        self.assertEqual(report.friend_code, "001234567")
        self.assertEqual([p.clears for p in report.pillars], [12, 0, 0, 0, 0, 0, 0, 3])
        self.assertEqual(report.total_clears, 15)
        self.assertEqual(report.active_pillars, 2)
        self.assertEqual(report.max_clears, 12)
        # 校验难度明细顺序为 α -> ζ 且决断战标记正确
        self.assertEqual(report.pillars[0].breakdown, (("α", 10), ("β", 2)))
        self.assertTrue(report.pillars[0].finished)
        self.assertEqual(report.pillars[1].breakdown, ())
        self.assertTrue(report.pillars[1].finished)
        self.assertEqual(report.pillars[7].breakdown, (("ζ", 3),))
        self.assertFalse(report.pillars[7].finished)

    def test_invalid_toplogin_raises_value_error(self):
        bad = make_synthetic_toplogin()
        bad["response"][0]["fail"] = {"detail": "error"}
        with self.assertRaises(ValueError):
            build_pillar_report(bad)

    def test_local_snapshot_counts_and_renders_valid_png(self):
        if not LOCAL_SNAPSHOT.is_file():
            self.skipTest(f"本地快照不存在：{LOCAL_SNAPSHOT}")
        data = json.loads(LOCAL_SNAPSHOT.read_text(encoding="utf-8"))
        report = build_pillar_report(data)
        self.assertEqual([p.clears for p in report.pillars], [772, 0, 318, 98, 282, 322, 550, 0])
        self.assertEqual(report.total_clears, 2342)
        self.assertEqual(report.active_pillars, 6)
        self.assertEqual(report.max_clears, 772)

        image_b64 = render_pillar_report(report, str(ROOT / "res"))
        with Image.open(BytesIO(base64.b64decode(image_b64))) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.width, 1080)
            image.verify()

    async def test_command_captures_once_clears_credentials_and_sends_hybrid_png(self):
        instance = plugin.FgoGachaPlugin()
        store = plugin.AccountStore(self.store.directory, self.store.profile_dir, self.store.metadata)
        store.client = self.store.client
        instance._accounts = store
        send = SimpleNamespace(text=AsyncMock(return_value=True), hybrid=AsyncMock(return_value=True))
        instance._set_context(SimpleNamespace(send=send))
        saved = {"server": "android", "user": self.credentials()}
        with patch.object(store, "load", return_value=saved):
            self.assertEqual(await instance.cmd_pillars("stream", "12345678", "qq"), (True, "", True))
            await asyncio.gather(*instance._account_jobs.values())
        self.client.toplogin.assert_called_once()
        self.assertEqual(saved["user"], {})
        send.hybrid.assert_awaited_once()
        segments, stream_id = send.hybrid.await_args.args
        self.assertEqual(stream_id, "stream")
        self.assertEqual(segments[0]["content"], "终章空想树讨伐统计：合计 15 次（已讨伐 2/8 柱）。")
        with Image.open(BytesIO(base64.b64decode(segments[1]["binary_data_base64"]))) as image:
            self.assertEqual(image.format, "PNG")
            image.verify()
