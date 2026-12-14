"""The team's allocation view -- what the portfolio should look like.

Paul, 28/9/2026: "hou niet vast aan de doelstellingen % verdeling die zijn
oud. ik wil dat het team me stuurt en energy transition maakt er natuurlijk
ook deel van uit." The target percentages in his sheet are retired as an
anchor. This replaces them with a view the team owns: sleeves with ranges,
a reason per sleeve, Vera's narrative, and Farah's red team -- the same
discipline as a Synthesis, because an allocation nobody tried to break is
just a guess with decimals.

The sleeves are guardrails, not a to-do list (Paul, 30/9/2026: "if the
team will always only advice on the weight dispersion of the existing
stocks then I will always have to rebalance every position. It's a never
ending story."). The free-money call ("als je nu geld over hebt, waarin
zou het team vandaag investeren?") picks the best opportunity now,
wherever it is; the allocation only answers "would this push a theme past
its cap?".
A sleeve under its minimum is information, not an order. Nothing here ever
says "sell" -- selling to rebalance costs tax and fees. Selling is allowed
since 9/10/2026, but only under kompas/core/sell_proposal.py, never to
fix a weight.

Stable on purpose. A new view is written only when its own `trigger` fires
or something structural changes (a new position, a sold one), never as a
daily reshuffle -- steering that moves every day isn't steering.
"""

from __future__ import annotations

from dataclasses import dataclass

from kompas.core.synthesis import RedTeamChallenge


@dataclass(frozen=True)
class Sleeve:
    name: str
    low_pct: float
    high_pct: float
    holdings: list[str]  # position tickers that count toward this sleeve
    reasoning: str


@dataclass(frozen=True)
class AllocationView:
    sleeves: list[Sleeve]
    narrative: str  # Vera: why this shape, for this investor, now
    red_team: RedTeamChallenge  # Farah: the strongest case against it
    trigger: str  # what would make the team write a new view
    observed_at: str  # RFC3339


@dataclass(frozen=True)
class AllocationValidationResult:
    ok: bool
    errors: list[str]


def validate_allocation(view: AllocationView) -> AllocationValidationResult:
    errors: list[str] = []
    if not view.sleeves:
        errors.append("geen sleeves")
    seen: dict[str, str] = {}
    for s in view.sleeves:
        if not s.name.strip():
            errors.append("sleeve zonder naam")
        if not s.reasoning.strip():
            errors.append(f"sleeve {s.name!r}: reasoning ontbreekt")
        if not (0 <= s.low_pct <= s.high_pct <= 100):
            errors.append(f"sleeve {s.name!r}: range {s.low_pct}-{s.high_pct} is ongeldig")
        if not s.holdings and s.low_pct > 0:
            errors.append(f"sleeve {s.name!r}: een minimum boven 0% zonder posities kan niet gehaald worden")
        for t in s.holdings:
            if t in seen:
                errors.append(f"{t} staat in twee sleeves ({seen[t]!r} en {s.name!r})")
            seen[t] = s.name
    if view.sleeves:
        lows = sum(s.low_pct for s in view.sleeves)
        highs = sum(s.high_pct for s in view.sleeves)
        if lows > 100 or highs < 100:
            errors.append(f"ranges tellen niet op tot 100% (minima {lows}, maxima {highs})")
    if not view.narrative.strip():
        errors.append("narrative ontbreekt")
    if not view.red_team.objection.strip():
        errors.append("red_team.objection ontbreekt -- geen rubber stamp zonder een echte tegenwerping")
    if not view.trigger.strip():
        errors.append("trigger ontbreekt -- wanneer herziet het team deze verdeling?")
    return AllocationValidationResult(ok=not errors, errors=errors)


@dataclass(frozen=True)
class SleeveStatus:
    name: str
    weight_pct: float
    low_pct: float
    high_pct: float
    status: str  # "onder" / "binnen" / "boven"


def sleeve_status(view: AllocationView, value_by_ticker: dict[str, float]) -> tuple[list[SleeveStatus], list[str]]:
    """Actual weight per sleeve from current position values (summed per
    ticker across exchanges), plus the tickers no sleeve claims -- a new
    position the view doesn't know about yet is a reason to revisit it."""
    total = sum(value_by_ticker.values())
    out: list[SleeveStatus] = []
    for s in view.sleeves:
        w = round(sum(value_by_ticker.get(t, 0.0) for t in s.holdings) / total * 100, 2) if total else 0.0
        status = "onder" if w < s.low_pct else ("boven" if w > s.high_pct else "binnen")
        out.append(SleeveStatus(s.name, w, s.low_pct, s.high_pct, status))
    claimed = {t for s in view.sleeves for t in s.holdings}
    unassigned = sorted(t for t in value_by_ticker if t not in claimed)
    return out, unassigned


# Paul, 26/10/2026: drop the EUR 100. The call is about money he has over,
# whatever the amount, so the guardrail tests a meaningful purchase instead:
# a fixed share of the portfolio, which grows with it.
CALL_SHARE = 0.05


def call_amount_eur(value_by_ticker: dict[str, float]) -> float:
    """The purchase cap_check tests for the free-money call: CALL_SHARE of
    the portfolio's current value (summed per ticker across exchanges)."""
    return round(sum(value_by_ticker.values()) * CALL_SHARE, 2)


def cap_check(view: AllocationView, value_by_ticker: dict[str, float], ticker: str, amount_eur: float) -> tuple[bool, str]:
    """Guardrail for an opportunity call: may this sleeve receive money?
    It never picks the ticker -- the opportunity does. A ticker no sleeve
    claims is a new position: allowed, and a reason to revisit the view once
    it's bought. Returns (allowed, reason in plain Dutch).

    Since 14/12/2026 the cap is tested BEFORE the purchase. Tested after it,
    one purchase of call_amount_eur (5% of a small portfolio) put Defensief
    and Waarde at 18.5% for every call, over their 15% cap, so a guardrail had
    become a ban. Now a sleeve under its cap may receive; the next purchase
    then goes elsewhere by itself. `amount_eur` only feeds the reason."""
    sleeve = next((s for s in view.sleeves if ticker in s.holdings), None)
    if sleeve is None:
        return True, f"{ticker} valt buiten de huidige sleeves -- nieuwe positie, de verdeling wordt na aankoop herzien"
    total = sum(value_by_ticker.values())
    now = sum(value_by_ticker.get(t, 0.0) for t in sleeve.holdings) / total * 100 if total else 0.0
    after_total = total + amount_eur
    after = (now * total / 100 + amount_eur) / after_total * 100 if after_total else 0.0
    if now >= sleeve.high_pct:
        return False, f"{sleeve.name} staat al op {now:.1f}%, aan of boven het plafond van {sleeve.high_pct:g}%"
    return True, (f"{sleeve.name} staat op {now:.1f}%, onder het plafond van {sleeve.high_pct:g}% "
                  f"(na deze aankoop {after:.1f}%; de volgende gaat dan elders heen)")
