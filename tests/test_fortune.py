from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import json
import unittest

from gacha import fortune
from test_pool_query import plugin


class FortuneTest(unittest.IsolatedAsyncioTestCase):
    def test_bundled_major_arcana_meanings(self):
        self.assertEqual(fortune.MEANINGS, fortune.ROOT / "res" / "tarot_meanings.json")
        data = json.loads(fortune.MEANINGS.read_text(encoding="utf-8"))
        self.assertEqual(set(data), {str(i) for i in range(22)})
        for card in data.values():
            self.assertTrue(card["name"])
            self.assertTrue(card["info"]["description"])
            self.assertTrue(card["info"]["reverseDescription"])
        self.assertIn("无谓的牺牲", data["12"]["info"]["reverseDescription"])
        self.assertNotIn("无畏的牺牲", data["12"]["info"]["reverseDescription"])

    async def test_account_and_date(self):
        send = AsyncMock()
        bot = SimpleNamespace(ctx=SimpleNamespace(send=send))
        command = plugin.FgoGachaPlugin.cmd_daily_fortune
        with patch.object(plugin, "daily_fortune", return_value=("牌义", "image")) as draw, \
                patch.object(plugin, "datetime") as clock:
            clock.now.return_value.date.return_value = date(2026, 12, 13)
            for stream, group_id in (("group", "98765"), ("private", "")):
                result = await command(bot, stream, "012345", "qq", group_id=group_id)
                self.assertEqual(result, (True, "", True))
                expected = [
                    {"type": "image", "binary_data_base64": "image"},
                    {"type": "text", "content": "\n牌义"},
                ]
                if group_id:
                    expected.insert(0, {"type": "at", "data": {"target_user_id": "12345"}})
                send.hybrid.assert_awaited_with(expected, stream)
                draw.assert_called_with("12345", date(2026, 12, 13))
                clock.now.assert_called_with(plugin.CHINA_TZ)
            await command(bot, "group", "", "qq")
            self.assertEqual(send.hybrid.await_count, 2)
