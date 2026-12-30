"""Poort 3 (Geheugen/opslag) — write payloads for the Google Sheet adapter.

Honest platform constraint, stated once here instead of implied everywhere:
`ArtifactData` (like `mcp__Google_Drive__read_file_content`) is an MCP tool
only callable from inside a live Claude/Claude Code session — there is no
API key or SDK in this repo that lets a bare `python cycle.py` reach it.
That is why this module stops at building the write payloads (pure, tested
below) rather than performing the write itself.

The runbook for a real cycle, executed by whatever Claude session is
running it:
    1. Call mcp__Google_Drive__download_file_content(fileId=AANDELEN_SHEET_ID,
       exportMimeType="text/csv"), base64-decode .content (UTF-8). This
       exports the "live" tab only, which holds everything Pijler B needs.
       (read_file_content no longer returns complete rows — see parser.py.)
    2. snapshot = parser.parse_aandelen_csv(csv_text)
    3. result  = reconcile.reconcile(snapshot)
    4. if not result.ok: stop, do not write, report the diff.
    5. else: build_batch(snapshot, result) -> pass the returned list
       straight to the ArtifactData `batch` call, with `if_version` filled
       in from whatever `get`/`list` returned for each doc just before
       writing (never write blind — see README, "De Kompas-database").
       Also delete every doc stale_position_doc_ids() names — a sold
       position must not linger in wallet-positions.

Everything below this point is pure and unit-tested against the fixture.
"""

from __future__ import annotations

from datetime import datetime, timezone

import re
import unicodedata

from kompas.core.allocation import AllocationView, validate_allocation
from kompas.core.capital_call import CapitalCall, validate_capital_call
from kompas.core.roundup import PortfolioRoundup, validate_roundup
from kompas.core.schema import PortfolioSnapshot, Position, ReconciliationResult, WatchlistEntry
from kompas.core.signal import Signal, validate_signal
from kompas.core.synthesis import Synthesis, validate_synthesis

AANDELEN_SHEET_ID = "1l1XSohzp0wS8JAQFaMTGkJe0zrur1BKbZdkbN6MLR7A"

# This Kompas build's own artifact + database — created 18/9/2026,
# separate from the old Stocazzo-linked Kompas artifact
# (https://claude.ai/code/artifact/9f6bc549-e4df-4082-874b-cf5907bbaab0).
# That one is NOT this project's database; an earlier version of this
# file pointed at it by mistake, carried over from the original design
# doc's description of the old system. Never write to that URL from here.
ARTIFACT_URL = "https://claude.ai/artifact/9NceTjMZzLgV99KMEGGh1e"


def wallet_state_doc(
    result: ReconciliationResult, refreshed_at: str, day_change_eur: float | None = None
) -> dict:
    return {
        "path": "wallet/state",
        "value_eur": result.computed_value_eur,
        "cost_eur": result.computed_cost_eur,
        "gain_eur": result.computed_gain_eur,
        "gain_pct": result.computed_gain_pct,
        "day_change_eur": day_change_eur,
        "reconciled": result.ok,
        "refreshed_at": refreshed_at,
    }



def _position_doc_id(position: Position) -> str:
    """Ticker alone is not unique: the real portfolio holds IWDA on both
    AMS and LON as separate positions. Composite id, found by trying to
    write the real data, not assumed up front."""
    return f"{position.ticker}-{position.exchange}"


def wallet_position_doc(position: Position, refreshed_at: str, total_value_eur: float | None = None) -> dict:
    weight = round(position.value_eur / total_value_eur * 100, 2) if total_value_eur else None
    return {
        "path": f"wallet-positions/{_position_doc_id(position)}",
        "name": position.name,
        "ticker": position.ticker,
        "exchange": position.exchange,
        "type_effect": position.type_effect,
        "currency": position.currency,
        "qty": position.qty,
        "cost_eur": position.cost_eur,
        "value_eur": position.value_eur,
        "gain_eur": position.gain_eur,
        "gain_pct": position.gain_pct,
        "day_change_pct": position.day_change_pct,
        "weight_pct": weight,
        "refreshed_at": refreshed_at,
    }


