import unittest

from kompas.core.call_guard import (CallGuard, theme_errors, core_default_errors, guard_errors, playbook_blocks, playbook_warnings,
                                    prior_attempts, trading_days_until, wait_errors, wait_streak_days)

FED = {"key": "fed_verhoogt_harder", "status": "actief",
       "protect": [{"action": "mijd", "what": "NUCL", "why": "rente"}], "opportunity": []}
CALLS = [{"subject": "NUCL — VanEck", "observed_at": "2026-09-28T16:16:00+00:00"},
         {"subject": "IWDA", "observed_at": "2026-09-30T17:25:00+00:00"},
         {"subject": "NUCL — VanEck", "observed_at": "2026-10-04T07:40:00+00:00"},
         {"subject": "WIRE", "observed_at": "2026-10-05T07:40:00+00:00"},
         {"subject": "VanEck Uranium (NUCL, Parijs)", "observed_at": "2026-11-08T07:05:00+00:00"},
         {"subject": "ENR", "observed_at": "2026-11-11T07:15:00+00:00"}]

EARNED = [1.0, 1.0, 1.0]  # theme_gaps good enough to lift the theme-fund rule


def _g(**o):
    d = dict(ticker="NUCL", is_fund=True, dip_call=True, floor_days=0, floor_source="",
             thesis_share=0.55, look_through="uranium 55%; de rest zijn reactorbouwers op AI-sentiment (factsheet 30/9)")
    d.update(o)
    return CallGuard(**d)


class TestCallGuard(unittest.TestCase):
    def test_playbook_mijd_blocks(self):
        self.assertEqual(playbook_blocks("NUCL", [FED]), ["fed_verhoogt_harder"])
        self.assertEqual(playbook_blocks("IWDA", [FED]), [])
        self.assertEqual(playbook_blocks("NUCL", [dict(FED, status="voorbij")]), [])

    def test_nucl_on_13_11_would_have_been_stopped(self):
        errs = guard_errors(_g(), [FED], CALLS, "2026-11-13")
        self.assertTrue(any("mijd" in e for e in errs))
        self.assertTrue(any("vallend mes" in e for e in errs))
        self.assertTrue(any("scorekaart" in e for e in errs))

    def test_floor_or_resolved_cause_clears_the_knife(self):
        self.assertFalse(any("vallend mes" in e for e in guard_errors(_g(floor_days=5, floor_source="Mila, dagchart"), [], [], "2026-11-13")))
        self.assertFalse(any("vallend mes" in e for e in guard_errors(_g(drop_reason_resolved="Key Lake herstart, Cameco 1/12"), [], [], "2026-11-13")))

    def test_fund_needs_look_through(self):
        self.assertTrue(guard_errors(_g(dip_call=False, thesis_share=None, look_through=""), [], [], "2026-11-13"))
        self.assertFalse(guard_errors(_g(dip_call=False), [], [], "2026-11-13", EARNED))

    def test_prior_attempts_excludes_the_running_idea(self):
        # 13/11, a new NUCL idea: 28/9, 4/10 and 8/11 came before it.
        self.assertEqual(len(prior_attempts("NUCL", CALLS, "2026-11-13")), 3)
        # 9/11, while the 8/11 idea is still the running one: only 28/9 and 4/10.
        self.assertEqual(prior_attempts("NUCL", CALLS[:5], "2026-11-09"),
                         ["2026-09-28T16:16:00+00:00", "2026-10-04T07:40:00+00:00"])


class TestSingleStocksOnlyAsGok(unittest.TestCase):
    def test_new_single_stock_outside_the_kansbudget_rejected(self):
        g = CallGuard(ticker="CMBT", is_fund=False, dip_call=False, action="nieuwe_positie")
        self.assertTrue(any("kansbudget" in e for e in guard_errors(g, [], [], "2026-12-04")))

    def test_ban_lifted_14_12_a_single_stock_may_be_a_gok(self):
        g = CallGuard(ticker="ASML", is_fund=False, dip_call=False, action="nieuwe_positie", gok=True)
        self.assertEqual(guard_errors(g, [], [], "2026-12-15"), [])

    def test_a_gok_still_needs_a_floor_after_a_drop(self):
        g = CallGuard(ticker="ASML", is_fund=False, dip_call=True, action="nieuwe_positie", gok=True)
        self.assertTrue(any("vallend mes" in e for e in guard_errors(g, [], [], "2026-12-15")))

    def test_new_fund_needs_a_gap(self):
        g = CallGuard(ticker="WIRE", is_fund=True, dip_call=False, action="nieuwe_positie",
                      thesis_share=0.9, look_through="netten 90% (factsheet)")
        self.assertTrue(any("gat" in e or "thema" in e for e in guard_errors(g, [], [], "2026-12-04")))
        ok = CallGuard(ticker="WIRE", is_fund=True, dip_call=False, action="nieuwe_positie",
                       thesis_share=0.9, look_through="netten 90% (factsheet)", theme_gap="stroomnetten: geen positie dekt ze")
        self.assertEqual(guard_errors(ok, [], [], "2026-12-04", EARNED), [])

    def test_adding_to_a_held_theme_fund_is_fine_once_the_scorecard_allows_it(self):
        g = CallGuard(ticker="CEBS", is_fund=True, dip_call=False, thesis_share=0.95, look_through="kopermijnen 95% (factsheet)")
        self.assertEqual(guard_errors(g, [], [], "2026-12-04", EARNED), [])
        self.assertTrue(guard_errors(g, [], [], "2026-12-31"))


