"""python3 -m unittest discover -s scraper"""
import datetime, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import refresh as R

DAY = datetime.date(2026, 12, 27)
sub = lambda n: f"כולל כפל מבצעים | {n}% הנחה לסטטוס PRO²"

class Vouchers(unittest.TestCase):
    KNOWN = {z: {"percent": 20, "item": i} for i, z in enumerate("ABCDE", 1)}
    def site(self, subs, products=None, total=None, error="No product with id 5"):
        items = [{"id": i, "title": f"שובר {i}", "subtitle": s} for i, s in subs.items()]
        def call(tool, args):
            if tool == "list_category_products":
                return {"structuredContent": {"products": items, "total": len(items) if total is None else total, "total_pages": 1}}
            p = (products or {}).get(args["id"])
            return {"structuredContent": p} if p else {"isError": True, "content": [{"type": "text", "text": error}]}
        return lambda: R.check_vouchers(self.KNOWN, call, 0)
    def test_percent(self):
        self.assertEqual(R.percent({"subtitle": "15% הנחה לבעלי סטטוס PRO²"}), 15)
        self.assertEqual(R.percent({"subtitle": sub("12.5")}), 12.5)
        self.assertIsNone(R.percent({"subtitle": "למימוש בבתי הספא"}))
    def test_no_change(self):
        self.assertEqual(self.site({i: sub(20) for i in range(1, 6)})(), (self.KNOWN, [], []))
    def test_rate_change_and_new_voucher(self):
        out, ch, fl = self.site({**{i: sub(20) for i in range(1, 5)}, 5: sub(15), 9: sub(20)})()
        self.assertEqual((out["E"]["percent"], ch, len(fl)), (15, [("E", 20, 15)], 1))
        self.assertEqual(self.KNOWN["E"]["percent"], 20)
    def test_voucher_no_longer_exists(self):
        self.assertEqual(self.site({i: sub(20) for i in range(1, 5)})()[1], [("E", 20, 0)])
    def test_a_failed_lookup_is_not_a_missing_voucher(self):
        with self.assertRaises(R.Hold): self.site({i: sub(20) for i in range(1, 5)}, error="Internal error")()
    def test_unreadable_voucher_keeps_its_rate(self):
        out, ch, fl = self.site({i: sub(20) for i in range(1, 5)}, {5: {"subtitle": "מבצע"}})()
        self.assertEqual((out["E"]["percent"], ch, len(fl)), (20, [], 1))
    def test_holds(self):
        for bad in ({}, {i: sub(5) for i in range(1, 6)}):
            with self.assertRaises(R.Hold): self.site(bad)()
        with self.assertRaises(R.Hold): self.site({i: sub(20) for i in range(1, 6)}, total=9)()

def place(i, n=None, src="b"):
    return {"n": n or f"עסק {i}", "src": src, "w": f"https://be-plus.co.il/product/{i}", "k": "k"}
def table(*rows):
    return "<table><tr><th>שם</th></tr>" + "".join(f"<tr><td>{n}</td><td><p>x</p></td><td>\n{d} </td></tr>" for n, d in rows) + "</table>"

class BePlus(unittest.TestCase):
    P = [place(i) for i in range(1, 101)] + [place(1, "רשת", "w")]
    def run_(self, ids, left=(("אחר", "01.01.2025"),), pages=None, places=None, archive=None, handled=(), text="<p>x</p>"):
        fetch = lambda u: table(*left) if u == R.BP_LEFT else text if "/product/" in u else "".join(f"<loc>https://be-plus.co.il/product/{i}</loc>" for i in ids)
        return R.check_beplus(places or self.P, archive or {}, DAY, handled, fetch, lambda u: (pages or {}).get(int(u.rsplit("/", 1)[1]), 200), 0)
    def test_nothing_changed(self):
        self.assertEqual(self.run_(range(1, 101)), (self.P, {}, [], [], [], []))
    def test_removed_only_when_its_page_is_gone_too(self):
        r = self.run_(range(3, 101), pages={1: 404, 2: 200})
        self.assertEqual([x[1] for x in r[2]], ["1"]); self.assertEqual(len(r[0]), 100)
        self.assertEqual(r[1]["1"]["place"], self.P[0]); self.assertIn(self.P[-1], r[0])
    def test_a_server_error_removes_nothing(self):
        self.assertEqual(self.run_(range(2, 101), pages={1: 503})[2], [])
    def test_left_list(self):
        r = self.run_(range(1, 101), left=[("עסק 5", "20.08.2025"), ("עסק 6", "12.01.2027")])
        self.assertEqual(([x[1] for x in r[2]], r[5]), (["5"], ["עסק 5 | 2025-08-20"]))
    def test_same_name_other_business(self):  # its page does not have the description from the list
        r = self.run_(range(1, 101), left=[("עסק 5", "20.08.2025")], text="<p>משהו אחר</p>")
        self.assertEqual((r[2], len(r[4])), ([], 1))
    def test_row_that_was_handled_is_not_used_again(self):
        r = self.run_(range(1, 101), left=[("עסק 5", "20.08.2025")], handled=["עסק 5 | 2025-08-20", "ישן | 2020-01-01"])
        self.assertEqual((r[2], r[4], r[5]), ([], [], ["עסק 5 | 2025-08-20"]))
    def test_shared_name_is_flagged_not_removed(self):
        r = self.run_([*range(1, 101), 200], left=[("עסק 5", "20.08.2025")], places=self.P + [place(200, "עסק 5")])
        self.assertEqual((r[2], len(r[4])), ([], 1))
    def test_returns_with_its_checked_data(self):
        arc = {"1": {"reason": "", "date": "", "page_gone": True, "place": self.P[0]}, "2": {"reason": "", "date": "", "page_gone": False, "place": self.P[1]}}
        kept, arc, _, ret, *_ = self.run_(range(1, 101), places=self.P[2:], archive=arc)
        self.assertEqual(([r[1] for r in ret], list(arc)), (["1"], ["2"])); self.assertIn(self.P[0], kept)
    def test_holds(self):
        for ids, left in ((range(1, 60), None), ([], None), (range(1, 101), ())):
            with self.assertRaises(R.Hold): self.run_(ids, **({} if left is None else {"left": left}))

if __name__ == "__main__":
    unittest.main()