def stale_position_doc_ids(existing_doc_ids: list[str], snapshot: PortfolioSnapshot) -> list[str]:
    """wallet-positions docs that no longer match a live position (sold, or
    moved exchange). build_batch only sets current positions, so without
    this a sold position would keep showing up forever."""
    current = {_position_doc_id(p) for p in snapshot.positions}
    return sorted(d for d in existing_doc_ids if d not in current)


def watchlist_doc(entry: WatchlistEntry, refreshed_at: str) -> dict:
    return {
        "path": f"watchlist/{entry.ticker}",
        "name": entry.name,
        "ticker": entry.ticker,
        "exchange": entry.exchange,
        "type_effect": entry.type_effect,
        "currency": entry.currency,
        "set_date": entry.set_date,
        "reference_value_eur": entry.reference_value_eur,
        "current_value_eur": entry.current_value_eur,
        "opportunity_gain_eur": entry.opportunity_gain_eur,
        "opportunity_gain_pct": entry.opportunity_gain_pct,
        "refreshed_at": refreshed_at,
    }


def meta_refresh_doc(
    result: ReconciliationResult,
    refreshed_at: str,
    changes: list[dict] | None = None,
    previous_refreshed_at: str | None = None,
) -> dict:
    return {
        "path": "meta/last_refresh",
        "pijler": "B",
        "reconciled": result.ok,
        "diffs": result.diffs,
        "watchlist_count": result.watchlist_count,
        "refreshed_at": refreshed_at,
        # What Paul bought or sold between the previous refresh and this
        # one. Both Routines must read this before making the free-money call:
        # a call that repeats itself after Paul already followed it is the
        # exact failure this field exists to prevent.
        "changes": changes or [],
        "previous_refreshed_at": previous_refreshed_at,
    }


def cycle_a_doc(
    at: str,
    run: str,
    signals_written: int,
    syntheses_written: int,
    call_written: bool,
    note: str = "",
) -> dict:
    """`meta/last_cycle_a` -- written at the end of EVERY Pijler A cycle,
    also an empty one. Paul, 6/10/2026: "en stilgevallen? laatste update is
    van gisteren avond?" -- the 09:12 cycle had run, found nothing material
    and kept the call, but the page only showed the newest signal's time,
    so an honest empty cycle looked like a dead one."""
    if run not in ("morning", "evening"):
        raise ValueError(f"run must be 'morning' or 'evening', not {run!r}")
    if min(signals_written, syntheses_written) < 0:
        raise ValueError("counts can't be negative")
    return {
        "path": "meta/last_cycle_a",
        "pijler": "A",
        "at": at,
        "run": run,
        "signals_written": signals_written,
        "syntheses_written": syntheses_written,
        "call_written": call_written,
        "note": note.strip(),
    }


def bubble_reading_doc(reading: "BubbleReading") -> dict:
    """`bubble_monitor/{date}` -- one reading per evening (a rerun the same
    day overwrites it). See kompas/core/bubble_monitor.py."""
    from kompas.core.bubble_monitor import INDICATORS, level, validate_bubble_reading

    result = validate_bubble_reading(reading)
    if not result.ok:
        raise ValueError(f"bubble reading failed validation, not writing: {result.errors}")
    order = list(INDICATORS)
    return {
        "path": f"bubble_monitor/{reading.observed_at[:10]}",
        "level": level(reading),
        "note": reading.note.strip(),
        "observed_at": reading.observed_at,
        "indicators": [
            {
                "key": r.key,
                "name": INDICATORS[r.key][0],
                "status": r.status,
                "evidence": r.evidence.strip(),
                "source": r.source.strip(),
            }
            for r in sorted(reading.readings, key=lambda r: order.index(r.key))
        ],
    }