class TestWaitLimit(unittest.TestCase):
    def _wacht(self, day):
        return {"subject": None, "observed_at": f"2026-12-{day:02d}T07:00:00+00:00", "capital_view": {"action": "wacht"}}

    def test_naderend_warns_but_does_not_block(self):
        pb = [dict(FED, status="naderend")]
        self.assertEqual(playbook_blocks("NUCL", pb), [])
        self.assertEqual(playbook_warnings("NUCL", pb), ["fed_verhoogt_harder"])

    def test_streak_counts_calendar_days_of_wacht(self):
        calls = [self._wacht(d) for d in (11, 12, 13, 14)] + [
            {"subject": "INRE", "observed_at": "2026-12-10T16:58:00+00:00", "capital_view": {"action": "verhoog_bestaand"}}]
        self.assertEqual(wait_streak_days(calls), 4)
        self.assertEqual(wait_streak_days(calls[-1:]), 0)

    def test_after_three_days_a_passing_candidate_must_be_bought(self):
        calls = [self._wacht(d) for d in (12, 13, 14)]
        errs = wait_errors(calls, {"IWDA": [], "CEBS": ["recessie_vs zegt mijd"]})
        self.assertTrue(errs and "IWDA" in errs[0])
        self.assertEqual(wait_errors(calls, {"IWDA": ["geen bodem"], "CEBS": ["boven plafond"]}), [])
        self.assertTrue(wait_errors(calls, {}))
        self.assertEqual(wait_errors(calls[:2], {"IWDA": []}), [])



class TestCoreIsTheDefault(unittest.TestCase):
    def test_trading_days_skip_the_weekend(self):
        self.assertEqual(trading_days_until("2026-12-15", "2026-12-17"), 2)  # tue -> thu
        self.assertEqual(trading_days_until("2026-12-18", "2026-12-21"), 1)  # fri -> mon
        self.assertEqual(trading_days_until("2026-12-15", "2026-12-15"), 0)

    def test_without_a_close_moment_buy_the_core(self):
        self.assertTrue(core_default_errors("2026-12-15", []))
        # the ECB of 17/12 from 14/12 is three trading days away: buy the core
        self.assertTrue(core_default_errors("2026-12-14", [], moment="2026-12-17"))

    def test_wacht_stays_possible_in_three_cases(self):
        self.assertEqual(core_default_errors("2026-12-15", [], moment="2026-12-17"), [])
        self.assertEqual(core_default_errors("2026-12-15", [], bubble_alarm=True), [])
        self.assertEqual(core_default_errors("2026-12-15", ["dollar_keert zegt mijd"]), [])


class TestThemeFunds(unittest.TestCase):
    def test_no_adding_to_theme_funds(self):
        for t in ("NUCL", "INRE", "CEBS"):
            self.assertTrue(any("themafondsen" in e for e in guard_errors(_g(ticker=t), [], [], "2026-12-31")))

    def test_calling_it_a_gok_does_not_get_around_it(self):
        self.assertTrue(theme_errors(_g(gok=True), []))

    def test_core_and_protection_stay_open(self):
        for t in ("IWDA", "IWVL", "HLTW", "COSW", "GOLD"):
            self.assertEqual(theme_errors(_g(ticker=t), []), [])

    def test_new_theme_fund_only_as_gok(self):
        new = dict(ticker="DFNS", action="nieuwe_positie", theme_gap="defensie")
        self.assertTrue(theme_errors(_g(**new), []))
        self.assertEqual(theme_errors(_g(gok=True, **new), []), [])

    def test_single_stocks_are_not_funds(self):
        self.assertEqual(theme_errors(_g(ticker="HO", is_fund=False), []), [])

    def test_the_scorecard_lifts_it(self):
        self.assertTrue(theme_errors(_g(), [5.0, 5.0]))
        self.assertTrue(theme_errors(_g(), [1.0, 1.0, -3.0]))
        self.assertEqual(theme_errors(_g(), [3.0, -1.0, 0.0]), [])


if __name__ == "__main__":
    unittest.main()
