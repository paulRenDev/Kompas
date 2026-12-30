# Kompas — startpunt voor elke chat

Kompas is Pauls signalenmotor en portefeuillecompagnon. Elke chat begint
zonder geheugen. De kennis zit nooit in een chat, maar op drie vaste
plaatsen:

1. **Deze repo**: de code (`kompas/`) en het beslissingslogboek in
   `README.md`.
2. **De Kompas-database**: het artifact
   `https://claude.ai/artifact/9NceTjMZzLgV99KMEGGh1e`
   (slug `43cdb22d-3231-402a-988d-60d21e5a3d2d`).
3. **De geplande taken** die Kompas elke dag laten draaien (zie hieronder).

Lees dit bestand eerst. Daarna de README-secties die je vraag raken.

## Wat oud is: niet gebruiken

- **Stocazzo** (`paulRenDev/Stocazzo`) is het oude project. Lees er geen
  posities of signalen uit, schrijf er niets naar en stel er geen fixes
  voor voor. Zijn `real_holdings.json` en scanner staan stil.
- **Het oude Kompas-artifact**
  (`https://claude.ai/code/artifact/9f6bc549-e4df-4082-874b-cf5907bbaab0`):
  nooit naar schrijven.
- De plugin-skill `beurs-kompas` (Google Sheet + beleggersbelangen.nl) is
  verouderd. Gebruik de skill `kompas-update` in deze repo.

## De database: waar de toestand staat

Lezen en schrijven gaat via de artifact-databasetools (`db_list`,
`db_query`, `db_get`, `db_write`; in geplande taken heet dit de
`ArtifactData`-tool). Pin elke write met de versie die je las.

| Collectie | Wat | Wie schrijft |
|---|---|---|
| `wallet-positions/<ticker>-<beurs>` | Pauls echte posities: qty, cost_eur, value_eur, gain, weight, day_change | Portefeuille-taak |
| `wallet/state`, `meta/last_refresh` | Totalen, wat Paul kocht of verkocht (`changes`) | Portefeuille-taak |
| `watchlist/<ticker>` | Namen die Paul volgt. **Geen bezit.** | Portefeuille-taak |
| `briefing/<datum>-<editie>` | De dagkrant (ochtend, middag, avond) | Signalencyclus, middagtaak |
| `capital_calls` | De call van het team: wat zou je vandaag kopen en waarom nu | Signalencyclus (ochtend), portefeuille-taak (avond) |
| `events`, `synthesis` | Signalen van de analisten en Vera's synthese | Signalencyclus |
| `bubble_monitor/<datum>` | AI-bubbelmonitor: zes indicatoren, niveau rustig/opletten/alarm | Signalencyclus (avond) |
| `scenario_monitor/<datum>` | Risicoscenario's | Signalencyclus (avond) |
| `sector_compass/<datum>` | Sectorkompas: standpunt per sector en goud | Signalencyclus (avond) |
| `playbooks`, `playbook_reviews` | Draaiboeken "wat als..." | Signalencyclus, Farah (zondag) |
| `gokken` | Kansbudget: voorgestelde en gekochte gokken | Calls + portefeuille-taak |
| `sell_proposals` | Verkoopvoorstellen, alleen volgens `sell_proposal.py` | Signalencyclus; `status`: portefeuille-taak |
| `allocation_views` | Teamverdeling: een vangrail, geen to-do | Portefeuille-taak |
| `portfolio_roundups/<datum>` | Avondoordeel over de portefeuille | Portefeuille-taak |
| `scorecard` | Hoe de calls het deden tegenover IWDA | Scorekaart-taak, Farah |
| `meta/last_cycle_a`, `meta/last_attempt` | Spoor van elke cyclus, ook een lege | Signalencyclus, portefeuille-taak |

Posities komen **altijd** uit `wallet-positions`. Nooit uit een
screenshot, een oude json of het geheugen van een chat. Kijk naar
`refreshed_at` en zeg hoe oud de cijfers zijn.

## De geplande taken (de motor)

Elke taak start een verse sessie, koppelt deze repo, leest de README en de
database, en schrijft terug. Tijden in UTC, tenzij anders vermeld.