def sell_proposal_doc(
    proposal: "SellProposal", value_by_ticker: dict[str, float], previous: list[dict] | None = None
) -> dict:
    """`sell_proposals/{date}` -- see kompas/core/sell_proposal.py.

    `previous` = every doc in `sell_proposals`. Required for source "plan", so
    the brake against a second shift can't be skipped by accident."""
    from kompas.core.sell_proposal import plan_repeat_errors, validate_sell_proposal

    if proposal.source == "plan":
        if previous is None:
            raise ValueError("a plan proposal needs `previous`: read all `sell_proposals` docs and pass them")
        repeat = plan_repeat_errors(previous)
        if repeat:
            raise ValueError(f"the de-risk plan already ran, not writing: {repeat}")

    result = validate_sell_proposal(proposal, value_by_ticker)
    if not result.ok:
        raise ValueError(f"sell proposal failed validation, not writing: {result.errors}")
    return {
        "path": f"sell_proposals/{proposal.observed_at[:10]}",
        "source": proposal.source,
        "status": "voorgesteld",
        "sold_eur": 0.0,
        "sell": [{"ticker": l.ticker, "amount_eur": l.amount_eur} for l in proposal.sell],
        "buy": [{"ticker": l.ticker, "amount_eur": l.amount_eur} for l in proposal.buy],
        "reasoning": proposal.reasoning.strip(),
        "costs": proposal.costs.strip(),
        "undo": proposal.undo.strip(),
        "signal_refs": proposal.signal_refs,
        "playbook": proposal.playbook,
        "gok": proposal.gok,
        "stage": proposal.stage,
        "observed_at": proposal.observed_at,
    }


def compass_doc(reading: "CompassReading") -> dict:
    """`compass/{date}` -- the Kompasroos, see kompas/core/compass.py."""
    from kompas.core.compass import THEMES, validate_compass

    result = validate_compass(reading)
    if not result.ok:
        raise ValueError(f"compass reading failed validation, not writing: {result.errors}")
    by_key = {s.key: s for s in reading.stances}
    return {
        "path": f"compass/{reading.observed_at[:10]}",
        "note": reading.note.strip(),
        "observed_at": reading.observed_at,
        "themes": [
            {"key": k, "name": THEMES[k], "stance": by_key[k].stance,
             "reason": by_key[k].reason.strip(), "source": by_key[k].source.strip()}
            for k in THEMES
        ],
    }


def playbook_doc(playbook: "Playbook") -> dict:
    """`playbooks/{key}` -- one living doc per what-if, see kompas/core/playbook.py."""
    from kompas.core.playbook import validate_playbook

    result = validate_playbook(playbook)
    if not result.ok:
        raise ValueError(f"playbook failed validation, not writing: {result.errors}")

    def moves(ms):
        return [{"action": m.action, "what": m.what.strip(), "why": m.why.strip()} for m in ms]

    return {
        "path": f"playbooks/{playbook.key}",
        "key": playbook.key,
        "what_if": playbook.what_if.strip(),
        "when": playbook.when.strip(),
        "status": playbook.status,
        "status_reason": playbook.status_reason.strip(),
        "source": playbook.source.strip(),
        "watch": [w.strip() for w in playbook.watch],
        "protect": moves(playbook.protect),
        "opportunity": moves(playbook.opportunity),
        "shift_max": playbook.shift_max,
        "undo": playbook.undo.strip(),
        "scenario_links": playbook.scenario_links,
        "updated_at": playbook.updated_at,
    }


def scenario_snapshot_doc(snapshot: "ScenarioSnapshot") -> dict:
    """`scenario_monitor/{date}` -- see kompas/core/scenario_monitor.py."""
    from kompas.core.scenario_monitor import SCENARIOS, any_acute, validate_scenarios

    result = validate_scenarios(snapshot)
    if not result.ok:
        raise ValueError(f"scenario snapshot failed validation, not writing: {result.errors}")
    order = list(SCENARIOS)
    return {
        "path": f"scenario_monitor/{snapshot.observed_at[:10]}",
        "any_acute": any_acute(snapshot),
        "note": snapshot.note.strip(),
        "observed_at": snapshot.observed_at,
        "scenarios": [
            {
                "key": r.key,
                "name": SCENARIOS[r.key][0],
                "status": r.status,
                "evidence": r.evidence.strip(),
                "source": r.source.strip(),
                "impact": SCENARIOS[r.key][4],
            }
            for r in sorted(snapshot.readings, key=lambda r: order.index(r.key))
        ],
    }


