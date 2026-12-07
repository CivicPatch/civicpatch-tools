# Delaware: municipalities (cities, towns, villages)

Step 1.2 of the `state-offices` skill for Delaware. Layers: `2026-12-06-research-de-layers.md`. Every municipality
is governed by its own special act charter, and no statute names its officers, so its forms come from the charters
themselves.

## Sources and how they were read

The State's charter site, [charters.delaware.gov](https://charters.delaware.gov/index.shtml), carries each charter's
current text, one page per place (`<place>.html`). A plain `curl` was refused on 2026-12-06 ("Request Rejected", an
F5 block page, HTTP 200 with no content); the fetch tool read every page. Pipeline 1's fetcher may meet the same
block: see the code hosts doc.

55 charters were read on 2026-12-06. Newark and Wilmington link out to Municode, which refuses agents, so they were
not read. Long pages were read in parts; where a provision came only from the fetch tool's summary, not from the
charter text quoted, the table marks it "(summary)". Each row's section numbers are the charter's own.

## Forms found

Every charter vests the town's powers in an elected council (named "Town Council", "City Council", "Council",
"Commissioners of <place>", "Board of Commissioners" or "Town Commission"), except the three Ardens, which govern by
a meeting of all residents. They differ in one way that decides the organizations: whether the mayor is elected by
the voters apart from the council, or sits on it.

| Form | Places | Config form |
|---|---|---|
| Mayor elected apart from the council, presiding or voting only on a tie | 11 | `mayor_council` |
| Council (or commissioners) with the mayor or president as one of its members, elected to that office by voters (16) or chosen by the council from its members (25) | 41 | `council_manager` |
| Meeting of all residents, with a chair it elects | 3 | `open_town_meeting` |
| Not read (Municode) | 2 | asked by pipeline 2 |

A place's form cannot be told by its suffix: towns and cities appear in both of the first two forms. Pipeline 2 asks
each place's form from its charter and saves it. `council_manager` is used for a council the mayor sits on whether
or not it appoints a manager, as Maine's config does: in Delaware the manager is required by some charters,
optional ("may appoint") in most, and absent in a few.

"Commissioners" in Delaware name a town's council, not the commission form (where each commissioner heads a
department): Rehoboth Beach "The Commissioners of Rehoboth Beach shall consist of seven (7) members", one of whom
"shall have the title of Mayor" (§ 3(a)); Bridgeville's "five Commissioners ... (One of whom shall be by them chosen
President.)" (§ 4). So they are filed with the councils.

### Mayor elected apart from the council (11)

