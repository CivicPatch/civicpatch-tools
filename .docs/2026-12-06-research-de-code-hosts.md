# Delaware: where each place's law is published

Step 1.4 of the `state-offices` skill for Delaware. Fetches made 2026-12-06.

## The State's charter site: every municipality

[charters.delaware.gov](https://charters.delaware.gov/index.shtml) carries the current charter of all 57
municipalities, one page each (`https://charters.delaware.gov/<place>.html`); Newark and Wilmington link out to
Municode instead. It is the primary host for every Delaware charter, so no `charters_local.txt` is needed (every
place has a charter: `governed_by: charter`, layers doc).

What a fetch allowed on this run:

- Plain `curl` (index and robots.txt): refused. The response is an F5 block page, "The requested URL was rejected.
  Please consult with your administrator.", with HTTP 200.
- The agent fetch tool: read the index and 55 charter pages.

Not known: whether pipeline 1's fetcher gets through. If it meets the same block page, each place raises
`governing_law_not_found` or `source_blocked` though its charter is public. Check the first pipeline 1 run's issues
for charters.delaware.gov before reading any miss as a missing charter.

## ICC Code Solutions

[icccodesolutions.org/text-library](https://www.icccodesolutions.org/text-library/), `div.state DE`, plain fetch
allowed. 23 entries, all eCode360. Matched with `charter_directories.matched` (pipeline 1's
`charter_title_matches`, titles "{lsad} of {place}" and "{place} {lsad}"):

| Place | Code url | Charter in the code |
|---|---|---|
| Bethany Beach town | https://ecode360.com/BE1351 | not checked: eCode360 refused |
| Bridgeville town | https://ecode360.com/BR1551 | not checked |
| Dagsboro town | https://ecode360.com/DA2078 | not checked |
| Dewey Beach town | https://ecode360.com/DE2129 | not checked |
| Elsmere town | https://ecode360.com/EL1489 | not checked |
| Fenwick Island town | https://ecode360.com/FE1574 | not checked |
| Frankford town | https://ecode360.com/FR6649 | not checked |
| Georgetown town | https://ecode360.com/GE1544 | not checked |
| Harrington city | https://ecode360.com/HA2808 | not checked |
| Henlopen Acres town | https://ecode360.com/HE1749 | not checked |
| Lewes city | https://ecode360.com/LE0715 | not checked |
| Middletown town | https://ecode360.com/MI1569 | not checked |
| Millsboro town | https://ecode360.com/MI1671 | not checked |
| Millville town | https://ecode360.com/MI2862 | not checked |
| Milton town | https://ecode360.com/MI2821 | not checked |
| New Castle city | https://ecode360.com/NE1562 | not checked |
| Ocean View town | https://ecode360.com/OC1962 | not checked |
| Rehoboth Beach city | https://ecode360.com/RE0659 | not checked |
| Selbyville town | https://ecode360.com/SE1825 | not checked |
| South Bethany town | https://ecode360.com/SO1503 | not checked |
| Kent County | https://ecode360.com/KE1751 | no county charter (counties doc) |
| Sussex County | https://ecode360.com/SU1223 | no county charter |

Matched: 20 places, 2 counties. Ambiguous: none. Unmatched: "Kent County Policy Manual"
(https://ecode360.com/KE1751PM), a second Kent County entry that is not a code of law; correctly left out.

eCode360: a plain fetch of https://ecode360.com/BE1351 returned HTTP 403 with a Cloudflare "Just a moment..."
challenge; not retried, and no other eCode360 page was tried.

## Municode: pending, a person's

Municode refuses agents; not fetched. A person opens
https://api.municode.com/Clients/stateAbbr?stateAbbr=DE in a browser and saves the JSON where the build command
says, then runs:

```bash
cd ~/CivicPatch/civicpatch-tools && mise run build-law-sources -- de ~/CivicPatch/open-data/data_source
```

Run once without the file, it prints the url and the path to save to, then stops. With it, it writes
`pipelines/src/runners/pipeline01_governing_law_collector/law_sources/de/local.yml` and `counties.yml` from both
directories and prints each entry it left out. Known Municode places from the charter site's own links: Newark
(https://www.municode.com/resources/gateway.asp?pid=10128&sid=8) and Wilmington
(https://library.municode.com/index.aspx?clientId=11715). New Castle County is likely there too (its own site
refused, see the ground truth).

## Counts

| Host | Places | Fetch on this run |
|---|---|---|
| charters.delaware.gov | 55 (plus 2 links to Municode) | fetch tool yes, curl refused |
| eCode360 (via ICC) | 20 places, 2 counties | refused (403) |
| Municode | Newark, Wilmington, more pending the export | not tried (refuses agents) |

Every place in `data_source/de/local/jurisdictions.yml` has a website `url`, so each also gets pipeline 1's own-site
crawl.

## Where pipeline 1 may not read the charter

- Newark and Wilmington: Municode only, which refuses pipeline 1, so `source_blocked` with the Municode url unless
  a city's own site carries the charter.
- Any charters.delaware.gov page, if pipeline 1's fetcher meets the block page above.
- Lewes: the site notes "Due to technical errors, the amendments cannot be incorporated into the language of the
  Charter." (https://charters.delaware.gov/lewes.html); the text read may predate 84 Del. Laws, c. 116.