def portfolio_day_change_eur(positions: list[Position]) -> float | None:
    """Today's move in EUR from each position's Change(vsYday%). Shares
    bought during the day count as if held all day -- a small overstatement,
    stated here rather than hidden."""
    known = [p for p in positions if p.day_change_pct is not None]
    if not known:
        return None
    return round(sum(p.value_eur * p.day_change_pct / (100 + p.day_change_pct) for p in known), 2)


def position_changes(previous_qty: dict[str, float], snapshot: PortfolioSnapshot) -> list[dict]:
    """Quantity changes per wallet-positions doc id since the previous
    refresh: buys, sells, new and closed positions."""
    current = {_position_doc_id(p): p for p in snapshot.positions}
    out: list[dict] = []
    for doc_id in sorted(set(previous_qty) | set(current)):
        before = previous_qty.get(doc_id, 0.0)
        after = current[doc_id].qty if doc_id in current else 0.0
        if after != before:
            ticker = current[doc_id].ticker if doc_id in current else doc_id.split("-")[0]
            out.append({"doc_id": doc_id, "ticker": ticker, "before": before, "after": after, "delta": after - before})
    return out


def _slugify(text: str) -> str:
    """A signal's doc id: readable, stable, ASCII-safe for the path grammar."""
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", normalized).strip("-").lower()
    return slug or "signal"


def signal_event_doc(signal: Signal, *, is_technical: bool = False) -> dict:
    """Poort 1's write payload for one signal into the `events` collection.

    Raises ValueError if the signal fails validate_signal — this function
    will not build a payload for a signal that could not be published, the
    same discipline as build_batch trusting reconciliation.ok: the caller
    is expected to have validated already, but this is cheap enough and
    consequential enough (bad data landing in the memory store) to check
    again here rather than only document the expectation.
    """
    result = validate_signal(signal, is_technical=is_technical)
    if not result.ok:
        raise ValueError(f"signal failed validation, not writing: {result.errors}")

    doc_id = f"{_slugify(signal.subject)}-{signal.observed_at[:10]}-{_slugify(signal.role)}"
    return {
        "path": f"events/{doc_id}",
        "role": signal.role,
        "subject": signal.subject,
        "text": signal.text,
        "source": signal.source,
        "source_tier": signal.source_tier,
        "magnitude": signal.magnitude,
        "timeframe_horizon": signal.timeframe_horizon,
        "data_confidence": signal.data_confidence,
        "signal_confidence": signal.signal_confidence,
        "chart_timeframe": signal.chart_timeframe,
        "related_positions": signal.related_positions,
        "related_watchlist": signal.related_watchlist,
        "conflict_note": signal.conflict_note,
        "relevant": signal.relevant,
        "closed_reason": signal.closed_reason,
        "observed_at": signal.observed_at,
    }


def synthesis_doc(synthesis: Synthesis) -> dict:
    """Poort 1's write payload for one Synthesis into the `synthesis`
    collection -- a separate collection from `events` on purpose: this
    combines existing signals by reference (signal_ids), it never
    duplicates or replaces them. Same validate-before-build discipline as
    signal_event_doc.
    """
    result = validate_synthesis(synthesis)
    if not result.ok:
        raise ValueError(f"synthesis failed validation, not writing: {result.errors}")

    doc_id = f"{_slugify(synthesis.subject)}-{synthesis.observed_at[:10]}"
    return {
        "path": f"synthesis/{doc_id}",
        "subject": synthesis.subject,
        "narrative": synthesis.narrative,
        "signal_ids": synthesis.signal_ids,
        "red_team": {
            "objection": synthesis.red_team.objection,
            "survives": synthesis.red_team.survives,
        },
        "related_positions": synthesis.related_positions,
        "related_watchlist": synthesis.related_watchlist,
        "relevant": synthesis.relevant,
        "closed_reason": synthesis.closed_reason,
        "observed_at": synthesis.observed_at,
    }


