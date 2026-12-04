"""The Sectorkompas -- where the team stands across the whole market.

Paul, 4/12/2026: "mijn kompas bovenaan vind ik niet relevant. zou je een
voorstel kunen doen voor een kompas dat uiteenlopende sectoren behandeld en
misschien defensief en dunamishc verwerktn". The Kompasroos
(kompas/core/compass.py) showed six themes of his own portfolio, which
rarely moved and said nothing about the market around it.

The new kompas lays eleven sectors on one dial, from defensive to cyclical.
The order follows Morningstar's three super sectors (defensive, sensitive,
cyclical), a public classification Paul can check. It is not the team's
invention. Real estate is cyclical there because it moves hard with interest
rates. The right end is called "cyclisch", not "dynamisch": the axis measures
how much a sector moves with the economy and rates, not how much it grows.
- Each sector gets the team's stance (positief / neutraal / voorzichtig),
  with one sentence and a source. A stance changes only on a sourced fact,
  never on a red day.
- The red needle is COMPUTED from those stances (team_tilt). The team cannot
  set it apart from its own judgments.
- The dashed needle is the market wind: which side the market rewarded over
  the past month, from a sourced overview of sector returns. If no reliable
  figure is found, there is no wind. Nothing is filled in.
- A dot marks a sector where Paul holds a targeted position (SECTOR_FUNDS).
  IWDA and IWVL span every sector, so they get no dot.
- Gold is not a sector. It is his insurance, and it gets its own small lamp.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

STANCES = ("positief", "neutraal", "voorzichtig")
STANCE_SCORE = {"positief": 1, "neutraal": 0, "voorzichtig": -1}
GROUPS = ("defensief", "gevoelig", "cyclisch")  # Morningstar super sectors
WIND = {"defensief": -0.6, "evenwicht": 0.0, "cyclisch": 0.6}  # where the dashed needle points

# key -> (name, Morningstar group, what is in it). Display order, left to right.
SECTORS: dict[str, tuple[str, str, str]] = {
    "nutsbedrijven": ("Nutsbedrijven", "defensief", "stroom, gas, water, netten"),
    "basisconsumptie": ("Basisconsumptie", "defensief", "voeding, verzorging, supermarkten"),
    "gezondheidszorg": ("Gezondheidszorg", "defensief", "farma, biotech, medische technologie"),
    "telecom_media": ("Telecom & media", "gevoelig", "telecom, internetplatformen, media"),
    "energie": ("Energie", "gevoelig", "olie, gas, uranium"),
    "industrie": ("Industrie", "gevoelig", "machines, defensie, transport, elektrificatie"),
    "technologie": ("Technologie", "gevoelig", "chips, software, hardware"),
    "grondstoffen": ("Grondstoffen", "cyclisch", "metalen, mijnen, chemie"),
    "consument": ("Consument (niet-essentieel)", "cyclisch", "auto's, webwinkels, reizen, restaurants, luxe"),
    "financiele": ("Financiële", "cyclisch", "banken, verzekeraars, beurzen"),
    "vastgoed": ("Vastgoed", "cyclisch", "kantoren, woningen, logistiek; hangt vooral aan de rente"),
}

# Paul's targeted positions and the sector each one aims at. Broad funds
# (IWDA, IWVL) and gold are deliberately absent.
SECTOR_FUNDS: dict[str, str] = {
    "HLTW": "gezondheidszorg",
    "COSW": "basisconsumptie",
    "CEBS": "grondstoffen",
    "INRE": "nutsbedrijven",
    "NUCL": "energie",
}


def positions_x() -> dict[str, float]:
    """Each sector's place on the axis, evenly spaced from -1 (most defensive)
    to +1 (most cyclical), in SECTORS order."""
    keys = list(SECTORS)
    step = 2 / (len(keys) - 1)
    return {k: round(-1 + i * step, 4) for i, k in enumerate(keys)}


@dataclass(frozen=True)
class SectorStance:
    key: str  # a key of SECTORS, or "goud"
    stance: str  # one of STANCES
    reason: str  # one plain sentence, the why
    source: str  # the team doc or outside source it rests on, with a date


@dataclass(frozen=True)
class MarketWind:
    direction: str  # a key of WIND
    evidence: str  # e.g. "defensieve sectoren +2,1%, cyclische -1,4% over november"
    source: str
    as_of: str  # the period, e.g. "november 2026" or "4/11-4/12"


@dataclass(frozen=True)
class SectorReading:
    stances: list[SectorStance]  # one per sector in SECTORS
    gold: SectorStance  # key "goud"
    note: str  # Vera: what moved since the last reading, one or two sentences
    observed_at: str  # RFC3339, the real time of writing
    wind: MarketWind | None = None


@dataclass(frozen=True)
class SectorValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)


def team_tilt(stances: list[SectorStance]) -> float:
    """-1 (fully defensive) .. +1 (fully cyclical). Positive on a defensive
    sector, or cautious on a cyclical one, pulls the needle left."""
    x = positions_x()
    num = sum(STANCE_SCORE.get(s.stance, 0) * x.get(s.key, 0) for s in stances)
    return round(num / sum(abs(v) for v in x.values()), 4)


def tilt_words(tilt: float) -> str:
    if tilt <= -0.15:
        return "leunt defensief"
    if tilt >= 0.15:
        return "leunt cyclisch"
    return "staat in evenwicht"


def _in_future(ts: str) -> bool:
    try:
        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t > datetime.now(timezone.utc) + timedelta(minutes=10)


def validate_sector_reading(r: SectorReading) -> SectorValidationResult:
    errors: list[str] = []
    keys = [s.key for s in r.stances]
    missing = [k for k in SECTORS if k not in keys]
    if missing:
        errors.append(f"sectoren ontbreken: {missing}")
    unknown = [k for k in keys if k not in SECTORS]
    if unknown:
        errors.append(f"onbekende sectoren: {unknown}")
    if len(set(keys)) != len(keys):
        errors.append("een sector staat er twee keer in")
    for s in list(r.stances) + [r.gold]:
        if s.stance not in STANCES:
            errors.append(f"{s.key}: stand {s.stance!r} is geen van {STANCES}")
        if not s.reason.strip():
            errors.append(f"{s.key}: zonder reden is een stand een gevoel")
        if not s.source.strip():
            errors.append(f"{s.key}: waar komt deze stand vandaan?")
    if r.gold.key != "goud":
        errors.append("gold moet key 'goud' hebben")
    if r.wind is not None:
        if r.wind.direction not in WIND:
            errors.append(f"marktwind {r.wind.direction!r} is geen van {tuple(WIND)}")
        for name, text in (("evidence", r.wind.evidence), ("source", r.wind.source), ("as_of", r.wind.as_of)):
            if not text.strip():
                errors.append(f"marktwind zonder {name}: laat de wind dan weg")
    if not r.note.strip():
        errors.append("note ontbreekt")
    if not r.observed_at.strip():
        errors.append("observed_at ontbreekt")
    elif _in_future(r.observed_at):
        errors.append("observed_at ligt in de toekomst: gebruik het echte tijdstip")
    return SectorValidationResult(ok=not errors, errors=errors)
