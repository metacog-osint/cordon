// What each empty list on the page means: nothing found, or sources that were not read (tic-doctrine,
// docs/empty-results.md). Each list names the sources it depends on; `health` is map.json's health block.
// No DOM, so the tests run it in Node. tic-doctrine.js is copied in from the kit by `python tools/cordon.py build`.
import { emptyResult } from "./tic-doctrine.js";

const STATE = { "state-travel-advisories": "the State Department's travel advisories" };
const FCDO = { "uk-fcdo-travel-advice": "the UK FCDO's travel advice" };
const CANADA = { "gac-travel-advisories": "the Government of Canada's travel advisories" };
const NZ = { "nz-mfat-safetravel": "New Zealand's SafeTravel advice" };
const JAPAN = { "jp-mofa-overseas-safety": "Japan's overseas safety information" };
const NL = { "nl-minbuza-travel-advice": "the Netherlands' travel advice" };
const CDC = { "cdc-travel-notices": "CDC's travel health notices" };
const EASA = { "easa-czib": "EASA's conflict-zone bulletins" };
const PRN = { "faa-prohibitions-notices": "the FAA's list of prohibitions for foreign airspace" };

export const LISTS = {
  posture: [STATE, "posts on authorized or ordered departure or with suspended operations"],
  levels: [STATE, "places at US Level 3 or 4"],
  czibs: [EASA, "conflict-zone bulletins in force"],
  changes: [{ ...STATE, ...EASA, ...FCDO, ...CANADA, ...NZ, ...JAPAN, ...NL, ...CDC, ...PRN }, "changes in the last 30 days"],
  warnings: [{ "nga-navwarnings": "NGA's warnings to mariners" }, "warnings to mariners"],
  faa: [{ "faa-nas-status": "the FAA's airport status page" }, "ground stops, ground delay programs or closures of a whole airport"],
  fcdo: [FCDO, "places where the FCDO advises against travel"],
  cdc: [CDC, "travel health notices"],
  canada: [CANADA, "places where Canada advises avoiding travel, and no change"],
  safetravel: [NZ, "places where New Zealand advises against travel, and no change"],
  japan: [JAPAN, "places where Japan advises against travel, and no change"],
  japanNotices: [JAPAN, "notices from Japan's embassies and consulates in the last 72 hours"],
  netherlands: [NL, "places where the Netherlands advises against travel, and no change"],
  swx: [{ "icao-swx-advisories": "the ICAO space weather advisories", "noaa-swpc-alerts": "NOAA's space weather messages",
    "nrcan-swx-alerts": "Space Weather Canada's notices", "sidc-presto": "SIDC's fast warning messages" },
  "space weather notices in force or ended in the last 72 hours"],
  prn: [PRN, "FAA prohibitions or advisories for foreign airspace"],
  tfr: [{ "faa-tfr": "the FAA's temporary flight restrictions" }, "flight restrictions with an area"],
};

/** The kit's {state, label, sentence, html} for one of the lists above. */
export function check(health, list, now = Date.now()) {
  const [lanes, what] = LISTS[list];
  return emptyResult(health || {}, lanes, what, now);
}

/** Were all of the list's sources read? Only then is a count of zero a count. */
export const allRead = (health, list, now) => check(health, list, now).state === "nothing_found";
