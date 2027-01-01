# Cordon method (doctrine summary)

Cordon collects official warnings that tell people to stay away: US travel advisories and embassy departure status,
the UK's, Canada's and New Zealand's travel advice, CDC's travel health notices, EASA conflict-zone bulletins and the FAA's flight prohibitions and advisories for foreign airspace for aircraft, NGA's navigational warnings for ships, and
the FAA's ground stops, ground delay programs, airport closures and temporary flight restrictions. It states them in the terms of
The Intelligence Company's doctrine kit (`doctrine/kit/`).

## What it collects (about every half hour, GitHub Actions)
- **State Department travel advisories**, from State's official JSON: level 1 to 4 and the full text for about 218
  places. State's dates do not move when the text changes, so a revision is found by hashing the text.
- **Departure status** (authorized or ordered departure, suspended operations): there is no field, so Cordon reads it
  from the advisory text with a phrase set. "Suspended operations" counts only when the sentence names the embassy.
  Every change opens a public review issue for a person to check (label `cordon-review`), and the page says how many
  changes the log holds since it began on 4 Nov 2026. The map shows the status as read while the issue is open. The date the sentence gives for the status is kept as exactly as it
  is given (`measures.effective_date`, with `effective_precision` day, month or year).
- **US embassy alerts**, for every level 3 and 4 country plus a fixed list. Cordon asks each post's own alert feed
  first. When the feed refuses the request or answers with an error page, Cordon runs a Google News search of that
  post's site and keeps the results that are alerts of the last 30 days. The title and date of such an alert come from
  the search, and the item says so. Every answer on 1 Jan 2027 came through the search, and fewer than half of the
  posts answered. The source's health line gives the current counts. A post that does not answer keeps its earlier
  alerts. Silence from a post is not evidence of calm.
- **EASA Conflict Zone Information Bulletins**: number, revision, status and validity date. A bulletin EASA still
  lists as active after its validity date, neither renewed nor withdrawn, is not shown as in force; the source's
  health line counts it.
- **NGA navigational warnings in force**, with positions read from the text and a category from the wording. Each
  daily list opens with the time NGA says it was current; the source's health carries the oldest of them
  (`list_as_of`) and marks the lists late (`list_late`) once that is 30 hours old.
- **FAA National Airspace System status** (`nasstatus.faa.gov/api/airport-events`, the JSON behind the FAA's NAS
  status page; keyless): ground stops, ground delay programs and airport closures in effect, with the reason in the
  FAA's own words and UTC start and end times. Closures to some aircraft only, which the FAA lists as free text, are not read. Each run's count of programs goes to `data/faa_counts.jsonl`.
- **UK FCDO foreign travel advice** (GOV.UK Content API, keyless, Open Government Licence v3.0): for about 226
  countries, the FCDO's "advise against" statements (all travel or all but essential travel, to parts or the whole
  country) and its own one-line note of each update. A country's page is read only when the FCDO updates it.
- **Defense Department releases** (DVIDS news RSS, keyless; public domain unless marked): stories that name an event
  with a public footprint (see "Defense Department releases" below).
- **Official space weather notices**: the ICAO space weather centres' advisories for aviation, NOAA SWPC's
  watches, warnings and alerts, Space Weather Canada's watches and warnings and SIDC's fast warning messages, read
  from Noisefloor's published file (see "Official space weather notices" below).
- **EPA response sites** (`response.epa.gov` site list, keyless): recently opened emergency and time-critical
  responses (see "EPA response sites" below).
- **Coast Guard temporary zones** (Federal Register API, keyless; US Government works): temporary safety and
  security zones under 33 CFR 165 (see "Coast Guard temporary zones" below).
- **FAA temporary flight restrictions** (`tfr.faa.gov`, keyless): the list, and for each TFR its NOTAM text, UTC
  times, floor and ceiling, and the FAA's own outline. Each detail file is read once per NOTAM number.
- **FAA Prohibitions, Restrictions and Notices** (`faa.gov/air_traffic/publications/us_restrictions`, one page,
  keyless; a US Government work, as Cordon reads it, since the FAA states no licence there): for each country or
  region the FAA lists, its Special Federal Aviation Regulations (prohibitions) and its KICZ security NOTAMs
  (prohibitions, advisories of potentially hazardous airspace, and pointers to an SFAR), each with the FAA's own
  title, document and the FIR codes it names; FAA background notices are kept as links. Routing rules for US
  territory, CFR sections, ICAO letters and DOT or OFAC notices on the page are not read. The page gives no dates.
- **Government of Canada travel advice and advisories** (`data.international.gc.ca` open data, keyless, Open
  Government Licence - Canada): for about 230 places, Canada's level (exercise normal security precautions, a high
  degree of caution, avoid non-essential travel, avoid all travel), whether it has regional advisories, and its own
  label and one-line note of each update. One file a run.
- **New Zealand SafeTravel travel advice** (`safetravel.govt.nz/destinations`, keyless; Crown copyright under CC BY
  4.0, credited to the Ministry of Foreign Affairs and Trade): for about 222 destinations, New Zealand's level (no
  advice level, exercise normal safety and security precautions, exercise increased caution, avoid non-essential
  travel, do not travel) and the day of its latest update, from the list the destinations page carries; and from each
  country's page, MFAT's note under its headline, which on every page that has one says other levels apply in some
  areas (MFAT words it four ways; the feed title says "other levels apply in some areas" and keeps MFAT's words in
  `measures.regional_note`). A country page is read only when its update day
  moves.
