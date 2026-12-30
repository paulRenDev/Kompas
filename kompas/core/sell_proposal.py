"""Sell proposals -- allowed since 9/10/2026, under a written plan.

Until then the rule was "never propose selling". Paul lifted it after the
AI-bubble monitor went live: "Zeker! Mag! Ik volg jullie oordeel. Jullie
taak samen is het rendement ten allen tijde te beschermen en optimaliseren."

That mandate cuts both ways. Selling to protect costs beurstaks, spread and
possibly meerwaardebelasting, and a sale that's wrong twice (out too early,
back in too late) destroys more return than a drawdown it was meant to
dodge. So the team may propose a sale only in these situations, all written
down here so the bar can't drift with the mood of a single day:

1. The de-risk plan (DERISK_PLAN): agreed with Paul in calm, executed when
   the bubble monitor says "alarm" -- move a third of IWDA to value and
   gold. Its mirror image, the re-entry rule, says when to move back.
2. A broken thesis: a sourced fact that kills the reason a specific
   position is held (not a bad day, not a scary headline).
3. Since 19/10/2026, an active playbook (kompas/core/playbook.py): the
   what-if it was written for actually happened. It may move at most
   MAX_SHIFT of the portfolio, and names the playbook and the signal that
   shows the event.

A proposal is hypothetical and non-executing, like every call: Paul trades
himself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

DERISK_PLAN = {
    "trigger": "de AI-bubbelmonitor staat op alarm (drie of meer indicatoren rood)",
    "sell_ticker": "IWDA",
    "sell_fraction": 1 / 3,
    # where the proceeds go, as fractions of the amount sold
    "buy": {
        "IWVL": 0.5,  # value: held up far better than growth after 2000
        # Amundi Physical Gold ETC, FR0013416716, Euronext Paris in EUR -- Dalio's
        # own hedge. (iShares' PPFB isn't offered at MeDirect, Paul 12/10.)
        "GOLD": 0.5,
    },
    "re_entry": (
        "de helft terug naar IWDA na 20 beursdagen zonder alarm; alles terug wanneer de monitor "
        "20 beursdagen op rustig staat, of wanneer de "
        "Nasdaq-100 meer dan 30% onder zijn top staat (dan is de bubbel geprikt en is "
        "goedkoop terugkopen de kans)"
    ),
}

# "gok_exit" since 14/12/2026: a gok from the kansbudget (kansbudget.py) is
# sold when the kill trigger written at purchase fires, or when its horizon
# ran out without the thesis playing out. Only what was on paper beforehand.
SOURCES = ("plan", "these_breuk", "herinstap", "draaiboek", "gok_exit")

# What happened to a proposal, stored as `status` on its doc (since 30/12/2026).
# A doc without a status counts as "voorgesteld": not checked yet.
STATUSES = ("voorgesteld", "uitgevoerd", "vervallen")
PROPOSAL_LAPSES_DAYS = 14
EXECUTED_SHARE = 0.5  # from half the proposed amount on, the proposal counts as executed
RE_ENTRY_DAYS = 20  # weekday readings in a row
RE_ENTRY_CRASH = 0.30  # Nasdaq-100 this far below its peak: the bubble has burst
STAGES = ("helft", "alles")  # how much of the plan a herinstap brings back
LATE_SALE_DAYS = 60  # until then a sale still turns a lapsed proposal into an executed one


@dataclass(frozen=True)
class Leg:
    ticker: str
    amount_eur: float


@dataclass(frozen=True)
class SellProposal:
    source: str  # one of SOURCES
    sell: list[Leg]
    buy: list[Leg]  # may be empty: proceeds stay in cash
    reasoning: str  # why now, with sourced facts
    costs: str  # beurstaks, spread, meerwaardebelasting -- named, not ignored
    undo: str  # what would make the team reverse this
    observed_at: str
    signal_refs: list[str] = field(default_factory=list)
    playbook: str = ""  # the playbook key, required for source "draaiboek"
    gok: str = ""  # the gokken doc id, required for source "gok_exit"
    stage: str = ""  # one of STAGES, required for source "herinstap"


@dataclass(frozen=True)
class SellValidationResult:
    ok: bool
    errors: list[str]


def derisk_legs(value_by_ticker: dict[str, float]) -> tuple[list[Leg], list[Leg]]:
    """The plan in euros, from the live wallet (values summed per ticker)."""
    amount = round(value_by_ticker.get(DERISK_PLAN["sell_ticker"], 0.0) * DERISK_PLAN["sell_fraction"], 2)
    sell = [Leg(DERISK_PLAN["sell_ticker"], amount)]
    buy = [Leg(t, round(amount * f, 2)) for t, f in DERISK_PLAN["buy"].items()]
    return sell, buy


def validate_sell_proposal(p: SellProposal, value_by_ticker: dict[str, float]) -> SellValidationResult:
    errors: list[str] = []
    if p.source not in SOURCES:
        errors.append(f"source {p.source!r} is geen van {SOURCES}")
    if not p.sell:
        errors.append("een verkoopvoorstel zonder verkoop")
    for leg in p.sell:
        held = value_by_ticker.get(leg.ticker, 0.0)
        if leg.amount_eur <= 0:
            errors.append(f"{leg.ticker}: bedrag moet positief zijn")
        elif leg.amount_eur > held + 0.01:
            errors.append(f"{leg.ticker}: verkoopt EUR {leg.amount_eur:.2f} maar Paul heeft er EUR {held:.2f}")
    sold = sum(l.amount_eur for l in p.sell)
    bought = sum(l.amount_eur for l in p.buy)
    if bought > sold + 0.01:
        errors.append("er wordt meer gekocht dan verkocht -- dat is geen verschuiving maar nieuw geld")
    for name, text in (("reasoning", p.reasoning), ("costs", p.costs), ("undo", p.undo), ("observed_at", p.observed_at)):
        if not text.strip():
            errors.append(f"{name} ontbreekt")
    if p.source == "herinstap" and p.stage not in STAGES:
        errors.append(f"een herinstap noemt zijn stap, een van {STAGES} (zie reentry_stage)")
    if p.source == "these_breuk" and not p.signal_refs:
        errors.append("een gebroken these zonder signaal is een gevoel -- verwijs naar het signaal")
    if p.source == "gok_exit":
        if not p.gok.strip():
            errors.append("een gok-exit moet de gok noemen waarvan de kill-trigger of horizon afliep")
        if p.buy:
            errors.append("een gok-exit verkoopt enkel; wat er met het geld gebeurt, beslist de volgende call")
    if p.source == "draaiboek":
        from kompas.core.playbook import MAX_SHIFT

        if not p.playbook.strip():
            errors.append("een draaiboekverkoop moet het draaiboek noemen")
        if not p.signal_refs:
            errors.append("een draaiboek wordt actief door een feit -- verwijs naar het signaal dat het toont")
        cap = MAX_SHIFT * sum(value_by_ticker.values())
        if sold > cap + 0.01:
            errors.append(f"een draaiboek verschuift hoogstens {MAX_SHIFT:.0%} van de portefeuille (EUR {cap:.2f})")
    return SellValidationResult(ok=not errors, errors=errors)


def proposal_update(proposal: dict, changes: list[dict], price_by_ticker: dict[str, float], today: str) -> dict:
    """The `status` and `sold_eur` a `sell_proposals` doc should have now.

    `changes` are the quantity changes (kompas_db.position_changes) of the
    refresh just done; run this once per refresh, since `sold_eur` adds up over
    refreshes. `price_by_ticker` is EUR per share from the wallet as it was
    before that refresh. Netted per ticker, so moving IWDA from London to
    Amsterdam is not a sale. Only the sale counts: it is what must not repeat,
    and the purchases may land in a later refresh."""
    status = proposal.get("status") or "voorgesteld"
    sold = proposal.get("sold_eur") or 0.0
    age = (date.fromisoformat(today[:10]) - date.fromisoformat(proposal["observed_at"][:10])).days
    if status == "uitgevoerd" or (status == "vervallen" and age > LATE_SALE_DAYS):
        return {"status": status, "sold_eur": sold}
    tickers = {leg["ticker"] for leg in proposal["sell"]}
    for t in sorted(tickers):
        net = sum(c["delta"] for c in changes if c["ticker"] == t)
        if net and t not in price_by_ticker:
            raise ValueError(f"{t}: quantity changed but there is no price from before the refresh")
        if net:
            sold -= net * price_by_ticker[t]
    sold = round(max(sold, 0.0), 2)
    if sold >= EXECUTED_SHARE * sum(leg["amount_eur"] for leg in proposal["sell"]):
        status = "uitgevoerd"
    elif age > PROPOSAL_LAPSES_DAYS:
        status = "vervallen"
    return {"status": status, "sold_eur": sold}


def plan_repeat_errors(proposals: list[dict]) -> list[str]:
    """The brake (Paul, 30/12/2026): the de-risk plan runs once. An alarm that
    fades and returns must not move another third of IWDA while the first shift
    still stands. Free again only after an executed herinstap of "alles" (half
    back is not back), or when the last plan proposal lapsed unexecuted. An unchecked proposal blocks too: better
    one proposal too few than the same sale twice."""
    standing = None
    for p in sorted(proposals, key=lambda p: p["observed_at"]):
        status = p.get("status") or "voorgesteld"
        if p["source"] == "plan" and status != "vervallen":
            standing = p
        elif p["source"] == "herinstap" and p.get("stage") == "alles" and status == "uitgevoerd":
            standing = None
    if standing is None:
        return []
    day = standing["observed_at"][:10]
    if standing.get("status") == "uitgevoerd":
        return [f"het plan van {day} is uitgevoerd en nog niet teruggedraaid -- geen tweede verschuiving uit IWDA"]
    return [f"het planvoorstel van {day} staat nog open -- geen tweede ernaast"]


def standing_plan(proposals: list[dict]) -> dict | None:
    """The executed plan that hasn't been fully brought back yet, if any. Read
    this from the docs' `status`, never from meta/last_refresh: its `changes`
    only cover the last refresh."""
    plan = None
    for p in sorted(proposals, key=lambda p: p["observed_at"]):
        if p.get("status") != "uitgevoerd":
            continue
        if p["source"] == "plan":
            plan = p
        elif p["source"] == "herinstap" and p.get("stage") == "alles":
            plan = None
    return plan


def _streak(readings: list[dict], since: str, levels: tuple[str, ...]) -> int:
    """Weekday readings after `since`, newest first, in a row at one of `levels`."""
    n = 0
    for r in sorted(readings, key=lambda r: r["observed_at"], reverse=True):
        day = r["observed_at"][:10]
        if day <= since[:10] or r["level"] not in levels:
            break
        if date.fromisoformat(day).weekday() < 5:
            n += 1
    return n


def reentry_stage(proposals: list[dict], readings: list[dict], nasdaq_drawdown: float | None = None) -> str:
    """What a herinstap may bring back now: "", "helft" or "alles".

    Paul, 30/12/2026: the old rule asked for 20 days of "rustig", and in 81
    readings the monitor was never "rustig". So half goes back after
    RE_ENTRY_DAYS without an alarm, once; the rest keeps the old rule.
    `proposals` = all `sell_proposals` docs, `readings` = all `bubble_monitor`
    docs, `nasdaq_drawdown` = the Nasdaq-100 below its peak as a share (0.12)."""
    plan = standing_plan(proposals)
    if plan is None:
        return ""
    later = [p for p in proposals if p["source"] == "herinstap" and p["observed_at"] > plan["observed_at"]
             and p.get("status") != "vervallen"]
    if any((p.get("status") or "voorgesteld") == "voorgesteld" for p in later):
        return ""  # one is still open
    since = plan["observed_at"]
    if nasdaq_drawdown is not None and nasdaq_drawdown > RE_ENTRY_CRASH:
        return "alles"
    if _streak(readings, since, ("rustig",)) >= RE_ENTRY_DAYS:
        return "alles"
    if not later and _streak(readings, since, ("rustig", "opletten")) >= RE_ENTRY_DAYS:
        return "helft"
    return ""


def reentry_legs(proposals: list[dict], stage: str, value_by_ticker: dict[str, float]) -> tuple[list[Leg], list[Leg]]:
    """The herinstap in euros: what the standing plan really moved, never more
    than Paul holds. "alles" after an executed "helft" is the other half."""
    plan = standing_plan(proposals)
    if plan is None or stage not in STAGES:
        raise ValueError("geen uitgevoerd plan om terug te draaien, of een onbekende stap")
    half_done = any(p["source"] == "herinstap" and p.get("stage") == "helft" and p.get("status") == "uitgevoerd"
                    and p["observed_at"] > plan["observed_at"] for p in proposals)
    share = 0.5 if stage == "helft" or half_done else 1.0
    planned = sum(leg["amount_eur"] for leg in plan["buy"])
    moved = min(plan.get("sold_eur") or planned, planned)
    sell = []
    for leg in plan["buy"]:
        amount = min(leg["amount_eur"] / planned * moved * share, value_by_ticker.get(leg["ticker"], 0.0))
        if amount > 0:
            sell.append(Leg(leg["ticker"], round(amount, 2)))
    return sell, [Leg(DERISK_PLAN["sell_ticker"], round(sum(l.amount_eur for l in sell), 2))]
