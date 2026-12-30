"""Guards on the morning call -- the lessons from NUCL.

Paul, 16/11/2026: "die uranium [...] was toch een misser hoor. dat gaan we
moeten vermijden". The record shows the team proposed NUCL as four separate
ideas between 28/9 and 13/11, and it went wrong in four ways:
1. 28/9: bought to fill a sleeve. That was a rebalancing reason, banned
   since 30/9.
2. 4/10 and 8/11: "uranium on a record, the shares lag". The gap never
   closed, and the call kept leaning on it.
3. 13-15/11: "39% below the top while uranium holds, so overdone". But NUCL
   also holds reactor builders and small-reactor developers that trade on
   AI sentiment. During an AI sell-off they keep falling, whatever uranium
   does. The team judged the label, not the contents.
4. Farah objected on 9/11, 14/11 and 15/11 with the very risk that then
   played out. On 16/11 her own Fed playbook said "mijd NUCL" until 9/12,
   while the call still said buy.

So, before a buy call goes out, four checks. They live in code so a routine
can't skip them:
- PLAYBOOK CONSISTENCY: no buy in a ticker that a naderend or actief playbook
  says to avoid ("mijd").
- NO FALLING KNIFE: a call whose why-now is a drop needs Mila's floor: no new
  closing low for FLOOR_DAYS trading days, from a sourced chart. Otherwise
  the drop's reason must be resolved by a sourced fact.
- LOOK THROUGH THE FUND: for a fund, say what share of it actually follows
  the thesis, from the issuer's factsheet. If that share is below
  MIN_THESIS_SHARE, say what drives the rest.
- THIRD TIME NEEDS A SCORECARD: a third idea on the same ticker within
  REPEAT_WINDOW_DAYS must cite the scorecard of the earlier attempts.

And Paul's own rule, 4/12/2026: "Weinig zin om met beperkt budget in nieuwe
aandelen te stappen". After the team proposed Euronext and CMB.TECH, two new
single stocks, while CEBS, his own copper fund, came second:
- NO NEW SINGLE STOCKS: a new position must be a fund, never a single stock.
- A NEW FUND MUST FILL A GAP: it needs theme_gap, naming the theme that none
  of his positions covers. Otherwise the money goes into what he already holds.
Paul can lift this himself; the team never does.

Correction, 14/12/2026. Paul: "lang geleden dat het team nog eens iets
aanbeval om te kopen he? check eens?" From 4/12 evening to 14/12, 15 of 17
calls said "wacht". The guards stacked up until nothing was left:
- A naderend playbook's "mijd" blocked like an actief one. So "dollar_keert"
  (mijd IWDA) and "recessie_vs" (mijd CEBS, IWVL) froze the core and the
  copper fund for weeks over events that had not happened.
- Together with the caps and the no-new-stocks rule, every one of Paul's
  eight positions was out, and "wacht" was always defensible.
So now:
- ONLY AN ACTIEF PLAYBOOK BLOCKS. A naderend "mijd" is a warning the call must
  name (playbook_warnings), not a veto.
- WACHT HAS A LIMIT (wait_errors): after MAX_WAIT_DAYS of wacht, another
  wacht is only allowed if every held position and IWDA fails a check, and
  the call lists which check each one failed. If any of them passes, the call
  buys it.

Rules review, 14/12/2026. Paul: "als het verbod van nieuwe aandelen niet goed
is moet het er uit. al zijn we ook niet met versnippering. maar ook waar
liggen de kansen en hoe kunnen we een berekende gok wagen". On the team's
proposal: "ik ga mee met jullie". Two changes here:
- THE BAN ON NEW SINGLE STOCKS IS LIFTED, by Paul. A single stock may now be
  bought as a gok, inside the kansbudget (kompas/core/kansbudget.py), with
  its thesis, horizon and kill trigger on paper. Outside the kansbudget a new
  position is still a fund that fills a theme gap.
- THE CORE IS THE DEFAULT (core_default_errors). When nothing beats the core
  today, the call buys IWDA instead of waiting. "wacht" is left for three
  cases: a dated moment within MAX_WAIT_TRADING_DAYS trading days, a bubble
  alarm, or IWDA itself failing a check (an actief playbook saying "mijd").

Theme funds, 30/12/2026. All 13 scored 28-day calls on theme funds trailed
IWDA, by 8 points on average, and NUCL, INRE and CEBS together stood at a
loss while the rest of the portfolio gained. Paul approved: no adding to
theme funds until the scorecard improves (theme_errors). Holding is fine. A
theme fund he doesn't hold may still come in as a gok: small, with a kill
trigger, and its score is what can lift the rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from kompas.core.scorecard import call_ideas

FLOOR_DAYS = 5
MIN_THESIS_SHARE = 0.60
REPEAT_WINDOW_DAYS = 60
MAX_ATTEMPTS = 2  # ideas allowed in the window before the scorecard must be cited
BLOCKING = ("actief",)  # only an event that happened can veto a buy
WARNING = ("naderend",)  # an event that may happen: name it, don't freeze on it
MAX_WAIT_DAYS = 3
MAX_WAIT_TRADING_DAYS = 2  # a dated moment this close may still justify a wacht
CORE = "IWDA"
# Every other fund counts as a theme fund. DTEH = long US treasuries, hedged.
NOT_THEMATIC = ("IWDA", "IWVL", "HLTW", "COSW", "GOLD", "DTEH")
THEME_SCORES_SINCE = "2026-11-16"  # calls from before the NUCL guards don't count
THEME_MIN_SCORED = 3


def _has_ticker(text: str, ticker: str) -> bool:
    return bool(re.search(rf"(?<![A-Z0-9]){re.escape(ticker.upper())}(?![A-Z0-9])", (text or "").upper()))


def _mijd_on(ticker: str, playbooks: list[dict], statuses: tuple[str, ...]) -> list[str]:
    keys = []
    for p in playbooks:
        if p.get("status") not in statuses:
            continue
        for m in (p.get("protect") or []) + (p.get("opportunity") or []):
            if m.get("action") == "mijd" and _has_ticker(m.get("what", "").split(" ")[0], ticker):
                keys.append(p.get("key", "?"))
                break
    return keys


def playbook_blocks(ticker: str, playbooks: list[dict]) -> list[str]:
    """Keys of ACTIEF playbooks with a "mijd" move on this ticker: a veto."""
    return _mijd_on(ticker, playbooks, BLOCKING)


def playbook_warnings(ticker: str, playbooks: list[dict]) -> list[str]:
    """Keys of NADEREND playbooks with a "mijd" on this ticker: the call names
    them as a risk, in a sentence, but they don't stop the buy."""
    return _mijd_on(ticker, playbooks, WARNING)