- **Japan's overseas safety information** (Ministry of Foreign Affairs open data, `ezairyu.mofa.go.jp/opendata/`, keyless
  XML; Government Standard Terms 2.0, compatible with CC BY 4.0, which ask for the source line "外務省 海外安全情報オープンデータ"
  with the page address and a note that the content was edited or processed: Cordon gives both in the feed's
  attribution and on the page). Two kinds of file. The list of the 24 newest notices carries the consular mail from
  Japan's embassies and consulates (general and urgent: demonstrations, shootings, strikes, a named city), spot and
  wide-area information, and danger information, each with the ministry's Japanese headline and lead, the issuing
  mission and a country code; a notice with no country code (some consular mail for the United States) is held and
  counted but not placed. A country's own file gives the danger levels 1 to 4 (危険レベル: exercise caution, avoid
  non-essential travel, do not travel, evacuate) in force somewhere in the country and its latest danger headline.
  Cordon reads a country file (183 exist; Aruba and the US Virgin Islands have none) the first time, when the list shows a
  danger notice newer than the one held for the country, and for the next eight in a fixed hourly rotation, so every
  country is read about once a day. A country's level is its highest in
  force; more than one level means the levels differ by area. **Language:** the ministry publishes no English in these
  files. Cordon keeps the Japanese headline and lead as published (`measures.title_ja`, `lead_ja`) and writes its
  own English title from a fixed glossary only (the info type, the four level names, the country's English name from
  the kit): no machine translation and no paid service, so the headline's subject is not translated. The level
  names are Cordon's rendering with the ministry's Japanese in `measures.advice_ja`. Times are Japan time in the
  source (checked against the file's HTTP Last-Modified) and stored here in UTC. A listing dated more than six hours
  before the run is treated as frozen and the lane fails. Stale after 12 hours (the lists refresh every 5 minutes).
  `data/japan.json` holds the notices of the last 14 days; every notice is first appended to
  `data/japan_notices.jsonl` (committed, append-only, written when first seen and again only if its text changes),
  and nothing is dropped from `japan.json` in a run whose archive write failed.
- **Netherlands travel advice** (Nederland Wereldwijd open data API, `opendata.nederlandwereldwijd.nl`, keyless XML,
  200 documents a request; listed as CC0 1.0 on data.overheid.nl, the API itself stating no licence line; Cordon
  credits the ministry anyway): for 226 destinations the page's introduction (in Dutch), its address and its
  last-modified time. The colour code (groen, geel, oranje, rood: no special security risks; special security risks;
  travel only if essential; do not travel) is read from the sentences of the introduction that say "kleurcode"; the
  highest is the destination's colour, and more than one means the colour differs by area. English words are a
  fixed glossary beside the Dutch (`measures.colour_nl`, `intro_nl`). The ministry's last-modified time moves on
  any edit of the page, so a destination updated in the last 72 hours is listed as routine; only a colour or regional
  colour change Cordon sees is an anomaly. Paging goes by the documents the API returned, not those Cordon kept. A
  destination whose introduction names no colour in a run keeps its last reading, marked `unread_since` (in the feed,
  `measures.unread_since`), so a change across the gap is still recorded, and its title and the page add "last colour
  read; no colour readable since" that time, so it never reads as current advice; one never read, or with an ISO code Cordon
  does not know, is kept in `data/netherlands.json` and not placed. Health counts both.
- **CDC travel health notices** (`wwwnc.cdc.gov/travel/rss/notices.xml`, keyless, US public domain; CDC asks for
  credit, a no-endorsement disclaimer and unaltered substance): every notice in force, at CDC's level (1 Practice Usual
  Precautions to 4 Avoid All Travel), with the disease, CDC's summary, the places it names and CDC's date.

