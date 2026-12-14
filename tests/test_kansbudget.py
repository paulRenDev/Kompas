import unittest

from kompas.core.kansbudget import (MAX_LINES, START_SHARE, Gok, budget_share, horizon_passed, lapsed,
                                    validate_gok, worst_case_share)
from kompas.core.profile import PAIN_LIMIT
from kompas.db.kompas_db import gok_doc

# Ten euros short of 8,000 over eight lines, like a small portfolio.
WALLET = {"IWDA": 3930.0, "IWVL": 1170.0, "NUCL": 630.0, "HLTW": 595.0, "COSW": 565.0,
          "INRE": 455.0, "GOLD": 410.0, "CEBS": 280.0}


def _gok(**o):
    d = dict(ticker="ASML", name="ASML (Euronext Amsterdam)", is_fund=False,
             thesis="Kwaliteit in de uitverkoop: 20% onder de eerste call.", kill_trigger="Slot onder het dieptepunt van november.",
             horizon_until="2027-06-14", opened_at="2026-12-14T07:00:00+00:00", call_ref="2026-12-14t07-00-00-00-00",
             on_watchlist=True)
    d.update(o)
    return Gok(**d)


class TestKansbudget(unittest.TestCase):
    def test_worst_case_fits_the_pain_limit(self):
        self.assertAlmostEqual(worst_case_share(START_SHARE), 0.05)
        self.assertLess(worst_case_share(0.15), PAIN_LIMIT)

    def test_a_complete_gok_on_the_watchlist_passes(self):
        r = validate_gok(_gok(), [], WALLET, 400.0)
        self.assertTrue(r.ok, r.errors)

    def test_doc_path_and_refusal(self):
        doc = gok_doc(_gok(), [], WALLET, 400.0, START_SHARE)
        self.assertEqual(doc["path"], "gokken/ASML-2026-12-14")
        self.assertEqual(doc["status"], "voorgesteld")
        with self.assertRaises(ValueError):
            gok_doc(_gok(thesis=""), [], WALLET, 400.0, START_SHARE)

    def test_thesis_kill_trigger_and_horizon_are_required(self):
        self.assertFalse(validate_gok(_gok(kill_trigger=""), [], WALLET, 400.0).ok)
        self.assertFalse(validate_gok(_gok(horizon_until="2027-01-15"), [], WALLET, 400.0).ok)  # one month
        self.assertFalse(validate_gok(_gok(horizon_until="2028-06-15"), [], WALLET, 400.0).ok)  # 18 months

    def test_off_watchlist_needs_a_reason(self):
        self.assertFalse(validate_gok(_gok(on_watchlist=False), [], WALLET, 400.0).ok)
        self.assertTrue(validate_gok(_gok(on_watchlist=False, why_not_watchlist="geen watchlistnaam dekt defensie"),
                                     [], WALLET, 400.0).ok)

    def test_at_most_two_open(self):
        open_ = [{"ticker": "SAAB-B", "status": "voorgesteld"}, {"ticker": "SU", "status": "gekocht"}]
        self.assertTrue(any("hoogstens 2" in e for e in validate_gok(_gok(), open_, WALLET, 400.0).errors))
        closed = [{"ticker": "SU", "status": "gesloten"}]
        self.assertTrue(validate_gok(_gok(), closed, WALLET, 400.0).ok)

    def test_budget_counts_bought_gokken(self):
        w = dict(WALLET, SU=500.0)
        open_ = [{"ticker": "SU", "status": "gekocht"}]
        self.assertTrue(any("kansbudget" in e for e in validate_gok(_gok(), open_, w, 400.0).errors))
        self.assertTrue(validate_gok(_gok(), open_, w, 300.0).ok)

    def test_no_splintering_past_max_lines(self):
        w = dict(WALLET, A=1.0, B=1.0)
        self.assertEqual(len(w), MAX_LINES)
        self.assertTrue(any("posities" in e for e in validate_gok(_gok(), [], w, 400.0).errors))
        self.assertTrue(validate_gok(_gok(ticker="NUCL"), [], w, 400.0).ok)  # adding to a held line

    def test_lapse_and_horizon(self):
        self.assertTrue(lapsed({"status": "voorgesteld", "opened_at": "2026-12-01T07:00:00+00:00"}, "2026-12-14"))
        self.assertFalse(lapsed({"status": "gekocht", "opened_at": "2026-12-01T07:00:00+00:00"}, "2026-12-14"))
        self.assertTrue(horizon_passed({"status": "gekocht", "horizon_until": "2026-12-13"}, "2026-12-14"))

    def test_budget_follows_the_evidence(self):
        self.assertEqual(budget_share([-10.0, -5.0], "2026-12-14", "2027-01-15"), START_SHARE)  # too early
        self.assertEqual(budget_share([-10.0], "2026-12-14", "2027-04-15"), START_SHARE)  # too few
        self.assertEqual(budget_share([-10.0, -5.0], "2026-12-14", "2027-04-15"), 0.05)
        self.assertEqual(budget_share([8.0, 1.0], "2026-12-14", "2027-04-15"), 0.15)
        self.assertEqual(budget_share([3.0, -3.0], "2026-12-14", "2027-04-15"), START_SHARE)


if __name__ == "__main__":
    unittest.main()
