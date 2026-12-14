import unittest
from datetime import date

from kompas.sources.euronext import IWDA, close_on_or_before, history_url, parse_history

CSV = '''﻿"Historical Data"
"From 2026-12-04 to 2026-12-11"
IE00B4L5Y983
Date;Open;High;Low;Last;Close;"Number of Shares";"Number of Trades";Turnover
11/12/2026;124.50;126.68;123.97;126.68;126.68;128375;3646;16042568;124.966453
10/12/2026;127.73;129.01;126.94;127.03;127.03;140993;1778;17997162;127.645785
04/12/2026;129.78;130.69;129.43;129.65;129.65;70505;1715;9170364;130.1
'''


class TestEuronext(unittest.TestCase):
    def test_parse_and_pick(self):
        s = parse_history(CSV)
        self.assertEqual(s[date(2026, 12, 11)], 126.68)
        self.assertEqual(len(s), 3)
        # Sunday 6/12 -> Friday 4/12
        self.assertEqual(close_on_or_before(s, date(2026, 12, 6)), (date(2026, 12, 4), 129.65))
        self.assertIsNone(close_on_or_before(s, date(2026, 12, 1)))

    def test_url(self):
        u = history_url(*IWDA, "2026-11-20", "2026-12-11")
        self.assertIn("IE00B4L5Y983-XAMS", u)
        self.assertIn("startdate=2026-11-20", u)


if __name__ == "__main__":
    unittest.main()