def capital_call_doc(call: CapitalCall) -> dict:
    """Poort 1's write payload for the cycle's ONE free-money answer -- its
    own `capital_calls` collection, one document per cycle, never per
    signal or per synthesis. See kompas/core/capital_call.py for why this
    replaced the old per-item capital_view.
    """
    result = validate_capital_call(call)
    if not result.ok:
        raise ValueError(f"capital call failed validation, not writing: {result.errors}")

    doc_id = _slugify(call.observed_at)
    return {
        "path": f"capital_calls/{doc_id}",
        "subject": call.subject,
        "considered": call.considered,
        "capital_view": {
            "action": call.capital_view.action,
            "reasoning": call.capital_view.reasoning,
            "trigger": call.capital_view.trigger,
        },
        "observed_at": call.observed_at,
        **({"entry": {"instrument_close": call.entry.instrument_close.strip(),
                      "iwda_close": call.entry.iwda_close.strip(),
                      "source": call.entry.source.strip(), "as_of": call.entry.as_of.strip()}}
           if call.entry else {}),
        **({"gok": call.gok.strip()} if call.gok.strip() else {}),
    }


def portfolio_roundup_doc(roundup: PortfolioRoundup) -> dict:
    """The evening round-up -- `portfolio_roundups/{date}`, one per evening
    (a rerun the same evening overwrites it). Carries its own copy of the
    evening's totals because wallet/state is overwritten every refresh and
    the round-up should keep saying what it was written against."""
    result = validate_roundup(roundup)
    if not result.ok:
        raise ValueError(f"roundup failed validation, not writing: {result.errors}")

    return {
        "path": f"portfolio_roundups/{roundup.observed_at[:10]}",
        "text": roundup.text,
        "value_eur": roundup.value_eur,
        "day_change_eur": roundup.day_change_eur,
        "gain_eur": roundup.gain_eur,
        "gain_pct": roundup.gain_pct,
        "observed_at": roundup.observed_at,
    }


def allocation_view_doc(view: AllocationView) -> dict:
    """The team's allocation view -- `allocation_views/{date}`; the newest
    one is the current view, older ones stay as the record of how the
    team's steering changed and why."""
    result = validate_allocation(view)
    if not result.ok:
        raise ValueError(f"allocation view failed validation, not writing: {result.errors}")
    return {
        "path": f"allocation_views/{view.observed_at[:10]}",
        "sleeves": [
            {"name": s.name, "low_pct": s.low_pct, "high_pct": s.high_pct, "holdings": s.holdings, "reasoning": s.reasoning}
            for s in view.sleeves
        ],
        "narrative": view.narrative,
        "red_team": {"objection": view.red_team.objection, "survives": view.red_team.survives},
        "trigger": view.trigger,
        "observed_at": view.observed_at,
    }


def split_path(path: str) -> tuple[str, str]:
    """'wallet-positions/IWDA-AMS' -> ('wallet-positions', 'IWDA-AMS').

    ArtifactData's batch writes take `collection` and `doc_id` separately,
    not one path string — this is the one place that seam is crossed.
    """
    collection, _, doc_id = path.rpartition("/")
    if not collection or not doc_id:
        raise ValueError(f"not a collection/doc_id path: {path!r}")
    return collection, doc_id


