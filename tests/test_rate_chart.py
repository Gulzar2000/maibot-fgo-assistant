"""历史迁移、局部坐标与 QQ 图文发送的离线验证。"""
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from PIL import Image, ImageDraw
import asyncio
import base64
import unittest

from test_pool_query import plugin
from test_pool_query import ROOT
from gacha.rate_mascot import CONTEXT_MASCOTS, load_mascot
from gacha.rate_quips import QUIPS
from gacha.rate_chart import draw_bounds, history_points, render_rate_chart


class RateChartTests(unittest.TestCase):
    def test_mascots_cover_quip_categories_and_load_visible_transparent_sprites(self):
        self.assertEqual(set(CONTEXT_MASCOTS), set(QUIPS))
        cases = [[(1000, stars)] for stars in (15, 12, 11, 9, 8)]
        cases.append([(1000, 15), (1000, 16)])
        for case in cases:
            points = [{"total_draws": draws, "ssr_count": stars} for draws, stars in case]
            with self.subTest(case=case):
                sprite = load_mascot(ROOT / "res" / "rate_chart", points)
                self.assertEqual(sprite.mode, "RGBA")
                self.assertIsNotNone(sprite.getbbox())
                self.assertEqual(sprite.getextrema()[3], (0, 255))
                if case in [[(1000, 12)], [(1000, 9)], [(1000, 8)], [(1000, 15), (1000, 16)]]:
                    self.assertGreater(sprite.height, sprite.width * 1.15)

    def test_rate_chart_draws_straight_polyline_without_interpolation(self):
        points = [
            {"day": "2026-11-01", "total_draws": 100, "ssr_count": 1},
            {"day": "2026-11-02", "total_draws": 200, "ssr_count": 4},
            {"day": "2026-11-03", "total_draws": 300, "ssr_count": 2},
            {"day": "2026-11-04", "total_draws": 450, "ssr_count": 6},
        ]
        line_calls = []
        original_line = ImageDraw.ImageDraw.line

        def record_line(draw_self, xy, *args, **kwargs):
            line_calls.append((list(xy), kwargs))
            return original_line(draw_self, xy, *args, **kwargs)

        with patch.object(ImageDraw.ImageDraw, "line", record_line):
            encoded = render_rate_chart(points)

        with Image.open(BytesIO(base64.b64decode(encoded))) as image:
            self.assertEqual(image.size, (800, 520))

        polyline_calls = [xy for xy, kwargs in line_calls if kwargs.get("fill") == "#ce755f"]
        self.assertEqual(len(polyline_calls), 1)
        self.assertEqual(len(polyline_calls[0]), len(points))

        repeated = [points[0], points[0], points[1], {"day": "2026-11-05", "total_draws": 150, "ssr_count": 2}]
        with Image.open(BytesIO(base64.b64decode(render_rate_chart(repeated)))) as image:
            self.assertEqual(image.size, (800, 520))

    def test_legacy_point_is_preserved_and_not_aliased(self):
        old = {"day": "2026-11-07", "total_draws": 4919, "ssr_count": 55, "estimated": True}
        entry = {"summary": old}
        points = history_points(entry)
        self.assertEqual(points, [old])
        points[0]["ssr_count"] = 56
        self.assertEqual(old["ssr_count"], 55)
        self.assertEqual(history_points({"summary": old, "snapshots": [old, old]}), [old, old])

    def test_single_and_multiple_points_render_with_local_x_range(self):
        first = {"day": "2026-11-07", "total_draws": 4919, "ssr_count": 55, "estimated": True}
        second = {**first, "total_draws": 5029, "ssr_count": 57}
        for points in ([first], [first, first, second], [second, first]):
            low, high = draw_bounds([p["total_draws"] for p in points])
            self.assertGreater(low, 4900)
            self.assertGreater(high, max(p["total_draws"] for p in points))
            with Image.open(BytesIO(base64.b64decode(render_rate_chart(points)))) as image:
                self.assertEqual(image.size, (800, 520))

    def test_success_sends_text_and_image_together_prompt_sends_only_text(self):
        async def run():
            send = SimpleNamespace(text=AsyncMock(return_value=True), hybrid=AsyncMock(return_value=True))
            fake = SimpleNamespace(ctx=SimpleNamespace(send=send))
            await plugin.FgoGachaPlugin._send_capture_report(fake, plugin.CaptureReport("report", "png"), "stream")
            send.hybrid.assert_awaited_once_with([
                {"type": "text", "content": "report"},
                {"type": "image", "binary_data_base64": "png"},
            ], "stream")
            await plugin.FgoGachaPlugin._send_capture_report(fake, "confirm", "stream")
            send.text.assert_awaited_once_with("confirm", "stream")
        asyncio.run(run())
