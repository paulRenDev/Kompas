"""The kansbudget -- room for a calculated gamble, capped and scored.

Paul, 14/12/2026, after the team's rules review: "als het verbod van nieuwe
aandelen niet goed is moet het er uit. al zijn we ook niet met versnippering.
maar ook waar liggen de kansen en hoe kunnen we een berekende gok wagen".
And on 14/12, on the team's proposal: "ik ga mee met jullie".

What the review found:
- The seven single stocks the team proposed (never bought) did on average
  1.3 percentage points worse than IWDA over the same days. Three of seven
  beat it, with a spread from -17 to +19 points. That shows no edge, and no
  proof of the lack of one either.
- What cost Paul money were thematic FUNDS bought on a story (NUCL, CEBS,
  INRE), not single stocks. The ban on new stocks guarded the wrong door.
- All 60 call scores on the scorecard were "onbekend": the team was flying
  blind.

So the absolute ban goes, and a budget takes its place. The budget, not
the team's talent, is what protects Paul:
- GOK BUDGET: at most `budget_share` of the portfolio (10% to start) sits
  in gokken, and at most MAX_GOKKEN are open at once (proposed or bought).
  A gok may be a single stock or a fund.
- ON PAPER BEFORE THE PURCHASE: a thesis, a horizon of MIN_HORIZON_DAYS to
  MAX_HORIZON_DAYS, and a kill trigger -- the condition on which the team
  proposes to get out. The four NUCL checks (call_guard) still apply.
- WATCHLIST FIRST: candidates come from Paul's own watchlist. A name from
  elsewhere has to say why no watchlist name does the job.
- WORST CASE: both gokken halve -> budget x 50% = 5% of the portfolio, well
  inside the pain limit of 20% (profile.PAIN_LIMIT).
- NO SPLINTERING: never more than MAX_LINES positions (tickers summed across
  exchanges). A closed gok frees its place.
- THE BUDGET FOLLOWS THE EVIDENCE: after REVIEW_AFTER_DAYS from the first
  gok, and with at least MIN_SCORED scored gokken, the budget shrinks to
  MIN_SHARE when gokken trail IWDA by BAND points or more on average, grows
  to MAX_SHARE when they beat it by that much, and otherwise stays at
  START_SHARE.

Getting out is the fifth sell reason, "gok_exit" (sell_proposal.py): only
the kill trigger written at purchase, or a horizon that ran out without the
thesis playing out. Never a panic, never a weight.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from kompas.core.profile import PAIN_LIMIT
from kompas.core.scorecard import BAND

START_SHARE = 0.10
MIN_SHARE = 0.05
MAX_SHARE = 0.15
MAX_GOKKEN = 2
MAX_LINES = 10
MIN_HORIZON_DAYS = 90  # about 3 months
MAX_HORIZON_DAYS = 366  # about 12 months
REVIEW_AFTER_DAYS = 90
MIN_SCORED = 2
WORST_CASE_DROP = 0.50
STATUSES = ("voorgesteld", "gekocht", "gesloten", "vervallen")
OPEN = ("voorgesteld", "gekocht")
PROPOSAL_LAPSES_DAYS = 7  # a proposal Paul didn't follow within a week lapses


@dataclass(frozen=True)
class Gok:
    ticker: str
    name: str  # the instrument in words, with its listing
    is_fund: bool
    thesis: str  # why this can beat the core, in two or three sentences
    kill_trigger: str  # the condition on which the team proposes to sell
    horizon_until: str  # YYYY-MM-DD
    opened_at: str  # RFC3339, the call that proposed it
    call_ref: str  # capital_calls doc id
    on_watchlist: bool
    why_not_watchlist: str = ""  # required when not on the watchlist
    status: str = "voorgesteld"  # one of STATUSES
    closed_reason: str = ""


@dataclass(frozen=True)
class GokValidationResult:
    ok: bool
    errors: list[str]


def worst_case_share(budget_share: float = START_SHARE) -> float:
    """Share of the whole portfolio lost if every gok halves."""
    return budget_share * WORST_CASE_DROP


def line_count(value_by_ticker: dict[str, float]) -> int:
    return sum(1 for v in value_by_ticker.values() if v > 0)


def gok_value(gokken: list[dict], value_by_ticker: dict[str, float]) -> float:
    """Euros Paul holds in bought gokken (only status gekocht holds money)."""
    held = {g["ticker"] for g in gokken if g.get("status") == "gekocht"}
    return sum(value_by_ticker.get(t, 0.0) for t in held)


def validate_gok(g: Gok, open_gokken: list[dict], value_by_ticker: dict[str, float],
                 amount_eur: float, budget_share: float = START_SHARE) -> GokValidationResult:
    """`open_gokken` are the other gokken docs with a status in OPEN;
    `value_by_ticker` is the live wallet summed per ticker; `amount_eur` the
    purchase tested (allocation.call_amount_eur)."""
    errors: list[str] = []
    for name, text in (("ticker", g.ticker), ("name", g.name), ("thesis", g.thesis),
                       ("kill_trigger", g.kill_trigger), ("opened_at", g.opened_at), ("call_ref", g.call_ref)):
        if not text.strip():
            errors.append(f"{name} ontbreekt")
    if g.status not in STATUSES:
        errors.append(f"status {g.status!r} is geen van {STATUSES}")
    if not g.on_watchlist and not g.why_not_watchlist.strip():
        errors.append(f"{g.ticker}: staat niet op Pauls watchlist; zeg waarom geen watchlistnaam dit doet")
    try:
        days = (date.fromisoformat(g.horizon_until) - date.fromisoformat(g.opened_at[:10])).days
        if not MIN_HORIZON_DAYS <= days <= MAX_HORIZON_DAYS:
            errors.append(f"horizon van {days} dagen, verwacht {MIN_HORIZON_DAYS} tot {MAX_HORIZON_DAYS}")
    except ValueError:
        errors.append("horizon_until of opened_at is geen datum")
    others = [o for o in open_gokken if o.get("ticker") != g.ticker and o.get("status") in OPEN]
    if len(others) >= MAX_GOKKEN:
        errors.append(f"al {len(others)} gokken open; hoogstens {MAX_GOKKEN} tegelijk")
    total = sum(value_by_ticker.values())
    if total > 0:
        share = (gok_value(open_gokken, value_by_ticker) + amount_eur) / (total + amount_eur)
        if share > budget_share + 1e-9:
            errors.append(f"gokken zouden {share:.1%} van de portefeuille worden, boven het kansbudget van {budget_share:.0%}")
    if value_by_ticker.get(g.ticker, 0.0) <= 0 and line_count(value_by_ticker) + 1 > MAX_LINES:
        errors.append(f"een nieuwe lijn maakt {line_count(value_by_ticker) + 1} posities, hoogstens {MAX_LINES}: "
                      "sluit eerst een gok af")
    if worst_case_share(budget_share) > PAIN_LIMIT:
        errors.append("het kansbudget past niet meer binnen de pijngrens")
    return GokValidationResult(ok=not errors, errors=errors)


def lapsed(g: dict, today: str) -> bool:
    """A proposed gok Paul didn't buy within PROPOSAL_LAPSES_DAYS lapses and
    frees its place."""
    if g.get("status") != "voorgesteld":
        return False
    age = (date.fromisoformat(today[:10]) - date.fromisoformat(g["opened_at"][:10])).days
    return age > PROPOSAL_LAPSES_DAYS


def horizon_passed(g: dict, today: str) -> bool:
    return g.get("status") == "gekocht" and date.fromisoformat(today[:10]) > date.fromisoformat(g["horizon_until"])


def budget_share(gap_points: list[float], first_gok_at: str, today: str) -> float:
    """The kansbudget that applies today. `gap_points` are scored gokken:
    the gok's change minus IWDA's over the same days, in percentage points.
    The budget follows the evidence, not the team's enthusiasm."""
    if not first_gok_at:
        return START_SHARE
    age = (date.fromisoformat(today[:10]) - date.fromisoformat(first_gok_at[:10])).days
    if age < REVIEW_AFTER_DAYS or len(gap_points) < MIN_SCORED:
        return START_SHARE
    mean = sum(gap_points) / len(gap_points)
    if mean <= -BAND:
        return MIN_SHARE
    if mean >= BAND:
        return MAX_SHARE
    return START_SHARE