## Anomaly versus warning
Everything Cordon publishes is a measurement of what an authority said (kind observation). A level change or a
departure order in the last 30 days is an anomaly against the previous value; an embassy status also counts from the
day State's own sentence gives, so an order issued before Cordon's first read of it is not missed. An EASA bulletin is
an anomaly for 30 days when it is new by its issue date, when EASA reinstates it, or when its recommendation moves from
caution to do not operate (`measures.alert_reason`). Renewals and reworded bulletins stay routine, and so does a ban
widened to more airspace or more levels: Cordon reads only whether a bulletin says not to operate at all
(`measures.stance`), so a widened ban shows as `changed`. A navigational warning is an anomaly too when it is of a
security incident, mines, piracy, GNSS interference, a launch or a military exercise issued in the last 72 hours,
against the warnings in force
before it; every other warning is routine, and each says whether it is new. An FAA ground stop is an anomaly when
more ground stops are in effect at once than Cordon's own counts make normal (`faa_counts.jsonl`, 30 days: one more
than the 99th percentile, never under 3; a prior of 4 until 72 counts exist), or when the FAA lists it against a
center or the whole system instead of one airport. A single ground stop on a normal day, every ground delay program
and every closure is routine. Cordon reports the reason the FAA lists ("wind", "other") and never infers a cause.
A change of Japan's highest danger level, or of the set of levels in force, or of the Netherlands' colour or the colours
in force, in the last 30 days is an anomaly against the previous value, as is a danger notice Japan tags as raising or
lowering levels in the last 72 hours; Japan's embassy and consulate notices are routine, listed for 72 hours. Cordon
does not rank either government's levels against the other governments'.
A change of the FCDO's statements for a country in the last 30 days is an anomaly against its previous statements;
countries where the FCDO advises against some travel, or that it updated in the last 72 hours, are listed as routine.
Cordon does not rank the FCDO's statements against the State Department's levels. A TFR for security or a
special notice issued in the last 72 hours is an anomaly against the TFRs listed before it, when it is of some
impact and not a re-issue (since 15 Nov 2026, so that alerts weigh what a restriction does). Impact is
measured from the FAA's own outline, floor, ceiling and times: high when within 56 km (30 nm) of one of the FAA's
Core 30 airports with a ceiling of 3,000 ft or more, when it covers 2,500 km2 or more, or when it reaches FL180 (the
floor of Class A) over 500 km2 or more; moderate when it reaches FL180 over 100 km2 or more, covers 250 km2 or more,
or lies within 56 km of a Core 30 airport; low otherwise (since 16 Nov 2026, a smaller column to FL180 or above, such
as a range's 29 km2 munitions test, is low: traffic steps around it) (a small, low TFR away from the busiest airports, as most volcano, fire and range
TFRs are). Low-impact TFRs stay routine. A VIP TFR is an anomaly only at high impact. A re-issue is a new TFR of
the same type whose bounding box overlaps by half or more one Cordon held before it, still listed or gone within 14
days (the FAA cancels a changed TFR and reissues it under a new number); it is routine and names the one it repeats,
unless it is larger (area over 1.25 times, or a higher ceiling). The statutory TFRs over stadiums and Disney parks
are standing; every other TFR is routine. Space operations TFRs are read and
kept in Cordon's data but left off its feed and map: Launch publishes them and marks one issued in the last 72 hours
an anomaly by the same rule (since 14 Nov 2026).
An SFAR or KICZ NOTAM that Cordon saw the FAA list or withdraw for a country or region in the last 30 days makes
that section an anomaly against what the FAA listed before (none on the first read); every other section with an
SFAR or KICZ NOTAM is routine. Cordon reports the FAA's own words (prohibition, advisory, pointer) and does not rank
them against EASA's bulletins. The FAA's notices bind US operators; they are not a statement about other airlines.
A change of Canada's level or regional advisories for a place in the last 30 days is an anomaly against what Cordon
held before; so is an update in the last 72 hours that Canada itself labels an advisory change, or whose note starts
with its risk level section (the label alone missed one: Mexico, 12 Nov 2026). Places above Canada's lowest level or
with regional advisories, and places it updated in the last 72 hours, are listed as routine; editorial changes and
updates to the embassy contacts section alone do not count as updates. Cordon does not rank Canada's levels against
the State Department's or the UK's.
A change of New Zealand's level for a destination, or of its note of other levels in some areas, in the last 30
days is an anomaly against what Cordon held before. Destinations at "Exercise increased caution" or above, with such
a note, or updated in the last 72 hours (MFAT gives the day only) are listed as routine. Cordon does not rank New
Zealand's levels against any other government's.
A CDC notice that Cordon sees appear, or change level, in the last 30 days is an anomaly against the notices it held
before; every other notice is routine, and one CDC dated in the last 72 hours is marked new. A notice CDC withdraws is
recorded as a change. Cordon does not rank CDC's health levels against any travel advisory level.
Cordon gives no probability and no forecast. Those come through warning problem CD-WP-1 and through Verdict, which
scores forecasts of renewals and changes. Cordon does make readings and ratings of its own, by the rules on this page.
It reads departure status from the advisory text, rates how far a US flight restriction affects air traffic, ranks
international NOTAMs by the cause it reads in their text, and marks changes and counts as anomalies.

## Places
Countries are drawn at a label point inside the country (the kit's Natural Earth points), not at the capital. Gaza and
the West Bank, which State files under Israel's code, are placed by hand. NGA positions (degrees and minutes, or degrees, minutes and seconds) are drawn as written, in the
shape the warning's words give: "area bound by" is a polygon, "trackline joining" a line, and "within N miles of" a
position a circle (a 32-sided polygon; NGA's miles are nautical). "Within N miles of trackline joining" is drawn as
the line, with N in `measures.corridor_half_width_m`; circle radii are in `measures.radius_m`. Positions with none of
these words are points. A shape that crosses 180 degrees keeps its longitudes continuous (some run past 180), so it is
drawn across the date line and not the long way round. Warning text over 6,000 characters is cut, and the cut says so.
NGA broadcasts some warnings in two series (NAVAREA XII and HYDROPAC) and neither copy cites the other, so Cordon
matches them on their words: same category, same time groups, and the same positions in the same order, at most a
fifth of them more than 0.05 degrees apart (fewer than three positions must match exactly), from different series.
The hazard is drawn once, under the NAVAREA copy (otherwise the earliest issued); the other copies are listed in
`measures.rebroadcasts` with every position that differs, as each was written, and counted in the health block's
`rebroadcasts_merged`.

Warnings in the `launch` category also carry, from method `cordon-feed-1.1` (17 Nov 2026), their times and hazard as the
warning writes them, for Launch (https://launch.theintelligence.company) to read: `measures.hazard` (rocket launching,
space debris, space vehicle, spacecraft or reentry; null for a missile firing or other wording with none of those),
`measures.windows` (UTC start and end pairs, alternates and daily windows written out; areas opening together are one
window that ends when the last area closes), `measures.window_mode` (single, alternates, daily or list),
`measures.window_text` (the time words as written), `measures.area_windows` (each lettered area's own windows, when the
warning gives them), and `measures.cancels` (each warning it cancels, with that warning's Cordon id). A window whose
date or time does not exist (a typo in the warning) is left out and the rest are kept. The parser was ported from
Orbit's, so NGA's launch warnings are read and parsed once, here.

FAA
programs are drawn at the airport coordinates the FAA publishes with them; a program listed against a center or the
whole system is drawn at the US label point. The FAA's prohibitions and advisories are drawn as the country's outline
on the map and placed at its label point in the feed; the three sections that name a sea or region (Central America's
Pacific waters, the Pacific Ocean, the Persian Gulf and Gulf of Oman) have no point and link the FAA's page. FCDO, Canadian and New Zealand advice is placed at the country's label point (the Azores, which
Canada advises on apart from Portugal, at Ponta Delgada). A CDC notice is placed at the label point of each
country it names: from its Country List when CDC gives one (the pieces after "including" are parts of the country
before them; a territory such as "Azores (Portugal)" is placed in the country in its parentheses), otherwise from the
title. CDC dates notices without a time; Cordon shows that date and keeps the GMT stamp CDC gives. TFRs are drawn with
the outline the FAA publishes (its circles already turned into rings; a circle given only by centre and radius is a
32-sided polygon) and tagged with the country from the FAA's own state field (Puerto Rico, Guam and the other
territories by their own codes, everything else US), not from the outline, because coarse borders would tag a TFR at
Brownsville as Mexico. Standing nationwide TFRs with no area are not listed; the health block counts them (`no_shape`).
US items with a shape (TFRs, FAA programs at their airports) also carry `subdivisions`, the ISO 3166-2 code of each
US state they are in (kit 0.5.7): the FAA's state field for a TFR, else the states the outline or point falls in on
Natural Earth's 1:10m outlines (right to about 1 km at a state line). An item placed at a country's label point gets
none, so a notice for the whole country is never read as one for Kansas.

## Feed contract revision 2.1 (from method `cordon-feed-1.2`, 18 Nov 2026)
The feed states `contract_rev: "2.1"` and the kit it was built with (0.6.2), and each item carries the revision's
fields (`cordon/rev21.py`):

- **Subject** (`subject_id`): the thing an item is a reading of, the same on every run. Most ids are already that (an
  advisory, a notice, a warning, a bulletin), so the subject is the id. An FAA airport program is
  `cordon:faa:<kind>:<airport>`, whatever its start. A TFR re-issued under a new number takes the subject of the TFR it
  replaced once that one has left the FAA's list (the first re-issue of a split takes it; a re-issue listed alongside its
  predecessor is a second restriction and keeps its own); the subject is stamped once in `data/tfr.json` and never
  changed. An embassy alert's subject is its title with the post's own date cut (trailing, in brackets, or after
  "Alert:") and punctuation folded, so a re-dated alert under the same headline is one alert (18 Nov 2026). Only
  the newest post of a subject is an item; the earlier posts' titles, dates and links are in `measures.earlier`.
- **Last change** (`last_change`, `last_change_at`), stated where Cordon's own record knows it: a level raised or
  lowered on the issuer's ladder (State and CDC 1-4, Canada 0-3, New Zealand 1-4; an embassy's status from normal to
  authorized departure, ordered departure, suspended operations), at the time Cordon saw it; a changed statement,
  regional advice, bulletin revision or FAA prohibition list, `changed`; an updated FCDO, Canadian or New Zealand page,
  `changed` at the page's own date; a newly issued TFR, warning or CDC notice, `new` at its issue time; a re-dated
  alert or a re-issued TFR, `changed`. The rest are filled from the history log (`--fill-last-change`).