| Place | Mayor | Council | Presiding or member-chosen | Manager | Source |
|---|---|---|---|---|---|
| Delaware City | "The Mayor shall continue to be elected by the people." (§ 3-01); casts "the deciding vote" (§ 3-14) | "five (5) Councilpersons at large" (§ 3-02) | Vice-Mayor elected "among its members" (§ 3-04) | required: "The Mayor shall appoint, subject to confirmation by a majority of the members of Council, a City Manager." (§ 3-03) | [delawarecity.html](https://charters.delaware.gov/delawarecity.html) |
| Elsmere | "elected at large by the qualified voters of the Town" (§ 301); presides (§ 305) | one member per district (§ 301) | President Pro Tempore "elected by the Council from among the members" (§ 304) | optional: "The Council may by ordinance provide for the creation of the office of the Town Manager." (§ 701) | [elsmere.html](https://charters.delaware.gov/elsmere.html) |
| Middletown | "the Mayor shall be elected to serve for two years" (§ 2); votes "only in the event of a tie vote" (§ 7) | "six members of Council" (§ 4) | Vice-Mayor appointed by the Mayor, "subject to confirmation by Council" (§ 8) | "The Mayor shall recommend, subject to confirmation ..., a Town Manager." (§ 7) | [middletown.html](https://charters.delaware.gov/middletown.html) |
| New Castle | elected at biannual elections (§ 5); "the executive officer" (§ 12) | "four Members, and a President of Council who shall be ex-officio a member and presiding officer" (§ 4), President elected by voters (§ 5) | | none stated | [newcastle.html](https://charters.delaware.gov/newcastle.html) |
| Dover | "a mayor shall be elected by at-large voting" (§ 6); "no vote on council matters" (§ 14) | "nine (9) members" (§ 5) | council president, also vice-mayor, elected by council from its members (§ 9) | required: "The council shall appoint a city manager who shall be the chief administrative officer of the city." (§ 33) | [dover.html](https://charters.delaware.gov/dover.html) |
| Harrington | "elected by the qualified voters of the City" (§ 5.6.1); "no vote on any matter except in case of a tie" (§ 7.2.1) | "six (6) members" (§ 5.3) | Vice Mayor "from among its members" (§ 7.2) | required: "The Council shall appoint a City Manager" (§ 11.1.1) | [harrington.html](https://charters.delaware.gov/harrington.html) |
| Milford | elected citywide (§ 2.01(j)); "no vote except in case of a tie" (§ 3.07) | "a Mayor and 8 Councilmembers"; "City Council" means the 8 (§ 4.01) | Vice-Mayor elected by Council (§ 3.08) | required: "The City Council shall appoint a City Manager for an indefinite term." (§ 5.02) | [milford.html](https://charters.delaware.gov/milford.html) |
| Seaford | two-year term (§ 3); elected (§ 6(a)); votes on a tie (§ 16(A), summary) | "five (5) members" (§ 3) | Vice-Mayor elected by Council (§ 8(B)) | Mayor appoints with Council consent (§ 15(D), summary) | [seaford.html](https://charters.delaware.gov/seaford.html) |
| Selbyville | "elected by the registered voters of the Town at large" (§ 3.2) | "1 member from each of the 4 districts" (§ 3.1.4) | Vice-Mayor (§ 7.1.1, summary) | optional Town Administrator (§ 11.1, summary) | [selbyville.html](https://charters.delaware.gov/selbyville.html) |
| Blades | "a Mayor and two (2) Councilmen shall be elected" (§ 7(c)); "President of the Town Council" (§ 15(a)) | "five (5) members" (§ 4) | Vice-President elected by Council (§ 8(b)) | required: "shall appoint a Town Administrator who shall be the Chief Administrative Officer" (§ 16(a)) | [blades.html](https://charters.delaware.gov/blades.html) |
| Milton | "The Mayor and all Town Council members will be elected at large." (§ 7(d)); "Chair of the Town Council" (§ 8(b)) | "six (6) members" (§ 4) | Vice-Mayor appointed by the Mayor "from among the members of Council", confirmed by Council (§ 8(b)) | Council hires (§ 18, summary) | [milton.html](https://charters.delaware.gov/milton.html) |

Seaford's, Selbyville's, Blades' and Milton's mayor may or may not count as a council member; their charters list
the mayor apart from the council, so they are here. Pipeline 2 settles each from the charter.

### Council with the mayor or president on it (41)

Mayor elected to that office by the voters (16):

| Place | Mayor | Member-chosen | Manager | Source |
|---|---|---|---|---|
| Odessa | "a Mayor and four (4) other members and a Treasurer, each of whom shall be elected by popular vote" (§ 5.1) | Secretary (§ 7.3) | optional (§ 8.1.1) | [odessa.html](https://charters.delaware.gov/odessa.html) |
| Bowers | "The Mayor shall be elected for a two-year term" (§ 4(a)); votes as a councilman (§ 11(b)) | Vice-Mayor, Secretary, Treasurer "from their own number" (§ 7(a)) | none stated | [bowers.html](https://charters.delaware.gov/bowers.html) |
| Camden | "a Town Council composed of a Mayor" (§ 4), elected (§ 6) | Vice Mayor elected "by ballot" (§ 8(b)) | required: "There shall be a Town Manager appointed by the Mayor and Council." (§ 16(a)) | [camden.html](https://charters.delaware.gov/camden.html) |
| Frederica | "composed of a Mayor ... and four (4) Council members" (§ 4); "President of the Town Council" (§ 10(a)) | Secretary (§ 13) | named (§ 17(o)), how chosen not stated | [frederica.html](https://charters.delaware.gov/frederica.html) |
| Houston | "consisting of a Mayor and 4 Town Councilmembers" (§ 4), elected (§ 7(2)) | Vice-Mayor "from among the Towns Council's members" (§ 8(b)) | none stated | [houston.html](https://charters.delaware.gov/houston.html) |
| Smyrna | "The offices of Mayor and council member shall be elective." (§ 6.2) | Vice-Mayor appointed by the Mayor "from among the other members" (§ 6.1) | required: "The Town Council shall appoint a Town Manager" (§ 7.1.1) | [smyrna.html](https://charters.delaware.gov/smyrna.html) |
| Woodside | "a Mayor and four (4) Council members, all of whom shall be elected at-large" (§ 3.1) | Secretary, Treasurer from Council (§ 3.71) | none | [woodside.html](https://charters.delaware.gov/woodside.html) |
| Wyoming | "a Mayor and four Council members, all of whom shall be elected at large" (§ 3.1) | Vice Mayor (§ 14.1.2) | optional (§ 14.12.1) | [wyoming.html](https://charters.delaware.gov/wyoming.html) |
| Delmar | "consisting of a Mayor and four Council Members" (§ 5(a)), elected (§ 7(d)) | Deputy Mayor "from among their own number" (§ 8(b)) | optional: "may appoint a Town Manager" (§ 15(a)) | [delmar.html](https://charters.delaware.gov/delmar.html) |
| Georgetown | "four (4) Ward members and a Mayor" (§ 4.1), elected (§ 3.4.4) | Vice-Mayor (§ 2.5(b)) | optional (§ 4.2(a)) | [georgetown.html](https://charters.delaware.gov/georgetown.html) |
| Laurel | "the Mayor as a voting member" (§ 4(a)), elected (§ 7(a)) | President of the Council (§ 9, summary) | optional (§ 20, summary) | [laurel.html](https://charters.delaware.gov/laurel.html) |
| Lewes | Mayor one of five (§ 4, summary), elected (§ 7, summary) | Deputy Mayor (§ 8, summary) | appointed by Mayor with consent (§ 19, summary) | [lewes.html](https://charters.delaware.gov/lewes.html) |
| Ocean View | "a Council consisting of a Mayor and four (4) Council Members" (§ 2.301); "The Mayor shall be elected" (§ 2.201) | Mayor Pro Tem (§ 2.306) | required: "There shall be a Town Manager appointed by a majority vote of all members of Council." (§ 2.101) | [oceanview.html](https://charters.delaware.gov/oceanview.html) |
| Rehoboth Beach | "One of said Commissioners shall have the title of Mayor" (§ 3(a)), an elective office (§ 5(a)) | Secretary (§ 8-a) | City Manager (§ 17(a), summary) | [rehobothbeach.html](https://charters.delaware.gov/rehobothbeach.html) |
| South Bethany | Mayor and six (§ 5, summary) | Mayor Pro-tempore (§ 7.1, summary) | optional (§ 8.1.1, summary) | [southbethany.html](https://charters.delaware.gov/southbethany.html) |
| Henlopen Acres | "One of said Commissioners shall have the title of Mayor" (§ 3); elective (§ 7(a)), yet § 8(a) has the Commissioners elect the presiding officer "called the 'Mayor'" | Secretary, Treasurer (§§ 8(b), 16) | required: "The Commissioners of Henlopen Acres shall appoint a Town Manager." (§ 15(a)) | [henlopenacres.html](https://charters.delaware.gov/henlopenacres.html) |

Mayor or president chosen by the council from its members (25):

| Place | Presiding office | Manager | Source |
|---|---|---|---|
| Bellefonte | President: members "decide among themselves who will serve as President and Secretary" (§ 4.1) | none stated | [bellefonte.html](https://charters.delaware.gov/bellefonte.html) |
| Newport | Mayor: the Commissioners "shall select from amongst themselves one Commissioner, who shall be the presiding officer ... called 'Mayor'" (§ 3-15); Vice-Mayor (§ 3-04) | optional (§ 3-03) | [newport.html](https://charters.delaware.gov/newport.html) |
| Townsend | "The Mayor shall be elected from within the Council by a majority of the members" (§ 5.2.1) | required (§ 7.3.1.1) | [townsend.html](https://charters.delaware.gov/townsend.html) |
| Cheswold | Mayor, Vice Mayor: "the Town Council members shall elect from among their own members" (§ 6.2) | optional (§ 7.1.1) | [cheswold.html](https://charters.delaware.gov/cheswold.html) |
| Clayton | President, "also be known as the Mayor" (§ 3.10.1); Vice-President (§ 3.8(a)) | Town Council shall appoint (§ 8.3(a), summary) | [clayton.html](https://charters.delaware.gov/clayton.html) |
| Farmington | Mayor, Vice Mayor (§ 6.2) | optional (§ 7.1.1) | [farmington.html](https://charters.delaware.gov/farmington.html) |
| Felton | "shall elect a Mayor and Vice-Mayor from among themselves" (§ 7.1); § 7.2 also calls the office elective | required (§ 8.1.1) | [felton.html](https://charters.delaware.gov/felton.html) |
| Hartly | President, Vice President "appointed from among the Commissioners" (§ 9.1) | none (a Land Use Administrator) | [hartly.html](https://charters.delaware.gov/hartly.html) |
| Kenton | "Council shall meet and organize by election of a Mayor, Vice-Mayor and Secretary who shall be members of Council." (§ 4(a)) | optional (§ 6(a)(1)) | [kenton.html](https://charters.delaware.gov/kenton.html) |
| Leipsic | President/Mayor, Deputy Mayor (§ 3.8(a), § 3.9) | none stated | [leipsic.html](https://charters.delaware.gov/leipsic.html) |
| Little Creek | "one of the said Commissioners shall be chosen President of the Board of Commissioners" (§ 5) | none | [littlecreek.html](https://charters.delaware.gov/littlecreek.html) |
| Magnolia | Mayor, Vice-Mayor "elected by the members of the Council" (§ 5.1) | optional (§ 6.2.1) | [magnolia.html](https://charters.delaware.gov/magnolia.html) |
| Viola | "They shall elect a President from their own number." (§ 3) | none | [viola.html](https://charters.delaware.gov/viola.html) |
| Bethany Beach | Mayor, Vice-Mayor (§ 6.2, § 6.2.1) | required (§ 7.1.1) | [bethanybeach.html](https://charters.delaware.gov/bethanybeach.html) |
| Bethel | President, President Pro Tempore (§ 8.2.b.i) | optional (§ 45) | [bethel.html](https://charters.delaware.gov/bethel.html) |
| Bridgeville | President, President pro tempore (§§ 4, 9) | optional (§ 46, summary) | [bridgeville.html](https://charters.delaware.gov/bridgeville.html) |
| Dagsboro | "the Town Council shall organize and elect a Mayor" (§ 8(B)); Vice-Mayor | optional Town Administrator (§ 18) | [dagsboro.html](https://charters.delaware.gov/dagsboro.html) |
| Dewey Beach | presiding Commissioner "holds the Office of Mayor" (§ 8(b)(1)) | required (§ 3(a)) | [deweybeach.html](https://charters.delaware.gov/deweybeach.html) |
| Ellendale | President, Vice-President "shall be members of the Council" (§ 14(A)) | none stated | [ellendale.html](https://charters.delaware.gov/ellendale.html) |
| Fenwick Island | "The President of the Town Council shall also be known as the 'Mayor'" (§ 4) | none stated | [fenwickisland.html](https://charters.delaware.gov/fenwickisland.html) |
| Frankford | President, Vice-President (§ 14(A)) | named (§ 26(a), summary) | [frankford.html](https://charters.delaware.gov/frankford.html) |
| Greenwood | "The members of the Town Council shall elect a member of the Town Council to be the Mayor" (§ 15(a)(1)) | optional (§ 19(a)) | [greenwood.html](https://charters.delaware.gov/greenwood.html) |
| Millsboro | "The person elected as President of the Town Council shall have the title of Mayor" (§ 9(b)) | optional (§ 20(a), summary) | [millsboro.html](https://charters.delaware.gov/millsboro.html) |
| Millville | "the Town Council shall organize and elect a Mayor and a Deputy Mayor" (§ 8(b)) | optional (§ 19(a)) | [millville.html](https://charters.delaware.gov/millville.html) |
| Slaughter Beach | "They shall elect a Mayor, a Vice-Mayor, a Secretary, and a Treasurer from among their own number." (§ 3) | none stated | [slaughterbeach.html](https://charters.delaware.gov/slaughterbeach.html) |

### Meeting of all residents (3)

| Place | Body | Presiding | Source |
|---|---|---|---|
| Arden | "The Town Assembly shall consist of all residents of the Village." (§ 4) | "The Town Assembly shall elect a resident to serve as Chair of the Town Assembly." (§ 5(h)) | [arden.html](https://charters.delaware.gov/arden.html) |
| Ardencroft | "The Village's form of government is an open town meeting." (§ 4) | Chair of the Village Assembly (§ 7(a)) | [ardencroft.html](https://charters.delaware.gov/ardencroft.html) |
| Ardentown | "The Town Meeting shall consist of all residents and leaseholders of the Village." (§ 4) | Chairperson of the Town Meeting (§ 5(g)) | [ardentown.html](https://charters.delaware.gov/ardentown.html) |

Open for a person: Arden's Board of Assessors, "7 residents and 1 non-voting alternate" the Town Assembly elects
(§ 7(a)). Its duties were not read; if it sets the village's land rent, it decides a tax and belongs in the config
(rule 5). Not listed until then.

### Not read (2)

Newark and Wilmington: charters.delaware.gov links to Municode for both, which refuses agents. Their forms are left
to pipeline 2's form question.

## Left out, and why

- **Clerk, secretary, treasurer, tax collector, assessor, solicitor, alderman, police chief**: most are appointed
  (e.g. Delaware City §§ 7-01 to 7-04; Milford §§ 5.06 to 5.08); a few are elected by voters (Odessa's Treasurer,
  § 5.1; Kenton's Treasurer and Assessor, § 5; Bellefonte's Treasurer and Tax Collector, § 4.6). They keep
  records, money or assessments, which do not decide policy or run the government (rule 5).
- **Secretary and treasurer chosen from the council's members** (Bowers § 7(a), Millville § 8(b)): a member's
  duty, not a presiding office.

## Net result

- `municipality` classification, lsad `city`, `town`, `village`, `governed_by: charter`, no `general_law`
  (layers doc).
- `mayor_council`, suffixes `city`, `town`: `{lsad} Council` (Council Member, President, Vice President, President
  Pro Tempore, Vice Mayor), Office of the Mayor (Mayor), `{lsad} Officers` (City Manager, appointed). Cited: Dover
  §§ 5, 6, 9, 33; New Castle §§ 4, 5; Blades § 8(b); Elsmere § 304; Harrington § 7.2.
- `council_manager`, suffixes `city`, `town`: `{lsad} Council` (Council Member, Mayor, President, Vice Mayor, Vice
  President, Deputy Mayor, Mayor Pro Tempore, President Pro Tempore), `{lsad} Officers` (City Manager). Cited:
  Camden §§ 4, 8(b), 16(a); Millsboro § 9(b); Clayton § 3.8(a); Ocean View § 2.306; Bethel § 8.2.b.i.
- `open_town_meeting`, suffix `village`: `{lsad} Assembly` (Chair). Cited: Arden § 5(h), Ardencroft § 7(a),
  Ardentown § 5(g).
- Role aliases: `Town Administrator` for the City Manager role (Blades § 16(a), Dagsboro § 18, Selbyville § 11.1);
  `President of the Town Council` for the President role (Millsboro § 9(b), Fenwick Island § 4), which otherwise
  parses to Member.
