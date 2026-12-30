import unittest

from kompas.core.sell_proposal import (
    DERISK_PLAN, Leg, SellProposal, derisk_legs, plan_repeat_errors, proposal_update, reentry_legs,
    reentry_stage, validate_sell_proposal,
)
from kompas.db.kompas_db import sell_proposal_doc

WALLET = {"IWDA": 4065.0, "IWVL": 862.0, "NUCL": 772.0}


def _p(**o):
    sell, buy = derisk_legs(WALLET)
    d = dict(source="plan", sell=sell, buy=buy, reasoning="Monitor op alarm.", costs="Beurstaks 0,12% per kant.",
             undo=DERISK_PLAN["re_entry"], observed_at="2026-11-02T16:30:00+00:00")
    d.update(o)
    return SellProposal(**d)


class TestDerisk(unittest.TestCase):
    def test_plan_moves_a_third_of_iwda_half_value_half_gold(self):
        sell, buy = derisk_legs(WALLET)
        self.assertEqual(sell, [Leg("IWDA", 1355.0)])
        self.assertEqual({l.ticker: l.amount_eur for l in buy}, {"IWVL": 677.5, "GOLD": 677.5})

    def test_valid_plan_proposal_serializes(self):
        doc = sell_proposal_doc(_p(), WALLET, previous=[])
        self.assertEqual(doc["path"], "sell_proposals/2026-11-02")
        self.assertEqual(doc["status"], "voorgesteld")


class TestValidate(unittest.TestCase):
    def test_cannot_sell_more_than_held(self):
        self.assertFalse(validate_sell_proposal(_p(sell=[Leg("IWDA", 5000.0)], buy=[]), WALLET).ok)

    def test_cannot_buy_more_than_sold(self):
        self.assertFalse(validate_sell_proposal(_p(buy=[Leg("IWVL", 2000.0)]), WALLET).ok)

    def test_costs_must_be_named(self):
        self.assertFalse(validate_sell_proposal(_p(costs=" "), WALLET).ok)

    def test_broken_thesis_needs_a_signal(self):
        p = _p(source="these_breuk", sell=[Leg("NUCL", 300.0)], buy=[])
        self.assertFalse(validate_sell_proposal(p, WALLET).ok)
        self.assertTrue(validate_sell_proposal(_p(source="these_breuk", sell=[Leg("NUCL", 300.0)], buy=[],
                                                  signal_refs=["kazatomprom-..."]), WALLET).ok)



class TestGokExit(unittest.TestCase):
    def test_gok_exit_names_the_gok_and_only_sells(self):
        ok = _p(source="gok_exit", sell=[Leg("NUCL", 300.0)], buy=[], gok="ASML-2026-12-14",
                reasoning="De kill-trigger van 14/12 ging af.", undo="Terug als de these herstelt.")
        self.assertTrue(validate_sell_proposal(ok, WALLET).ok)
        self.assertEqual(sell_proposal_doc(ok, WALLET)["gok"], "ASML-2026-12-14")
        no_gok = _p(source="gok_exit", sell=[Leg("NUCL", 300.0)], buy=[])
        self.assertFalse(validate_sell_proposal(no_gok, WALLET).ok)
        with_buy = _p(source="gok_exit", sell=[Leg("NUCL", 300.0)], buy=[Leg("IWDA", 300.0)], gok="x")
        self.assertFalse(validate_sell_proposal(with_buy, WALLET).ok)


def _doc(source="plan", day="2026-12-23", **o):
    sell = "IWDA" if source == "plan" else "IWVL"
    return {"source": source, "observed_at": f"{day}T16:00:00+00:00", "sell": [{"ticker": sell, "amount_eur": 1390.31}], **o}


def _change(ticker, delta):
    return {"ticker": ticker, "delta": delta}