- **Event time** (`event_start`, `event_end`): when what the notice announces takes effect and ends. An advisory or
  advice page, its date of effect; a CDC notice, a New Zealand page and an EASA bulletin, the day only; a TFR, its
  effective and expiry times; an FAA program, its start and end; a navigational warning, the windows in its own words
  (the launch-window reader, used on every category), else from issue to NGA's cancel time; an alert, its post time.
  The FAA's prohibitions page gives no dates, so those items have none. An embassy's status, the day or month State's
  sentence gives for it (method 1.3); none when it gives only a year or no date, because the advisory's own update
  stamp is not the status's.
- **Indicators** (method 1.3): an embassy status change carries CD-IND-1, an advisory raised to level 4 CD-IND-2, and a
  new, reinstated or strengthened EASA bulletin CD-IND-3. CD-IND-4 (military, launch or mine warnings to mariners) is
  registered but not stated on items: NGA warnings name no country, and the warning problem is kept per country.
- **Place basis**: `subject` for advisories and advice (about the country wherever you are), `location` for TFRs,
  FAA programs and prohibitions, CDC notices, EASA bulletins and embassy alerts. **Sea areas** from the geometry and
  the kit's gazetteer (Natural Earth names no Strait of Hormuz: those warnings fall in the Persian Gulf or the Gulf of
  Oman); `[]` for an item placed at a country's label point, which stands for the country, not a place at sea.