def wait_streak_days(calls: list[dict]) -> int:
    """Calendar days the newest unbroken run of "wacht" calls spans (0 if the
    newest call isn't a wacht). `calls` may come in any order."""
    ordered = sorted(calls, key=lambda c: c.get("observed_at", ""), reverse=True)
    run = []
    for c in ordered:
        if (c.get("capital_view") or {}).get("action") != "wacht":
            break
        run.append(c)
    if not run:
        return 0
    newest = date.fromisoformat(run[0]["observed_at"][:10])
    oldest = date.fromisoformat(run[-1]["observed_at"][:10])
    return (newest - oldest).days + 1


def wait_errors(calls: list[dict], checks: dict[str, list[str]]) -> list[str]:
    """Before another "wacht": `checks` maps each held ticker and IWDA to the
    reasons it can't be bought today (guard_errors plus a cap_check refusal),
    an empty list when it passes. After MAX_WAIT_DAYS of wacht, a passing
    candidate must be bought instead, and every refusal must be named."""
    days = wait_streak_days(calls)
    if days < MAX_WAIT_DAYS:
        return []
    if not checks:
        return [f"al {days} dagen wacht: toon per positie en voor IWDA welke controle faalt"]
    passing = sorted(t for t, errs in checks.items() if not errs)
    if passing:
        return [f"al {days} dagen wacht, en {', '.join(passing)} haalt alle controles: koop dat in plaats van te wachten"]
    return []


def trading_days_until(today: str, moment: str) -> int:
    """Weekdays after `today` up to and including `moment` (both YYYY-MM-DD).
    0 when the moment is today or past."""
    start = date.fromisoformat(today[:10])
    end = date.fromisoformat(moment[:10])
    n = 0
    d = start
    while d < end:
        d = date.fromordinal(d.toordinal() + 1)
        if d.weekday() < 5:
            n += 1
    return n


def core_default_errors(today: str, core_errors: list[str], moment: str = "", bubble_alarm: bool = False) -> list[str]:
    """Before a "wacht" (14/12): the core is the default answer. `core_errors`
    are IWDA's guard_errors plus a cap_check refusal for today; `moment` is
    the dated event the wacht names (YYYY-MM-DD), if any."""
    if bubble_alarm or core_errors:
        return []
    if moment:
        try:
            days = trading_days_until(today, moment)
        except ValueError:
            return [f"het moment {moment!r} is geen datum"]
        if days <= MAX_WAIT_TRADING_DAYS:
            return []
        return [f"het moment ligt {days} beursdagen weg, meer dan {MAX_WAIT_TRADING_DAYS}: "
                f"{CORE} haalt alle controles, dus koop de kern in plaats van te wachten"]
    return [f"geen gedateerd moment en geen bubbelalarm: {CORE} haalt alle controles, koop de kern"]


