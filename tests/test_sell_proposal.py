import unittest

from kompas.core.sell_proposal import (
    DERISK_PLAN, Leg, SellProposal, derisk_legs, plan_repeat_errors, proposal_update, validate_sell_proposal,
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
        self.assertTrue(plan_repeat_errors([plan, _doc("herinstap", "2027-03-01")]))
        back = _doc("herinstap", "2027-03-01", status="uitgevoerd")
        self.assertEqual(plan_repeat_errors([back, plan]), [])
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


if __name__ == "__main__":
    unittest.main()
