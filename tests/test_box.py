"""从者图鉴的正式持有与冠位实例判定。"""
from pathlib import Path
from PIL import Image, ImageDraw
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gacha.box import build_box_cards, owned_servants
from gacha.box_image import _grand_portrait


def card(instance: int, servant: int, status: int | str | None, np_level: int = 1) -> dict:
    return {"id": instance, "svtId": servant, "status": status, "treasureDeviceLv1": np_level,
            "lv": 90, "limitCount": 4, "skillLv1": 10, "skillLv2": 10, "skillLv3": 10}


class BoxOwnershipTests(unittest.TestCase):
    def test_excludes_withdrawn_but_keeps_owned_cards_with_other_flags(self):
        inventory = [card(1, 500300, "22"), card(2, 100100, 17), card(3, 800100, 144)]
        storage = [card(4, 100200, 5), card(5, 100300, None), card(6, 100500, "16")]
        cache = {"replaced": {"userSvt": inventory, "userSvtStorage": storage}}
        self.assertEqual({row["id"] for row in owned_servants({"cache": cache})}, {2, 3, 5, 6})

    def test_permanent_copy_survives_filter_before_duplicate_selection(self):
        withdrawn = card(1, 500300, 22, np_level=5)
        permanent = card(2, 500300, 16)
        cache = {"replaced": {"userSvt": [withdrawn], "userSvtStorage": [permanent]}}
        index = {500300: {"type": "normal", "collectionNo": 62, "classId": 5}}
        cards = build_box_cards(cache, owned_servants({"cache": cache}), index)
        self.assertEqual([(entry.number, entry.np_level) for entry in cards], [(62, 1)])

    def test_grand_assignment_selects_the_actual_copy(self):
        normal = card(1, 100100, 0, np_level=5)
        grand = card(2, 100100, 0, np_level=2)
        grand["lv"] = 108
        cache = {
            "replaced": {"userSvt": [normal, grand], "userSvtGrand": [{"grandGraphId": 1, "userSvtId": "2"}]},
            "updated": {"userSvtGrand": [{"grandGraphId": 1, "userSvtId": "1"}]},
        }
        index = {100100: {"type": "normal", "collectionNo": 2, "classId": 1}}

        cards = build_box_cards(cache, owned_servants({"cache": cache}), index)

        self.assertEqual([(entry.is_grand, entry.np_level, entry.level) for entry in cards], [(True, 2, 108)])

    def test_grand_flag_is_used_only_when_assignment_table_is_missing(self):
        owned = [dict(card(1, 100100, 0), grandSvt="1")]
        index = {100100: {"type": "normal", "collectionNo": 2, "classId": 1}}
        self.assertTrue(build_box_cards({}, owned, index)[0].is_grand)
        self.assertFalse(build_box_cards({"replaced": {"userSvtGrand": []}}, owned, index)[0].is_grand)

    def test_grand_badge_preserves_portrait_through_transparent_pixels(self):
        original = Image.new("RGBA", (132, 144), "gold")
        clean = Image.new("RGBA", (128, 128), "red")
        badge = Image.new("RGBA", (40, 40))
        ImageDraw.Draw(badge).rectangle((16, 16, 23, 23), fill="white")
        badge.putpixel((38, 19), (255, 255, 255, 255))

        result = _grand_portrait(original, clean, badge)

        self.assertEqual(result.getpixel((19, 19)), (255, 255, 255, 255))
        self.assertEqual(result.getpixel((38, 19)), (255, 255, 255, 255))
        self.assertEqual(result.getpixel((12, 17)), (255, 0, 0, 255))
        self.assertEqual(result.getpixel((45, 20)), (255, 215, 0, 255))