- **Signal**: the level on its own ladder, named with the ladder ("State Dept advisory level 1-4", "Canada risk level
  0-3", "NZ SafeTravel level 1-4", "CDC travel notice level 1-4"), so the ladders never share one scale. NGA and TFR
  anomalies rest on a new warning of a category, not a number, and carry none.
- **Corroboration** (kit D11): an embassy alert is its issuer speaking within its remit, `verified` on one
  official origin; an NGA security warning relays an incident others report, a `lead` on one origin, and its
  verification is left to COP (18 Nov 2026). Advisories, levels and TFRs are notices, not event reports, and
  carry none.
- **Grades**: every source is A2, a reliable source that nothing else has confirmed (kit 0.6.2: credibility 1 needs a
  second independence group).
- **Times**: every item's `published_at` and the feed's `generated_at` are the build time, and the history step runs at
  that time, so no change it records is later than publication. Each source keeps the time it was read
  (`accessed_at`); each health lane gives the newest item it holds (`data_as_of`; NGA, its newest warning).

## Significance of FAA flight restrictions (`tic-significance-0.1`, first part)

`impact` measures what a TFR does to air traffic. `measures.significance` is about the event behind it: its cause, from
the regulation the FAA cites and then the notice's own words, and a tier. Code: `cordon/tfrsig.py`.

- **Cause:** the legal basis sets the group (91.137(a)(1) a hazard to people, 91.137(a)(2) and (a)(3) disaster response,
  99.7 security, 91.141 VIP, 91.145 public events). A word names the cause inside that group and never moves it to
  another. Space operations are Launch's and carry no significance here.
- **Tier:** `notable` when the notice names a hazard to people (a detonation, a toxic release, an eruption) or a re-issue
  is larger than the one before it. The legal basis alone is not enough, and planned work (mine blasting, avalanche
  control, gas venting) stays routine. Two or more date slips along a re-issue chain also make a TFR notable (not
  planned work or an unnamed hazard); one slip is reported in the basis and does not count.
- **Date slips** (`dynamics.date_slips`, the count along the chain, stamped once when a re-issue is first read):
  a re-issue that takes over from its predecessor and starts later. A take-over: the predecessor left the FAA's list at
  most 6 hours before the re-issue was first seen, or at most 2 hours after. It is a slip when the re-issue came before
  the old start, or starts more than 24 hours after the old window ended; a renewal starts where the old window ended
  and is not a slip. A later closure listed alongside the earlier one is another closure. Replay, 14 Nov to 15 Dec 2026:
  8 slips over 260 TFRs (the Iowa move from 20 to 23 Nov, a Miami security closure moved a day, VIP and special
  closures), and no chain with two.
- **Rarity is not measured yet.** The rule needs 90 days of history for a place; Cordon's TFR history starts 14 Nov 2026.
  No TFR can read `significant` until then.
- **In the feed:** a newly issued TFR that is notable for a hazard to people is an `anomaly`, whatever its impact on air
  traffic. Plain re-issues are not.
- **Replay, 14 Nov to 14 Dec 2026:** 8 of the 261 TFRs listed became anomalies on their cause, beside
  55 on their impact. Two of the 8 are the controlled detonation at Middletown, Iowa (6/8596 and 6/9186), which
  `impact` alone rated low.

## Significance of NGA navigational warnings (`tic-significance-0.1`, first part)

`measures.significance` on an NGA warning is about the event behind it, as for TFRs. Code: `cordon/ngasig.py`.

- **Cause:** the warning's category (read from its wording, `navarea.CATEGORIES`) sets the cause group, as a TFR's legal
  basis does: mines and attacks or security incidents at sea are a hazard to people, piracy is security, military
  warnings are military operations, search and rescue is disaster response. A word names the cause inside that group
  and never moves it to another. Restricted areas, pollution and other notices, which state no purpose of their own,
  take their cause from the words; pollution that names a spill or leak is hazardous materials. The navigational
  hazards (wrecks, shoals, cable work, ice, aids to navigation, radio notices) are their own cause, group unknown.
  Email addresses and links are removed before the words are read. Launch warnings are Launch's and GNSS warnings
  Noisefloor's: they carry no significance here.
- **Tier:** `notable` for a hazard to people (mines, an attack on a vessel, a named spill); otherwise `routine`.
- **Rarity is not measured yet.** Cordon has held NGA warnings since 14 Nov 2026, short of the 90 days the rule needs,
  so no warning can read `significant`.
- **In the feed:** the item's tier is unchanged (a new security, mines, piracy, GNSS, launch or military warning is
  still an `anomaly` for 72 hours).
- **On the list of 14 Dec 2026** (408 warnings): 3 mines and 3 security warnings read notable; 382 routine; 20 launch or
  GNSS warnings carry none.

## Defense Department releases (DVIDS, `tic-significance-0.1`, official-release line)

A release that names a place and a time is a footprint too: the Army announced the Iowa Army Ammunition Plant
detonation on DVIDS on 24 Nov 2026, about 11 hours before it. Code: `cordon/dvids.py`; source id `dvids-news`.

- **Read:** DVIDS's news RSS (`dvidshub.net/rss/news`, keyless), the 20 newest stories (about ten hours), every
  30 minutes. Every story read is archived once in `data/dvids_releases.jsonl` (append-only, never pruned) with its
  headline, lead paragraph, time and link; the author's name is not kept.
- **Kept as a release** when the story's words name a cause (a detonation or explosion, a hazardous release, an
  evacuation, a crash, a fire, a disaster, a rescue, a security incident) and, as a second word, a footprint on the
  public (residents, neighbors, the public, an announcement, a closure, an evacuation or exclusion zone, responders,
  people advised to avoid the area), and neither the title nor the lead's first sentence calls it training, an
  exercise, a ceremony, history, a court case or a digest. A medical or casualty evacuation is not an evacuation.
  On the feeds of 16 Dec 2026 (432 stories) no story was kept; the Iowa headline is.
- **Place:** the dateline's state or country, else US state names in the title, then the lead (Georgia and
  Washington only from a dateline). Releases give no outline: an item is placed at state (`admin1`) or country level
  and never drawn.
- **Tier:** the item is `routine` in the feed (a release is a footprint, not a warning). `measures.significance`
  carries the cause and its tier by the tier rule of 0.1. That rule makes a notice `significant` when a hazard to people
  or a disaster response is rare in its region, `notable` when it is a hazard to people, rare, postponed at least twice,
  enlarged, or a temporary restricted, prohibited or danger area that is large for its region, and `routine` otherwise.
  Rarity is not measured for releases, so a release is `notable` for a hazard to people and `routine` otherwise. COP
  joins it with other lines at the same place and time.
- Releases are held 14 days from publication.

## EPA response sites (`tic-significance-0.1`, official-release line)

EPA's On-Scene Coordinators open a site page for a release they are responding to or assessing; the Iowa Army
Ammunition Plant site dates from 18 Nov 2026, before the 25 Nov detonation. Code: `cordon/epa.py`; source id
`epa-response`.

- **Read:** the list of the 25 most recently updated sites across all regions, at most every 6 hours. EPA's
  robots.txt disallows `/svc/` (the per-site RSS), so only the list page is read. Rows are archived in
  `data/epa_sites.jsonl` (append-only). The contact column (an EPA employee) is not read, and a site named for a
  home is carried as "residential site".
- **Kept** when crews are in the field, the response type is Emergency or Time-Critical, and the site was recently
  opened. The list gives no opening date; site numbers rise as sites open, so "recently" means within 200 of the
  highest number seen.
- **Place:** the state (`admin1`), with the city named; never drawn.
- **Tier:** `routine` in the feed. `measures.significance` is `notable` for an Emergency response and `routine` for a
  Time-Critical one, which is mostly planned cleanup. Rarity is not measured.
- Sites are held 14 days from their latest page update.

## Coast Guard temporary zones (`tic-significance-0.1`, official-release line)