class TestPlanRunsOnce(unittest.TestCase):
    def test_free_without_an_earlier_plan(self):
        self.assertEqual(plan_repeat_errors([]), [])
        self.assertEqual(plan_repeat_errors([_doc("these_breuk", status="uitgevoerd")]), [])

    def test_executed_plan_blocks_a_second_one(self):
        self.assertTrue(plan_repeat_errors([_doc(status="uitgevoerd")]))

    def test_unchecked_plan_blocks_too(self):
        self.assertTrue(plan_repeat_errors([_doc()]))

    def test_lapsed_plan_does_not_block(self):
        self.assertEqual(plan_repeat_errors([_doc(status="vervallen")]), [])

    def test_a_later_lapsed_plan_does_not_hide_an_executed_one(self):
        self.assertTrue(plan_repeat_errors([_doc(day="2027-02-01", status="vervallen"), _doc(status="uitgevoerd")]))

    def test_only_an_executed_herinstap_frees_the_plan(self):
        plan = _doc(status="uitgevoerd")
        self.assertTrue(plan_repeat_errors([plan, _doc("herinstap", "2027-03-01", stage="alles")]))
        back = _doc("herinstap", "2027-03-01", stage="alles", status="uitgevoerd")
        self.assertEqual(plan_repeat_errors([back, plan]), [])
        half = _doc("herinstap", "2027-03-01", stage="helft", status="uitgevoerd")
        self.assertTrue(plan_repeat_errors([plan, half]))
        self.assertTrue(plan_repeat_errors([back, plan, _doc(day="2027-05-01", status="uitgevoerd")]))

    def test_doc_builder_enforces_it(self):
        with self.assertRaises(ValueError):
            sell_proposal_doc(_p(), WALLET)
        with self.assertRaises(ValueError):
            sell_proposal_doc(_p(), WALLET, previous=[_doc(status="uitgevoerd")])


PRICES = {"IWDA": 132.84}


class TestProposalUpdate(unittest.TestCase):
    def _status(self, doc, changes, today="2026-12-30"):
        return proposal_update(doc, changes, PRICES, today)["status"]

    def test_pauls_sale_of_30_december_counts_as_executed(self):
        got = proposal_update(_doc(), [_change("IWDA", -10), _change("IWVL", 9), _change("GOLD", 4)], PRICES, "2026-12-30")
        self.assertEqual(got, {"status": "uitgevoerd", "sold_eur": 1328.4})

    def test_a_single_share_is_not_the_plan(self):
        self.assertEqual(self._status(_doc(), [_change("IWDA", -1)]), "voorgesteld")

    def test_sale_in_parts_adds_up(self):
        doc = _doc()
        doc.update(proposal_update(doc, [_change("IWDA", -3)], PRICES, "2026-12-29"))
        self.assertEqual(doc["status"], "voorgesteld")
        doc.update(proposal_update(doc, [_change("IWDA", -3)], PRICES, "2026-12-30"))
        self.assertEqual(doc["status"], "uitgevoerd")

    def test_moving_exchange_is_not_a_sale(self):
        self.assertEqual(self._status(_doc(), [_change("IWDA", -10), _change("IWDA", 10)]), "voorgesteld")

    def test_lapses_after_two_weeks(self):
        self.assertEqual(self._status(_doc(), [], "2027-01-06"), "voorgesteld")
        self.assertEqual(self._status(_doc(), [], "2027-01-07"), "vervallen")

    def test_late_sale_still_counts_and_blocks(self):
        doc = _doc(status="vervallen")
        doc.update(proposal_update(doc, [_change("IWDA", -10)], PRICES, "2027-01-20"))
        self.assertEqual(doc["status"], "uitgevoerd")
        self.assertTrue(plan_repeat_errors([doc]))

    def test_a_sale_months_later_is_something_else(self):
        self.assertEqual(self._status(_doc(status="vervallen"), [_change("IWDA", -10)], "2027-03-15"), "vervallen")

    def test_executed_stays(self):
        self.assertEqual(self._status(_doc(status="uitgevoerd"), [_change("IWDA", 10)], "2027-06-01"), "uitgevoerd")

    def test_missing_price_is_refused(self):
        with self.assertRaises(ValueError):
            proposal_update(_doc(), [_change("IWDA", -10)], {}, "2026-12-30")


