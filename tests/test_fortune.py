from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import unittest

from test_pool_query import plugin


class FortuneTest(unittest.IsolatedAsyncioTestCase):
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