A Coast Guard temporary safety or security zone is the waterborne footprint of an event. The Coast Guard often
publishes the rule in the Federal Register after the zone took effect, so this lane records causes for COP to join
with other lines at the same place, and gives a baseline for rarity; it is not an early notice. Code:
`cordon/fedreg.py`; source id `fedreg-33cfr165`.

- **Read:** the Federal Register API's rules citing 33 CFR part 165, at most every 6 hours, asking for the last 14
  days of publications. The first read backfills 400 days. Every rule read is archived in `data/fedreg_zones.jsonl`
  (append-only). The site's HTML pages answer scripts with a CAPTCHA page and are not read.
- **Held:** temporary rules (temporary final or interim rules, and their extensions), for 14 days from publication.
  Permanent zones, notices of enforcement of annual zones, and quarterly listings are archived only. Space-operations
  zones are Launch's and are not held.
- **Cause:** from the title and abstract, first match: public event or display (fireworks, drone shows, races, air
  shows); casualty or accident (collision, sinking, grounding, downed aircraft or power line); pollution or hazardous
  release; unexploded ordnance or explosion; fire; flood, storm or disaster; VIP movement; security zone; military
  activity or test; planned work or vessel movement (construction, dredging, crane transfers, tows, cables). The
  cause groups are the ones the NOTAM ranking uses.
- **Rarity:** temporary rules of the same cause group in the same state in the 365 days before publication: rare
  (none), uncommon (at most two), common. A zone with no state read is counted nationwide. The archive is classified
  again on every read, so a change of cause words applies to the history too.
- **Place:** the state or territory from the title (`admin1`), with the waterway and city named; never drawn.
- **Tier:** `routine` in the feed. `measures.significance` follows the tier rule of 0.1, which the section on Defense
  Department releases states. A zone is significant for a casualty, release, ordnance or disaster cause that is rare in
  the state, and notable for a hazard-to-people cause or a rare one.
  On the 188 temporary rules published 11 Nov 2025 to 16 Dec 2026, 13 read notable and none significant.

## Significance of international NOTAMs (`tic-significance-0.2`, draft, 30 Dec 2026)
Cordon ranks the international NOTAMs it reads through the FAA's NMS-API by the event behind them, not their shape,
following tic-doctrine's `docs/significance.md` (cause, rarity and dynamics, tier). Only what Cordon alone knows is
used: coincidence with other sources and consequence (people and sites inside) come later from COP, so nothing here
is ranked on them. Code: `cordon/significance.py`.

- **Which:** classification INTL, ICAO Q-code subject RT, WU, RD, RR, RA, WE, WM, WH, RP, WD or WR (restrictions and
  warnings). Space operations (Launch's) and GNSS (Noisefloor's) are left out.
- **Cause:** the Q-code subject first: WM, WE, RD and RA are military and test. WH blasting, WD demolition of
  explosives and WR radioactive or toxic materials are a hazard to people only when the text names ordnance, the
  demolition of a structure, an evacuation or a release (a leak, a spill); quarry, mine and avalanche-control blasting
  and forest or crop spraying are scheduled and routine, explosives training (a training word anywhere in the text)
  is military (in the week from 19 Nov 2026, 102 of 111 such notices had no hazard words). RT, RR, RP and WU take
  their cause from the NOTAM's own words (hazard, disaster response, VIP movements and public events, security,
  military), else `unknown`; in an RT, RR or RA area a military word before the hazard or disaster word names the
  area's use, so the area is military ("ACT DUE MIL FLYING ... FOR SAR ... AND FLOOD OR FIRE RELIEF"). A medical
  evacuation ("MEDICAL EMERG EVACUATION", MEDEVAC, CASEVAC) is not an evacuation from a hazard. Fireworks are
  scheduled and routine, under WD and WH too. Launch's launch words make a NOTAM space operations, except a bare
  missile, rocket or stage (military firing, model rockets) and the "space" inside "airspace".
- **Flights let through** (from 0.2): the flights that a NOTAM does not stop are not its cause. Cordon finds the lists
  of such flights before it reads the cause words. In them it sets aside words such as VIP, police, military and
  search and rescue, because in such a list they are kinds of flight. A list opens with a phrase of exemption or
  permission, such as EXCEPT, EXC, EXCLUDING, OTHER THAN, NOT AFFECT, NOT APPLY TO or OVERFLIGHT CLEARED ONLY. It ends
  at a full stop, at a blank line, at the NOTAM's next numbered paragraph, or at the closing bracket when the phrase
  stands in brackets. A list that has numbers or dashes of its own runs to its last item. Some lists close with the
  phrase instead ("VIP FLT AND FLT FOR THEIR SUPPORT, SKED FLT VIA ATS RTE ... NOT AFFECTED"). Such a list starts on
  the line of the phrase. When the lines before also belong to the list, it starts at the beginning of the sentence,
  but it never goes back over the words that say what is closed. Lines that start with a dash and name scheduled,
  international or domestic flights are such a list even without a phrase. For example, "RESTRICTIONS NOT AFFECT: VIP
  FLT AND SUPPORTING FLT" does not make a notice a VIP movement, and "OVERFLIGHT CLEARED ONLY ... CORPS OF STATE
  SECURITY" does not make it a security area.
