---
name: kompas-update
description: Pauls beursupdate vanuit Kompas. Gebruik wanneer Paul vraagt om een update, een editie (ochtend, middag, avond), zijn posities of portefeuille, de bubbelmonitor, de risicoscenario's, het Sectorkompas, wat het team denkt of aanraadt, of een vraag over een positie (IWDA, IWVL, NUCL, HLTW, COSW, INRE, GOLD, CEBS). Ook bij "kompas", "check mijn posities", "nieuws van de bubbelmonitor", "vraag aan het team".
---

# Kompas-update

Een update in de chat bouwt op wat Kompas al weet. Lees eerst de database,
zoek pas daarna extra nieuws. Lees `CLAUDE.md` voor de collecties en de
regels.

Database: artifact slug `43cdb22d-3231-402a-988d-60d21e5a3d2d`
(`https://claude.ai/artifact/9NceTjMZzLgV99KMEGGh1e`).

## Stap 1: lees de toestand

Met `db_list`, `db_query` of `db_get`:

- `wallet-positions`: de posities. Noteer `refreshed_at`.
- `meta/last_refresh`: wat Paul sinds de vorige verversing kocht of verkocht.
- De nieuwste `briefing`-doc: welke editie, wanneer, wat de essentials zeggen.
- De nieuwste `capital_calls`-doc: wat het team voorstelt en wat het idee
  zou doden.
- De nieuwste `bubble_monitor`, `scenario_monitor` en `sector_compass`.
- `playbooks` met status naderend of actief, en open `gokken`.
- `meta/last_cycle_a`: draaide de laatste cyclus, en wanneer.

Kies de nieuwste doc met `orderBy` op het datumveld (`observed_at`,
`refreshed_at`) of op de doc-id, die met de datum begint.

Is `refreshed_at` ouder dan een beursdag, of mist een doc van vandaag
terwijl de taak al had moeten draaien: zeg dat, en zoek de oorzaak in
`meta/last_attempt` en de geplande taken.

## Stap 2: vul aan, alleen waar nodig

- Is de editie van vandaag er al (ochtend na 07:05 UTC, middag na 11:45
  UTC op weekdagen), vertrek daarvan en zoek alleen wat erna gebeurde.
- Koersen: Alpha Vantage `GLOBAL_QUOTE` (bv. `IWDA.AMS`, `IWVL.LON`,
  `NUCL.PAR`, `CEBS.DEX`; hoogstens 1 aanvraag per seconde) of Euronext.
  EUR/USD via Financial Modeling Prep `forex-quote`.
- Nieuws met een bron en een datum. Geen bron, dan niet vermelden.

## Stap 3: het antwoord

Nederlands, kort, opsommingen. Geen vleierij. Zeg het als een positie zwak is.

**Kompas — [editie], [datum]**

- **In het kort**: twee of drie zinnen. De markt, het team, wat Paul doet
  ("Niets: ..." mag).
- **Portefeuille**: tabel met positie, gewicht, waarde, +/− tegenover de
  aankoopprijs, dagbeweging. Totaal bovenaan. Vermeld hoe oud de cijfers zijn.
  IWDA staat er twee keer (AMS en LON). Tel die samen bij elk oordeel over
  gewicht.
- **Het team**: de call in één zin, met Farah's bezwaar en wat het idee zou
  doden.
- **Monitoren**: bubbelmonitor (niveau, wat veranderde), risicoscenario's
  (enkel stijgend of acuut), draaiboeken die naderen of actief zijn.
- **Let op**: het volgende gedateerde moment, met dag en uur.
- **Bronnen**: lijst met links.

Bij een vraag over één beslissing (bv. "verkopen en terugkopen in EUR?"):
antwoord eerst met ja of nee en waarom, daarna de cijfers. Geef bull en
bear waar dat iets toevoegt.

## Regels

- Posities alleen uit `wallet-positions`. De watchlist is geen bezit.
- Nooit iets uit Stocazzo of het oude Kompas-artifact.
- Schrijf niet naar de database vanuit een chat, tenzij Paul het vraagt.
- Nieuwe beslissing van Paul? Volg "Kennis terugschrijven" in `CLAUDE.md`.
- Alles is advies. Paul handelt zelf.