def _readings(levels, start="2026-12-28"):
    from datetime import date, timedelta
    d, out = date.fromisoformat(start), []
    for lv in levels:
        while d.weekday() >= 5:
            d += timedelta(days=1)
        out.append({"observed_at": f"{d}T16:00:00+00:00", "level": lv})
        d += timedelta(days=1)
    return out


class TestReentry(unittest.TestCase):
    BUY = [{"ticker": "IWVL", "amount_eur": 695.15}, {"ticker": "GOLD", "amount_eur": 695.15}]

    def _plan(self, **o):
        return _doc(status="uitgevoerd", sold_eur=1328.4, buy=self.BUY, **o)

    def _back(self, stage, status, day="2027-02-01"):
        return _doc("herinstap", day, stage=stage, status=status)

    def test_half_after_twenty_days_without_alarm(self):
        self.assertEqual(reentry_stage([self._plan()], _readings(["alarm"] + ["opletten"] * 19)), "")
        self.assertEqual(reentry_stage([self._plan()], _readings(["alarm"] + ["opletten"] * 20)), "helft")

    def test_an_alarm_restarts_the_count(self):
        self.assertEqual(reentry_stage([self._plan()], _readings(["opletten"] * 15 + ["alarm"] + ["opletten"] * 15)), "")

    def test_days_before_the_plan_and_weekends_do_not_count(self):
        self.assertEqual(reentry_stage([self._plan()], _readings(["opletten"] * 22, "2026-11-23")), "")
        weekend = {"observed_at": "2027-01-09T16:00:00+00:00", "level": "opletten"}
        self.assertEqual(reentry_stage([self._plan()], _readings(["opletten"] * 19) + [weekend]), "")

    def test_everything_when_calm_or_after_a_crash(self):
        self.assertEqual(reentry_stage([self._plan()], _readings(["rustig"] * 20)), "alles")
        self.assertEqual(reentry_stage([self._plan()], _readings(["alarm"]), nasdaq_drawdown=0.31), "alles")
        self.assertEqual(reentry_stage([self._plan()], _readings(["alarm"]), nasdaq_drawdown=0.12), "")

    def test_half_only_once_and_never_next_to_an_open_one(self):
        r = _readings(["opletten"] * 40)
        self.assertEqual(reentry_stage([self._plan(), self._back("helft", "uitgevoerd")], r), "")
        self.assertEqual(reentry_stage([self._plan(), self._back("helft", "voorgesteld")], _readings(["rustig"] * 40)), "")
        self.assertEqual(reentry_stage([self._plan(), self._back("helft", "vervallen")], r), "helft")
        self.assertEqual(reentry_stage([self._plan(), self._back("helft", "uitgevoerd")], _readings(["rustig"] * 40)), "alles")

    def test_nothing_to_bring_back_without_an_executed_plan(self):
        r = _readings(["rustig"] * 40)
        self.assertEqual(reentry_stage([_doc(buy=self.BUY)], r), "")
        self.assertEqual(reentry_stage([self._plan(), self._back("alles", "uitgevoerd")], r), "")

    def test_legs_follow_what_was_really_moved(self):
        wallet = {"IWVL": 1842.19, "GOLD": 925.81, "IWDA": 2928.38}
        sell, buy = reentry_legs([self._plan()], "helft", wallet)
        self.assertEqual(sell, [Leg("IWVL", 332.1), Leg("GOLD", 332.1)])
        self.assertEqual(buy, [Leg("IWDA", 664.2)])
        rest, _ = reentry_legs([self._plan(), self._back("helft", "uitgevoerd")], "alles", wallet)
        self.assertEqual(rest, sell)
        self.assertEqual(reentry_legs([self._plan()], "alles", {"IWVL": 100.0})[0], [Leg("IWVL", 100.0)])

    def test_a_herinstap_must_name_its_stage(self):
        p = dict(source="herinstap", sell=[Leg("IWVL", 300.0)], buy=[Leg("IWDA", 300.0)])
        self.assertFalse(validate_sell_proposal(_p(**p), WALLET).ok)
        self.assertEqual(sell_proposal_doc(_p(stage="helft", **p), WALLET)["stage"], "helft")


if __name__ == "__main__":
    unittest.main()