- **Words that still count** (from 0.2): every other word in such a list counts as usual, because missing a hazard to
  people is the worst error this step can make. "ALL ACFT EXC HEMS TO AVOID AREA: DEMOLITION OF THE SILO" is a hazard
  to people, and aircraft "involved in the exercise" make a notice military. Words such as evacuation, bomb disposal
  and training are set aside only where they name flights ("EVACUATION AND FIRE FIGHTING FLT"). The quoted name of
  another area is set aside too ("EXC ZRT 'LE TOUQUET AIR SHOW'"). A kind of flight still counts where the list states
  a cause: it follows DUE, REASON or a word such as CLOSED or PROHIBITED ("EXC SKED FLT DUE TO VIP FLT"), or a word
  for an event follows it ("VIP MOVEMENT", "MIL TRG"). What stands directly beside the phrase is always let through
  ("SAR OPS NOT AFFECTED"). "NO ENTRY PERMITTED FOR" lets nothing through. Days and hours left out of a schedule ("EXC
  SUN AND PUBLIC HOL") are not an exemption.
- **Airspace reservations** (RA, from 0.2) are military unless their words give a search and rescue, another disaster
  response, or weather-modification flights, which are scheduled and routine.
- **Stated purposes** (from 0.2): a notice that cites 14 CFR 91.141 is a VIP movement, whichever other aircraft it
  names. The word "royal" makes one only before visit, family, movement or flight, because a notice can give the Royal
  Perth Hospital as an address. In an RT, RR or RA area, a stated military purpose ("FOR MIL ACT") comes before a public
  event or a VIP movement that the text names later. The purpose has to name an activity, an exercise, operations,
  training, flying or firing, so airspace closed for a military parade is a public event.
- **Radius, ceiling and centre** (from 0.2) are read from the Q line of the ICAO text, and from the NMS-API's own fields
  only when the Q line does not give them. Those fields are not reliable for the ceiling: of the 11,669 notices measured
  below, 11,094 have a ceiling of 999 in the NMS field and a lower one in the Q line.
- **Rarity:** counted against Cordon's own record of new NOTAMs per flight information region (FIR; the location when
  there is none), Q-code subject and cause group per day, `data/nms_significance.json`, which starts with the archive
  (19 Nov 2026; the lane builds it from the archive's day files itself when it is missing, a few minutes a run, and
  the record is never pruned). A NOTAM counts once, when first seen, however many versions or locations NMS lists.
  `rare` is none of its subject and cause group in the region in the year before (or the whole history, if shorter),
  `uncommon` at most two, `common` the rest; the FIR's ICAO prefix (its first two letters, not a country) is used
  when the FIR's own history is short. A label needs 90 days of history; until then the rarity is `history_short`,
  with the count and the days held. Rarity and size are judged when a NOTAM is first seen. A NOTAM is not judged
  against its own count: another location of a NOTAM already held takes that location's judgement, and a NOTAM the
  record counted before the working chains were lost (a lost Actions cache, or chains saved apart from the committed
  record after a failed data push) is judged with its own count taken off, until the next bulk pull has brought every
  held NOTAM back. After a lost cache the ranked list is rebuilt from the published `significant.json` as well as the
  subsets, so it does not read empty until that bulk. New NOTAMs counted before 30 Dec 2026 were grouped by the causes
  0.1 read, and those counts are kept as they were. A rarity label can therefore compare groups that the two versions
  filled differently. For the same reason Cordon takes a NOTAM's own count off only when its region, subject and cause
  group have a count on the day it was issued or, if there is none on that day, on the next day.
- **Dynamics,** along a chain of replacing NOTAMs: `date_slips` (the start moved later before the earlier start was
  reached: a postponement, not a standing area re-activated day by day), `extended` (end moved later), `enlarged`
  (from 0.2: the Q-line radius is at least 2 NM larger than that of the NOTAM it replaces and its circle has at least
  1.5 times the area, or the ceiling is at least 20 flight levels higher), `cancelled_early`. A Q line gives the radius
  in whole nautical miles, so a step of 1 NM can be rounding. A radius given as 000 is a blank, so a change from 000 is
  a correction and does not count as growth. A ceiling of 999 stands for no limit or for no answer, so a change from or
  to 999 does not count either. `enlarged` is null for a chain that only the 0.1 rule marked, because the sizes that
  rule compared were not kept.
- **Large for the region:** the Q-line circle's area above the 95th percentile of that FIR and subject, once the FIR
  has 90 days of history and 30 are held.
- **Tier:** `significant` only for a rare hazard-to-people cause, or a rare disaster response whose Q-line radius is at
  least 5 NM, so a small fire block is notable at most. A radius of 999 stands for a whole flight information region and
  passes that test. `notable` for a rare notice, a hazard-to-people cause or two or more date slips. When the cause is
  known and not scheduled, an enlarged chain (never an unmanned-aircraft WU notice) and an RT, RP or RD area large for
  its region are notable too. The rest are `routine`. Each item lists its reasons in `reasons`, and `basis` describes
  the notice in one sentence.
- **Country** (from 0.2): `basis` names the country at the centre the Q line gives. When the Q line gives none, or
  gives the blank 0000N00000E, Cordon takes NMS's coordinates field, and after that the centre of the shape NMS gives.
  `basis` names no country at sea. A notice for a whole flight information region can have its centre in a neighbouring
  country: one Kolkata notice gives a centre in Bangladesh.
- **Out of scope:** volcano notices (QWW), conflict-zone cautions (QAF) and overflight bans (QRO) are not ranked
  subjects, so they are never in `significant.json`. Cordon's FAA prohibitions and EASA's conflict-zone bulletins cover
  part of what QAF and QRO notices say.
- **What 0.2 changed:** ten of the twelve notices that 0.1 ranked notable on 30 Dec 2026 were there for growth alone,
  and none of the ten is notable under 0.2. Three days of the archive (19 Nov, 15 Dec and 29 Dec 2026) hold 11,669
  notices of these subjects. The two versions read a different cause in 175 of them, and 160 of those changes come from
  the rule on flights let through. Both versions read the same four notices as a hazard to people.
- **Published** as `/data/notams/significant.json` (notable and significant, active or still to come), listed in
  `index.json` under `significance`. No feed items yet.

## Official space weather notices

Cordon lists what an authority issued about space weather, beside its other official notices:

- **ICAO space weather advisories.** Four centres issue them for aviation: SWPC (the United States), PECASUS (a
  European consortium), ACFJ (Australia, Canada, France and Japan) and CRC (China and Russia). An advisory names an
  effect (GNSS: satellite navigation; HF COM: high-frequency radio; SATCOM: satellite communications; RADIATION:
  radiation at flight levels), a level (MOD, moderate, or SEV, severe), an area and a time. Cordon shows the level
  the centre observed; a level the centre only forecast is called a forecast and never shown as observed.
