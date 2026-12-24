# Cordon

**Where governments and aviation and maritime authorities are warning people away, on one map.**
Map: https://cordon.theintelligence.company/ · Feed: https://cordon.theintelligence.company/data/feed.geojson

History: every item Cordon has published is kept after it leaves the feed, in `data/history/` (the doctrine kit's
history log, `tic-history/1`), from the first run after 14 Nov 2026. The items that ended in the last 7 days are at
https://cordon.theintelligence.company/data/ended.geojson (not drawn on the map, not in the feed).

Cordon collects official warnings every hour, straight from the issuing authorities:

| Source | What it gives | Licence |
|---|---|---|
| US Department of State travel advisories (official JSON) | Level 1 to 4 and the full text for about 218 places | US public domain (seals and logos restricted) |
| Embassy departure status, read from that text | Authorized or ordered departure, suspended operations | as above |
| US embassy alerts (each post's RSS) | Security, demonstration, health and weather alerts | US public domain |
| EASA Conflict Zone Information Bulletins (CSV export) | Airspaces to avoid, with each bulletin's expiry | EASA content, reused with acknowledgement |
| NGA navigational warnings in force (MSI daily lists, or its API when that is current) | Launches, military activity, mines, GNSS trouble and other hazards to ships | US public domain |
| FAA National Airspace System status (the JSON behind nasstatus.faa.gov) | Ground stops, ground delay programs and airport closures in effect, with the FAA's airport coordinates | US Government work (17 U.S.C. 105); the FAA states no licence |
| FAA temporary flight restrictions (tfr.faa.gov list and detail files) | Space launches and recoveries, security, VIP movements, fires and other hazards, with the FAA's own outline and UTC times | US Government work (17 U.S.C. 105); the FAA states no licence |
| FAA Prohibitions, Restrictions and Notices (faa.gov/air_traffic/publications/us_restrictions) | US flight prohibitions (SFARs) and security NOTAMs (KICZ: prohibitions, advisories, pointers) for foreign airspace, by country or region | US Government work (17 U.S.C. 105); the FAA states no licence |
| FAA NOTAM Management Service API (NMS-API; Cordon holds the suite's keys) | International NOTAMs that Cordon ranks notable or significant (cause, rarity in their FIR, changes, size), with the issuing state's own text and an area read from it; and the space-operations NOTAMs Launch reads, in `/data/notams/launch.json` | FAA NMS-API terms of service (7 Oct 2026): redistribution allowed; not FAA data as published by Cordon, and not the authoritative source for NOTAMs issued outside the United States |
| CDC travel health notices (Travelers' Health RSS) | Disease outbreak notices at CDC's four levels, with the places each names | US public domain; Source: CDC, available free at wwwnc.cdc.gov/travel/notices; no endorsement by CDC, HHS or the US Government is implied |
| New Zealand SafeTravel travel advice (MFAT; the destination list in safetravel.govt.nz/destinations, and country pages) | New Zealand's level for about 222 destinations, the date of each update, and each country page's note of other levels in some areas | Crown copyright, CC BY 4.0 (Ministry of Foreign Affairs and Trade) |
| Government of Canada travel advice and advisories (open data index) | Canada's level for about 230 places, its regional advisories, and its note of each update | Open Government Licence - Canada |
| Japan's overseas safety information (Ministry of Foreign Affairs open data: the newest notices, and one file per country) | Japan's danger level (1 to 4) for 183 countries, and the warnings its embassies and consulates post (demonstrations, shootings, strikes in a named city), in Japanese as published with an English title from a fixed glossary | Government Standard Terms 2.0, compatible with CC BY 4.0: 出典：外務省 海外安全情報オープンデータ (https://www.ezairyu.mofa.go.jp/html/opendata/index.html); edited and processed by Cordon, not produced by the Government of Japan |
| Netherlands travel advice (Nederland Wereldwijd open data API) | The Netherlands' colour code (green, yellow, orange, red) for 226 destinations, and where it differs by area | CC0 1.0 (as listed on data.overheid.nl); credited to the Ministerie van Buitenlandse Zaken |
| UK FCDO foreign travel advice (GOV.UK Content API) | Where the UK advises against all or all but essential travel, and the FCDO's note of each update, for about 226 countries | Open Government Licence v3.0 |
| DVIDS news RSS (Defense Department releases) | Releases that name an event with a public footprint: headline, lead paragraph and link | Public domain unless marked (DVIDS copyright page); some items may be owned by third parties and carry their own rights |
| EPA on-scene coordinator response sites (response.epa.gov) | Newly opened emergency and time-critical response sites, from the list page only | US federal government website; no reuse terms found, and individual EPA pages may carry their own copyright conditions |
| Federal Register API (Coast Guard temporary rules under 33 CFR 165) | Temporary safety and security zones, with their place and effective dates | US Government work (17 U.S.C. 105); the site's HTML terms pages are not read |
| Space weather notices (ICAO centres, NOAA SWPC, Space Weather Canada, SIDC), read from Noisefloor's nf-swx/1 file | Watches, warnings and advisories as issued; Cordon states no level of its own | SWPC: US Government work. Space Weather Canada: Canada.ca terms, non-commercial reproduction with attribution. PECASUS, ACFJ and CRC: no terms stated; facts credited to the issuing centre. SIDC: Royal Observatory of Belgium data policy, private, educational or scientific purposes with the source address and project name, commercial use only with written consent |

OSAC is not used: its terms bar republishing.

## How it reads the sources

- State's dates do not move when an advisory changes, so Cordon finds revisions by hashing the text.
- State's country codes are mostly FIPS 10-4. Fourteen advisories use ISO or State's own codes (Switzerland comes as
  "SR"), so the title decides for those. Gaza and the West Bank, filed under Israel's code, are placed by hand.
- Departure status has no field. Cordon reads it from the text with a phrase set; "suspended operations" counts only
  when the sentence names the embassy. A country whose advisory says there is no US embassy, or names a protecting
  power, reads "no_post". Every change in State's text that moves the status is flagged for a person to review.
- NGA warnings are plain text. Cordon reads the positions written in them, draws an "area bound by" as a polygon,
  sorts each warning into a category from its wording, and drops self-cancelling notices and in-force lists.
- FAA programs are reported as the FAA lists them, reason included ("wind", "other"); Cordon adds no cause. A ground
  stop is an anomaly when more are in effect at once than Cordon's own 30-day count makes normal, or when the FAA lists
  one against a center or the whole system. ATCSCC advisory text is not read: fly.faa.gov answered "No message" to
  plain requests on 13 Nov 2026.
- TFRs are drawn with the FAA's own outline. Space operations TFRs are left to Launch
  (https://launch.theintelligence.company), which marks a new one the same way. A security or special TFR issued in
  the last 72 hours is an anomaly; the standing statutory TFRs over stadiums and Disney parks never are. Nationwide notices with no area
  are counted in the health block, not listed.
- The FAA's SFARs and KICZ NOTAMs for foreign airspace are listed per country or region, titled by the strongest
  (prohibition, advisory, pointer). One that appears or is withdrawn makes the section an anomaly for 30 days; the
  page gives no dates, so a NOTAM's year is read from its number. They bind US operators only.
- International NOTAMs are ranked by Cordon's own significance method (cause from the Q-code, then the NOTAM's own
  words; rarity against Cordon's record of new NOTAMs per FIR, which needs 90 days before it labels anything; changes
  along a chain of replacements; size for the FIR). Notable and significant ones are items, in the NOTAM's own words;
  only a significant one issued in the last 72 hours is an anomaly. The area is the shape the text draws where Cordon
  can read it, else the Q line's circle, marked approximate. The D) schedule is read into UTC windows where it can be
  read in full (not sunrise or sunset). Space operations NOTAMs are Launch's: Cordon publishes them, with the same
  areas and windows, in `/data/notams/launch.json` and ranks none of them.
- The FCDO's statements are reported as the FCDO words them; a change in the last 30 days is an anomaly. Cordon does
  not rank them against the State Department's levels. A country's page is read only when the FCDO updates it.
- Canada's levels are reported in Canada's words; a level or regional-advisory change in the last 30 days, or an
  update Canada itself marks as an advisory change, is an anomaly. Editorial changes and updates to embassy contacts
  alone are not listed as updates.
- New Zealand's levels are reported in MFAT's words; a level change, or a change to its note of other levels in
  some areas, in the last 30 days is an anomaly. MFAT dates updates by day, with no note of what changed. A country
  page is read only when MFAT updates the destination.
- Japan's levels and notices are reported as the ministry publishes them, in Japanese; the English title comes from a
  fixed glossary of the ministry's info types and four levels, never a machine translation. A change of a country's
  highest level, or of the levels in force in some areas, in the last 30 days, or a danger notice the ministry tags
  as raising or lowering levels, is an anomaly; embassy and consulate notices are listed for 72 hours. A country's
  file is read when the ministry posts a new danger notice for it and otherwise about once a day.
- The Netherlands' colours are read from the sentences of each page's introduction that say "kleurcode"; the highest
  is shown, and a destination with more than one is marked as differing by area. A colour change in the last 30 days
  is an anomaly.
- CDC's health notices are listed in CDC's words and levels; a notice that appears or changes level in the last 30
  days is an anomaly. Cordon does not compare CDC's health levels with any travel advisory level.
- A source that stops answering, or whose list has stopped moving, is marked stale in the feed's `health` block and
  on the page. A stale list of NGA warnings is withheld: it reads as no data, never as a quiet sea.

Everything Cordon publishes is a measurement of what an authority said, in The Intelligence Company's feed contract
v2 (`tic-feed/2`). Each item carries its authority's own ladder value (for example `state_travel_advisory:level_4`,
`state_post_posture:ordered_departure`, `easa_czib:active`) and passes the doctrine kit's tradecraft linter before it
is published. Method: `doctrine/method.md`.

## Running it

```
python tools/cordon.py collect   # fetch every source into data/ (a failing source keeps its last good data)
python tools/cordon.py build     # write site/ (map page, feed.geojson, map.json)
python tools/cordon.py check     # the feed passes the doctrine kit's linter; registers are valid
python tests/test_cordon.py
```

Standard-library Python only. `update.yml` runs hourly: collect, commit `data/` when its content changed, build and
publish to GitHub Pages. `data/changes.jsonl` keeps every level, posture and bulletin change, append-only.

Code under the GNU AGPL-3.0 (`LICENSE`); shared and third-party files keep their own licences, listed in `NOTICE`. A project of The Intelligence Company.

## AI assistance

This repository is built with AI coding assistance (Anthropic's Claude Code). The Intelligence Company is responsible for everything published here.
