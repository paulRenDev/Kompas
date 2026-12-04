import unittest

from kompas.core.sector_compass import (SECTORS, MarketWind, SectorReading, SectorStance, positions_x, team_tilt,
                                        tilt_words, validate_sector_reading)
from kompas.db.kompas_db import sector_compass_doc


def _r(stances=None, **o):
    st = stances or {}
    d = dict(stances=[SectorStance(k, st.get(k, "neutraal"), "reden", "bron 3/12") for k in SECTORS],
             gold=SectorStance("goud", "neutraal", "reden", "bron"), note="Eerste meting.",
             observed_at="2026-12-03T16:30:00+00:00")
    d.update(o)
    return SectorReading(**d)


class TestSectorCompass(unittest.TestCase):
    def test_morningstar_groups_in_order(self):
        groups = [g for _, g, _ in SECTORS.values()]
        self.assertEqual(groups, sorted(groups, key=["defensief", "gevoelig", "cyclisch"].index))
        self.assertEqual(SECTORS["vastgoed"][1], "cyclisch")

    def test_axis_runs_minus_one_to_one(self):
        x = positions_x()
        self.assertEqual((x["nutsbedrijven"], x["vastgoed"]), (-1.0, 1.0))

    def test_needle_is_computed_from_stances(self):
        self.assertEqual(team_tilt(_r().stances), 0)
        defensive = _r({"gezondheidszorg": "positief", "basisconsumptie": "positief", "technologie": "voorzichtig", "consument": "voorzichtig"})
        self.assertLess(team_tilt(defensive.stances), -0.15)
        self.assertEqual(tilt_words(team_tilt(defensive.stances)), "leunt defensief")
        cyclical = _r({"grondstoffen": "positief", "financiele": "positief", "nutsbedrijven": "voorzichtig"})
        self.assertEqual(tilt_words(team_tilt(cyclical.stances)), "leunt cyclisch")

    def test_doc_marks_only_targeted_positions(self):
        doc = sector_compass_doc(_r(), held_tickers={"IWDA", "HLTW", "CEBS", "GOLD"})
        pos = {s["key"]: s["positions"] for s in doc["sectors"]}
        self.assertEqual(pos["gezondheidszorg"], ["HLTW"])
        self.assertEqual(pos["grondstoffen"], ["CEBS"])
        self.assertEqual(pos["technologie"], [])
        self.assertEqual(doc["path"], "sector_compass/2026-12-03")
        self.assertIsNone(doc["wind"])

    def test_every_sector_needs_reason_and_source(self):
        bad = _r(stances=None)
        bad = SectorReading(stances=bad.stances[:-1], gold=bad.gold, note="n", observed_at=bad.observed_at)
        self.assertFalse(validate_sector_reading(bad).ok)
        self.assertFalse(validate_sector_reading(_r(gold=SectorStance("goud", "positief", "", ""))).ok)

    def test_wind_needs_a_source_or_stays_out(self):
        self.assertFalse(validate_sector_reading(_r(wind=MarketWind("defensief", "zorg won", "", "november"))).ok)
        self.assertTrue(validate_sector_reading(_r(wind=MarketWind("defensief", "zorg +2%", "S&P", "november"))).ok)
        self.assertFalse(validate_sector_reading(_r(observed_at="2999-01-01T00:00:00+00:00")).ok)


if __name__ == "__main__":
    unittest.main()