def build_batch(
    snapshot: PortfolioSnapshot,
    result: ReconciliationResult,
    refreshed_at: str | None = None,
    previous_qty: dict[str, float] | None = None,
    previous_refreshed_at: str | None = None,
    include_watchlist: bool = True,
) -> list[dict]:
    """The full write set for one Pijler B cycle. include_watchlist=False
    when the export copy lost its tail (kompas/pijler_b/export.py): the
    positions are still reconciled against the sheet's summary row, but a
    shortened watchlist must neither overwrite nor delete anything. Caller must check
    result.ok first — this function does not check it for you, on purpose:
    a cycle script that calls build_batch without checking ok first is a
    bug the type checker/reviewer should catch, not something this
    function should silently guard.
    """
    refreshed_at = refreshed_at or datetime.now(timezone.utc).isoformat()
    docs = [wallet_state_doc(result, refreshed_at, portfolio_day_change_eur(snapshot.positions))]
    docs += [wallet_position_doc(p, refreshed_at, result.computed_value_eur) for p in snapshot.positions]
    if include_watchlist:
        docs += [watchlist_doc(w, refreshed_at) for w in snapshot.watchlist]
    changes = position_changes(previous_qty, snapshot) if previous_qty is not None else []
    docs.append(meta_refresh_doc(result, refreshed_at, changes, previous_refreshed_at))
    return docs


def briefing_doc(briefing: "Briefing") -> dict:
    """`briefing/{date}-{edition}` -- the day's edition, see kompas/core/briefing.py.
    A rerun of the same edition overwrites it."""
    from kompas.core.briefing import validate_briefing

    result = validate_briefing(briefing)
    if not result.ok:
        raise ValueError(f"briefing failed validation, not writing: {result.errors}")
    return {
        "path": f"briefing/{briefing.observed_at[:10]}-{briefing.edition}",
        "edition": briefing.edition,
        "headline": briefing.headline.strip(),
        "intro": briefing.intro.strip(),
        "essentials": [{"label": e.label, "text": e.text.strip()} for e in briefing.essentials],
        "items": [{"kind": i.kind, "text": i.text.strip(), "source": i.source.strip()} for i in briefing.items],
        "pulse": [{"name": p.name.strip(), "value": p.value.strip(), "change": p.change.strip(),
                   "source": p.source.strip(), "as_of": p.as_of.strip()} for p in briefing.pulse],
        "observed_at": briefing.observed_at,
    }


def gok_doc(gok: "Gok", open_gokken: list[dict], value_by_ticker: dict[str, float],
            amount_eur: float, budget_share: float) -> dict:
    """`gokken/{ticker}-{date}` -- a gok from the kansbudget, see kompas/core/kansbudget.py.
    Written with status "voorgesteld" by the call that proposes it; the
    evening portfolio round sets "gekocht" once the refresh shows the buy,
    "vervallen" after a week without it, "gesloten" after a gok-exit."""
    from kompas.core.kansbudget import validate_gok

    result = validate_gok(gok, open_gokken, value_by_ticker, amount_eur, budget_share)
    if not result.ok:
        raise ValueError(f"gok failed validation, not writing: {result.errors}")
    return {
        "path": f"gokken/{gok.ticker}-{gok.opened_at[:10]}",
        "ticker": gok.ticker,
        "name": gok.name.strip(),
        "is_fund": gok.is_fund,
        "thesis": gok.thesis.strip(),
        "kill_trigger": gok.kill_trigger.strip(),
        "horizon_until": gok.horizon_until,
        "opened_at": gok.opened_at,
        "call_ref": gok.call_ref,
        "on_watchlist": gok.on_watchlist,
        "why_not_watchlist": gok.why_not_watchlist.strip(),
        "status": gok.status,
        "closed_reason": gok.closed_reason.strip(),
        "budget_share": budget_share,
    }


