# Delaware: how its local law is layered

Step 1.1 of the `state-offices` skill for Delaware. Plan:
`~/plans/civicpatch/civicpatch-tools/2026-12-04-every-state-online.md`, steps 3 and 3a. Statute pages are the
Delaware Code Online (delcode.delaware.gov), read 2026-12-06 by plain fetch.

## Ranking: constitution, special act charter, general statute, ordinance

The constitution lets the General Assembly create and amend a municipal corporation by special act, which it bars
for every other corporation.
[Del. Const. Art. IX § 1](https://delcode.delaware.gov/constitution/constitution-10.html):

> No corporation shall hereafter be created, amended, renewed, or revived by special act, but only by or under
> general law, nor shall any existing corporate charter be amended, renewed, or revived by special act, but only by
> or under general law; but the foregoing provisions shall not apply to municipal corporations, ...

The constitution has no municipal home rule clause. Home rule is statutory, Title 22, chapter 8, and open only to a
place of 1,000 or more.
[22 Del. C. § 802](https://delcode.delaware.gov/title22/c008/sc01/index.html):

> Every municipal corporation in this State containing a population of at least 1,000 persons as shown by the last
> official federal decennial census may proceed as set forth in this chapter to amend its municipal charter and may
> ... amend its charter so as to have and assume all powers which, under the Constitution of this State, it would be
> competent for the General Assembly to grant by specific enumeration and which are not denied by statute.

A charter amended under home rule may not contradict a general statute.
[§ 835(a)(2)](https://delcode.delaware.gov/title22/c008/sc06/index.html): the chapter does not permit amending a
charter so as to "Permit any charter amendment in contravention of any general statute of this State". The General
Assembly keeps its own power to amend any charter
([§ 811](https://delcode.delaware.gov/title22/c008/sc02/index.html)): "a charter may be amended by act of the
General Assembly, passed with the concurrence of two thirds of all the members elected to each House thereof", and a
home rule amendment takes effect only if the General Assembly does not negate it within 30 session days
([§ 813(c)](https://delcode.delaware.gov/title22/c008/sc02/index.html)).

Ordinances sit under the charter: each charter grants its council the power to enact them (see the municipalities
doc).

## What a charter's silence means: the office is not established

No Delaware statute establishes a municipal council, mayor or manager. Title 22 refers only to whatever the charter
set up: "chief executive officer" means "the mayor if such there be or, if there be none, then ... the president
of the legislative body"
([§ 801(2)](https://delcode.delaware.gov/title22/c008/sc01/index.html)), and a "Municipal corporation" is one that
carries on its functions "through a set of elected and other officials" (§ 801(3)). Chapter 1 has no officer
provisions for an incorporated place; its only elected local office,
[§ 102](https://delcode.delaware.gov/title22/c001/index.html), is "Commissioners for unincorporated towns", which no
place in open-data is (all 57 are incorporated).

So a Delaware place's offices are its charter's alone, as in Oregon: where the charter is silent, no general law
fills it.

## Which places run under general law

- **Municipalities (cities, towns, villages): none.** Every one is a municipal corporation created by special act
  with a charter. § 801(3): "'Municipal corporation' includes all cities, towns and villages created before or after
  December 28, 1961, under any general or special law of this State". The State's charter site,
  [charters.delaware.gov](https://charters.delaware.gov/index.shtml), lists 57, which is every place in
  `data_source/de/local/jurisdictions.yml` (57: 10 cities, 44 towns, 3 villages); see
  `plans/research/charter-lists/notes/de.md`. The Census suffix does not mark a statutory class: "city", "town" and
  "village" are each place's own name, all under the same law.
- **Counties: all three.** No county has a charter, and no statute lets one adopt a charter. Each county's
  government is set by its own chapter of Title 9: New Castle (chapter 11), Kent (chapter 41), Sussex (chapter 70).
  [9 Del. C. § 301](https://delcode.delaware.gov/title9/c003/sc01/index.html): "(b) The government of New Castle
  County shall be as provided in Chapter 11 of this title." See the counties doc.

## `governed_by` per classification

| Class | lsad | `governed_by` | Why |
|---|---|---|---|
| municipality | city, town, village | `charter` | every place has a special act charter (Art. IX § 1; § 801(3)); no statute names municipal officers, so a charter not found is a miss, not a fall back |
| county | county | `general_law` | no county charter; each county's chapter of Title 9 sets its government |

Charter places (plan step 3a): every Delaware municipality has a charter, so `governed_by: charter` already raises a
miss. No `charters_local.txt` list is needed; none for counties, since none can have a charter.

### Law that binds a chartered place regardless

The config cannot carry these yet; recorded for a later field.

- 22 Del. C. § 835: what a home rule charter amendment may not change (terms of elected officials, voter
  qualifications, election dates, nothing "in contravention of any general statute").
- 22 Del. C. § 811 and § 813(c): the General Assembly may amend any charter by a two-thirds vote, and may negate a
  home rule amendment within 30 session days.
- 22 Del. C. § 801(2): the "chief executive officer" for state law purposes is the mayor, or failing one, the
  president or presiding officer of the legislative body.

## Places in open-data

`data_source/de/local/jurisdictions.yml`, 2026-12-06: 10 cities, 44 towns, 3 villages (57).
`data_source/de/counties/jurisdictions.yml`: New Castle, Kent, Sussex.