| Taak | Wanneer | Doet |
|---|---|---|
| Kompas — avondupdate portefeuille | weekdagen 06:45 en 16:45 | Sheet inlezen, `wallet-positions` verversen; 's avonds ook roundup en call |
| Kompas — Pijler A signalencyclus | dagelijks 07:00 en 16:00 | Signalen, syntheses, briefing; ochtend: call; avond: bubbelmonitor, scenario's, draaiboeken, Sectorkompas |
| Kompas — middageditie | weekdagen 12:40 Brussel | `briefing/<datum>-middag` |
| Kompas — scorekaart | weekdagen 21:13 Brussel | Scores van calls na 7 en 28 dagen |
| Kompas — Farah's facts & fortunes | zondag 20:20 Brussel | Wekelijkse draaiboeksessie en scorekaart |

`.github/workflows/kompas-cycle.yml` draait alleen op testdata
(`tests/fixtures`) en schrijft niets naar de database. De echte cyclus
zit in de geplande taken.

## Het beslissingslogboek (README.md)

Elke sectie is een beslissing van Paul, met datum en zijn eigen woorden.
**Een nieuwere sectie gaat voor een oudere.** De belangrijkste op dit
moment:

- "Taiwan op de radar, ook op wereldvlak" (30/12/2026): zesde
  risicoscenario, met een draaiboek zodra het stijgt.
- "Themafondsen op slot en een haalbare weg terug" (30/12/2026): geen
  NUCL, INRE of CEBS bijkopen tot de scorekaart verbetert.
- "Het plan loopt één keer: een rem op een tweede verschuiving"
  (30/12/2026).
- "Spelregels herbekeken: de kern als standaard, een kansbudget, twee tabs"
  (14/12/2026): IWDA is de standaard, kansbudget van 10%, losse aandelen
  enkel als gok.
- "Te veel remmen: vijftien keer \"wacht\"" (14/12/2026).
- "Het Sectorkompas vervangt de Kompasroos" (4/12/2026).
- "De NUCL-misser: vier vragen voor elke koopcall" (16/11/2026).
- "Pijngrens, scorekaart en feedback zonder invloed op Farah" (16/11/2026):
  pijngrens 20%.
- "Geen EUR 100 meer: de vrij-geldvraag" (26/10/2026).
- "AI-bubbelmonitor" en "Verkopen mag, onder een plan" (9/10/2026).

Het team: Vera (synthese), Naomi (fundamentals), Mila (technische
analyse), Farah (red team).

## Werkwijze in een chat

- Vraagt Paul een update, een editie, zijn posities, de bubbelmonitor of
  wat het team denkt: gebruik de skill `kompas-update`. Lees eerst de
  database, zoek pas daarna extra nieuws.
- Schrijf in de chat niet naar collecties die een geplande taak beheert,
  tenzij Paul het uitdrukkelijk vraagt.
- Nooit een koers, ticker, aankoop of bron verzinnen. Wat je niet vindt,
  laat je weg of noem je onbekend.
- Paul handelt zelf. Alles is advies, nooit een order.
- Taal: Nederlands, kort en direct. Marktreactietaal, politiek neutraal
  ("de beurs reageert negatief", nooit "slecht nieuws").

## Kennis terugschrijven: zo groeit Kompas, niet de chat

Neemt Paul in een chat een beslissing of geeft hij een nieuwe regel:

1. Voeg een gedateerde sectie toe bovenaan het logboek in `README.md`, met
   zijn eigen woorden en wat er verandert.
2. Pas de code in `kompas/core/` aan als de regel mechanisch is, met een
   test.
3. Verwijst een geplande taak naar die regel, zeg Paul dan welke taak een
   aangepaste prompt nodig heeft.
4. Lever het op als PR. Wat niet in de repo, de database of een taak staat,
   is na de chat verloren.

## Code en tests

- Tests: `python3 -m unittest discover -s tests` (alleen standaardbibliotheek).
- `web/index.html` is de live pagina. Voor elke publicatie geldt de
  validatietrio uit de README ("Publicatiemechaniek"), en de live versie
  loopt gelijk met `main`.