def playbook_review_doc(review: "PlaybookReview", held: set[str] | None = None) -> dict:
    """`playbook_reviews/{date}` -- Farah's weekly session, see kompas/core/playbook.py.
    Candidates are stored strongest first."""
    from kompas.core.playbook import validate_review

    result = validate_review(review, held)
    if not result.ok:
        raise ValueError(f"playbook review failed validation, not writing: {result.errors}")
    ranked = sorted(review.candidates, key=lambda c: -c.disruption)
    return {
        "path": f"playbook_reviews/{review.observed_at[:10]}",
        "chair": review.chair,
        "added": review.added,
        "retired": list(review.retired),
        "verdict": review.verdict.strip(),
        "candidates": [
            {"key": c.key, "what_if": c.what_if.strip(), "hits": list(c.hits), "disruption": c.disruption,
             "why": c.why.strip(), "when": c.when.strip(), "source": c.source.strip(),
             "impact": c.impact, "impact_basis": c.impact_basis.strip()}
            for c in ranked
        ],
        "observed_at": review.observed_at,
    }


def call_score_doc(score: "CallScore") -> dict:
    """`scorecard/call-{idea}-{horizon}d` -- see kompas/core/scorecard.py."""
    from kompas.core.scorecard import call_verdict, validate_call_score

    result = validate_call_score(score)
    if not result.ok:
        raise ValueError(f"call score failed validation, not writing: {result.errors}")
    return {
        "path": f"scorecard/call-{score.idea}-{score.horizon_days}d",
        "kind": "call",
        "ref": score.idea,
        "subject": score.subject,
        "given_at": score.given_at,
        "horizon_days": score.horizon_days,
        "change_pct": score.change_pct,
        "bench_change_pct": score.bench_change_pct,
        "verdict": call_verdict(score.change_pct, score.bench_change_pct),
        "prices": score.prices.strip(),
        "source": score.source.strip(),
        "observed_at": score.scored_at,
    }


def playbook_score_doc(score: "PlaybookScore") -> dict:
    """`scorecard/draaiboek-{key}` -- see kompas/core/scorecard.py."""
    from kompas.core.scorecard import validate_playbook_score

    result = validate_playbook_score(score)
    if not result.ok:
        raise ValueError(f"playbook score failed validation, not writing: {result.errors}")
    return {
        "path": f"scorecard/draaiboek-{score.key}",
        "kind": "draaiboek",
        "ref": score.key,
        "subject": score.what_if.strip(),
        "verdict": score.verdict,
        "disruption_then": score.disruption_then,
        "what_happened": score.what_happened.strip(),
        "source": score.source.strip(),
        "observed_at": score.scored_at,
    }


def sector_compass_doc(reading: "SectorReading", held_tickers: set[str] | None = None) -> dict:
    """`sector_compass/{date}` -- the Sectorkompas, see kompas/core/sector_compass.py.
    `held_tickers`: the tickers in wallet-positions, for the position dots."""
    from kompas.core.sector_compass import (SECTOR_FUNDS, SECTORS, positions_x, team_tilt, tilt_words,
                                            validate_sector_reading)

    result = validate_sector_reading(reading)
    if not result.ok:
        raise ValueError(f"sector reading failed validation, not writing: {result.errors}")
    held = held_tickers or set()
    by_key = {s.key: s for s in reading.stances}
    x = positions_x()
    tilt = team_tilt(reading.stances)
    return {
        "path": f"sector_compass/{reading.observed_at[:10]}",
        "note": reading.note.strip(),
        "observed_at": reading.observed_at,
        "tilt": tilt,
        "tilt_words": tilt_words(tilt),
        "sectors": [
            {"key": k, "name": SECTORS[k][0], "group": SECTORS[k][1], "examples": SECTORS[k][2], "x": x[k],
             "stance": by_key[k].stance, "reason": by_key[k].reason.strip(), "source": by_key[k].source.strip(),
             "positions": sorted(t for t, sec in SECTOR_FUNDS.items() if sec == k and t in held)}
            for k in SECTORS
        ],
        "gold": {"stance": reading.gold.stance, "reason": reading.gold.reason.strip(), "source": reading.gold.source.strip()},
        "wind": ({"direction": reading.wind.direction, "evidence": reading.wind.evidence.strip(),
                  "source": reading.wind.source.strip(), "as_of": reading.wind.as_of.strip()}
                 if reading.wind else None),
    }