def prior_attempts(ticker: str, calls: list[dict], today: str) -> list[str]:
    """Earlier separate ideas on this ticker within the window, as first-call
    timestamps. A run still going today is not counted as an earlier one."""
    end = date.fromisoformat(today[:10])
    found = []
    ideas = call_ideas(calls)
    for i, idea in enumerate(ideas):
        if not _has_ticker(idea.get("subject", ""), ticker):
            continue
        is_current_run = i == len(ideas) - 1
        age = (end - date.fromisoformat(idea["observed_at"][:10])).days
        if not is_current_run and 0 <= age <= REPEAT_WINDOW_DAYS:
            found.append(idea["observed_at"])
    return found


@dataclass(frozen=True)
class CallGuard:
    ticker: str
    is_fund: bool
    dip_call: bool  # is the why-now a drop in price?
    action: str = "verhoog_bestaand"  # the call's capital_view.action
    floor_days: int = 0  # Mila: trading days without a new closing low, from a sourced chart
    floor_source: str = ""
    drop_reason_resolved: str = ""  # or: the sourced fact that ended the drop's cause
    thesis_share: float | None = None  # funds: share of holdings that follows the thesis
    look_through: str = ""  # funds: what the share is made of, and what drives the rest, with the factsheet date
    scorecard_refs: list[str] = field(default_factory=list)  # scorecard docs of earlier attempts
    theme_gap: str = ""  # new fund only: the theme none of Paul's positions covers
    gok: bool = False  # bought inside the kansbudget; then kansbudget.validate_gok applies too


def theme_errors(g: CallGuard, theme_gaps: list[float]) -> list[str]:
    """No buying of theme funds until they earn it. `theme_gaps`: for each
    scored 28-day idea on a theme fund first called since THEME_SCORES_SINCE,
    its change minus IWDA's, in points. The rule lifts at THEME_MIN_SCORED
    ideas that on average at least match IWDA."""
    if not g.is_fund or g.ticker.upper() in NOT_THEMATIC:
        return []
    if g.gok and g.action == "nieuwe_positie":
        return []
    if len(theme_gaps) >= THEME_MIN_SCORED and sum(theme_gaps) / len(theme_gaps) >= 0:
        return []
    return [f"{g.ticker}: geen themafondsen kopen tot minstens {THEME_MIN_SCORED} gescoorde ideeën "
            "gemiddeld gelijk of beter doen dan IWDA (Paul, 30/12)"]


def guard_errors(g: CallGuard, playbooks: list[dict], calls: list[dict], today: str,
                 theme_gaps: list[float] | None = None) -> list[str]:
    errors: list[str] = theme_errors(g, theme_gaps or [])
    if g.action == "nieuwe_positie" and not g.is_fund and not g.gok:
        errors.append(f"{g.ticker}: een los aandeel kan enkel als gok binnen het kansbudget, "
                      "met these, horizon en kill-trigger (Paul, 14/12)")
    if g.action == "nieuwe_positie" and g.is_fund and not g.gok and not g.theme_gap.strip():
        errors.append(f"{g.ticker}: een nieuw fonds moet een thema vullen dat geen enkele positie dekt; "
                      "anders gaat het geld naar wat hij al heeft")
    for key in playbook_blocks(g.ticker, playbooks):
        errors.append(f"{g.ticker}: het draaiboek {key} zegt 'mijd'; de call mag het niet tegenspreken")
    if g.dip_call:
        floor = g.floor_days >= FLOOR_DAYS and g.floor_source.strip()
        if not floor and not g.drop_reason_resolved.strip():
            errors.append(f"{g.ticker}: koopt op een daling zonder bodem (minder dan {FLOOR_DAYS} beursdagen "
                          "zonder nieuw slotdieptepunt) en zonder gebronnd feit dat de oorzaak wegnam: vallend mes")
    if g.is_fund:
        if g.thesis_share is None or not g.look_through.strip():
            errors.append(f"{g.ticker}: kijk door het fonds: welk deel volgt de these, volgens de factsheet?")
        elif g.thesis_share < MIN_THESIS_SHARE and "rest" not in g.look_through.lower():
            errors.append(f"{g.ticker}: slechts {g.thesis_share:.0%} volgt de these; zeg wat de rest drijft")
    earlier = prior_attempts(g.ticker, calls, today)
    if len(earlier) >= MAX_ATTEMPTS and not g.scorecard_refs:
        errors.append(f"{g.ticker}: al {len(earlier)} eerdere ideeën in {REPEAT_WINDOW_DAYS} dagen; "
                      "citeer hun scorekaart voor je het opnieuw voorstelt")
    return errors