- **NOAA SWPC watches, warnings and alerts** of the last 72 hours, with their extensions and cancellations. A watch
  is NOAA's forecast that conditions are possible; a warning says they are expected soon or occurring; an alert says
  a threshold was reached. A G, R or S level on a message is NOAA's own scale level. Summaries are left out.
- **Space Weather Canada watches and warnings** (Natural Resources Canada, the Canadian Space Weather Forecast
  Centre), from its Space Weather Alerts feed: one notice per watch or warning statement, with the phenomenon as it
  names it (for example "major geomagnetic storm"), the zone it names (for example the auroral zone; some name
  none) and the window it gave. A watch is its forecast; a warning says the activity is occurring or imminent. Its
  notes of solar flares are left out.
- **SIDC fast warning "PRESTO" messages**, from the Solar Influences Data analysis Center of the Royal Observatory
  of Belgium (the regional warning centre for Belgium), in its own words. A message carries no validity window, so
  it is listed for 72 hours from its issue with the status "issued". SIDC's "ALL QUIET" alert and its daily
  bulletin are information, not a watch or warning, and are left out; Noisefloor shows them.

**One collector.** Cordon does not fetch the centres, NOAA, Space Weather Canada or SIDC. Noisefloor collects them once and publishes one file
(contract `nf-swx/1`, about hourly); Cordon reads that file each run (`cordon/swx.py`). Noisefloor reads the
advisories from NOAA's bulletin server, which keeps only the latest bulletin per office, so an advisory replaced
between two of its runs is missing. It leaves the centres' tests out and keeps a copy of each bulletin, which the
notice links to.

**Scope: the notice here, the storm elsewhere.** Cordon carries what an authority issued: the advisory or message,
who issued it, the area and time it gave, and its ending. The storm itself, as a natural hazard with its measured
levels, is Elements' subject, and the measurements are Noisefloor's. No item appears in both: Cordon publishes no
level of its own and no storm item, and Elements does not republish the notices.

**Tier.** Every notice is routine: a level is the issuer's classification, quoted as the issuer's. Cordon holds no
baseline for these notices, so none is marked unusual.

**Area.** The area is given in the centre's words and as the bands it stated (`measures.area_box`), nothing finer.
The feed item has no geometry. Cordon's own map draws the area of an advisory in force when the centre stated it as
latitude bands (HNH, MNH, EQN, EQS, MSH, HSH, each 30 degrees of latitude) with or without a longitude range: one
rectangle per run of touching bands, across the antimeridian where the range crosses it, and every longitude when the
centre gave none. An area stated as a polygon, the dayside or the nightside is not drawn, and neither is one whose
bands Cordon cannot match to the centre's text. Ended advisories and the other issuers' notices are not drawn.

**Level and area of an event.** Noisefloor links a centre's advisories into one event by the advisory each says it
replaces, and gives the event the highest level the centre observed and the area of that observation. Cordon lists
and draws those. While the event is in force the centre's newest advisory may state a lower level or another area;
the notice links to that newest bulletin and to every earlier one (`measures.bulletins`). A Space Weather Canada zone is given by the
name the notice uses (`measures.zone`); Cordon holds no outline for it.

**Endings.** An advisory ends when its centre says so; it stays listed for 72 hours after its end, marked ended. A
NOAA message past the end of its window is marked ended. One with no end is marked "issued": an alert says a threshold
was reached, not that the condition still holds. A message that a later one continues or extends (the same NOAA code
and the same start time) is marked "replaced". Noisefloor's file does not say which message a NOAA
cancellation cancels, so Cordon lists the cancellation as its own notice and links it to nothing. A Space Weather
Canada statement is ended when its window has passed or when the notice words it as past ("was in effect"), and
stays listed for 72 hours after. Each of its notices states what was in effect when it was issued and neither it nor
SIDC says what a notice replaces, so a statement in a notice that is no longer the authority's newest is marked
"replaced": that means only that a later notice exists (`measures.later_notice`), which is Noisefloor's reading of
the order of issue.

**Credit and terms.** Space Weather Canada's notices are reproduced under the Canada.ca terms (non-commercial
purposes, with the title, the author and a statement that it is a copy of the version at its address); SIDC's under
the Royal Observatory of Belgium's data policy (private, educational or scientific purposes, with the source address
and the name of the project; commercial use only with written consent). Each item carries the authority's credit
line (`measures.credit`), links to the authority's own page and names Noisefloor's kept copy (`measures.kept_copy`).

**No current reading.** A read counts only when the file is `nf-swx/1`, was generated within 6 hours and does not
mark the source stale; for Space Weather Canada and SIDC the file must also give a read of that authority within 6
hours. Each of the four issuers has its own health line. Otherwise the notices held are kept and the source shows as failing; after 6 hours without a
good read they are withheld. An empty list from a good read means none on file; a failed read never means that.

## Gaps and no data
A source that fails keeps its last good data and is marked in `data/health.json`; the page shows its age. NGA
serves one daily file per area: when one fails and the others answer, that area keeps its earlier warnings, the
health detail and `held_areas` say so, and after 48 hours held its warnings are withheld. Embassy
posts have refused Cordon's requests for their alert feeds since 31 Oct 2026, so those alerts depend on a search and
many posts have none. FAA programs last hours,
so the FAA list goes stale after 3 hours without a good fetch and is then withheld; from a held list (the latest fetch
failed) a program past its listed end time is dropped. TFRs go stale after 6 hours without a good list; a TFR past
its own expiry is dropped and counted (`expired`). Canada's index, New Zealand's list, CDC's notices and the FAA's prohibitions page go stale after 48 hours. The FCDO list goes stale after 48 hours; a country page that fails
keeps its last statements and is asked for again on the next run.
