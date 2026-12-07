# Delaware: counties

Step 1.2 of the `state-offices` skill for Delaware. Layers: `2026-12-06-research-de-layers.md`. No county has a
charter; each one's government is its own chapter of Title 9, so each county is its own form. Statute pages read
2026-12-06 by plain fetch.

## The governing body of each county

[9 Del. C. § 301](https://delcode.delaware.gov/title9/c003/sc01/index.html):

> (b) The government of New Castle County shall be as provided in Chapter 11 of this title. ...
> (c) The governing body of Kent and Sussex Counties, whether Levy Court, or County Council, unless otherwise
> indicated, shall be referred to in Part I of this title as "the county government."

Each governing body elects its president, except New Castle's, whose voters do.
[§ 334(b)](https://delcode.delaware.gov/title9/c003/sc02/index.html): "each governing body shall elect 1 of its
members to be president. In New Castle County the President of County Council shall be elected by a county wide
ballot."

### New Castle County: county executive and county council

- **County Executive**, elected.
  [§ 1111](https://delcode.delaware.gov/title9/c011/sc02/index.html): "a County Executive shall be elected at large
  from New Castle County"; "(b) The County Executive shall be the chief executive officer of the County. The County
  Executive shall be responsible to the people of the County for the executive and administrative work of the
  County." Duties, § 1116: "Prepare and submit to the County Council, and execute after adoption, the annual budget".
- **County Council**, 13 members.
  [§ 1141(c)](https://delcode.delaware.gov/title9/c011/sc04/index.html): "the County Council shall consist of 13
  members. Twelve of these members shall be elected from council districts. The thirteenth member shall be elected at
  large from New Castle County and shall serve as the President of the County Council." § 1146: "All legislative
  powers of the County shall be vested in the County Council".
- **President of the County Council**, elected by voters, and **President pro tempore**, chosen by the council.
  § 1145: "(a) ... a President of the County Council shall be elected at large ... (b) The County Council shall elect
  by majority vote from among its members a President pro tempore".
- **Chief Administrative Officer**, appointed.
  [§ 1120(a)](https://delcode.delaware.gov/title9/c011/sc02/index.html): "The County Executive shall appoint a Chief
  Administrative Officer who shall serve at the pleasure of the County Executive." § 1121(a): it "shall have general
  supervision over the executive, administrative and operational departments of the County."

Form: `county_executive`.

### Kent County: Levy Court

- **Levy Court**, 7 commissioners.
  [§ 4103(a)](https://delcode.delaware.gov/title9/c041/sc01/index.html): "In Kent County, the governing body shall
  consist of 7 elected officials, 1 from each of the Representative Districts ..., together with 1 elected official
  from the County as a whole." The statute calls them "Levy Court commissioners" (§ 4103(a)) and the body "the Levy
  Court" (§ 4106).
- **President**: chosen by the commissioners (§ 334(b)); named in § 4103(d), "The President of the county government
  shall issue a Writ of Election".
- **County Administrator**, appointed.
  [§ 4108](https://delcode.delaware.gov/title9/c041/sc01/index.html): "The county government shall appoint a County
  Administrator by the affirmative vote of a majority of the members"; "(d) ... The County Administrator is the chief
  administrative officer of the County"; "(2) The County Administrator shall direct and supervise the administration
  of all departments, offices and agencies of the County."

Form: `commission` (an elected board of commissioners that legislates and governs, with an appointed administrator).

### Sussex County: County Council

- **County Council**, 5 members.
  [§ 7002(a)](https://delcode.delaware.gov/title9/c070/index.html): "The county government shall consist of 5
  members." § 7002(f): "All powers of the County shall be vested in the county government". The statute names it
  "Sussex County Council" (§ 7004).
- **President and Vice-President**, chosen by the council. § 7002(e): "The county government shall elect annually at
  its first regular meeting in January, among its members, officers of the county government who shall have the
  titles of President of the county government and Vice-President of the county government."
- **County Administrator**, appointed. [§ 7003](https://delcode.delaware.gov/title9/c070/index.html): "The county
  government shall appoint a County Administrator"; "(d) ... The County Administrator shall be the chief
  administrative officer of the County."

Form: `council_manager`.

## Left out, and why

- **Sheriff, Clerk of the Peace, Register of Wills, Recorder of Deeds**: elected per county
  ([Del. Const. Art. III § 22](https://delcode.delaware.gov/constitution/constitution-04.html): "These officers
  shall be chosen by the qualified electors of the respective counties"), but none decides policy or runs the
  county. The sheriff serves the courts and has no arrest power
  ([10 Del. C. § 2103](https://delcode.delaware.gov/title10/c021/index.html): "Sheriffs and deputy sheriffs shall
  not have any arrest authority"); the Register of Wills "shall act only as a Clerk of the Court of Chancery"
  ([12 Del. C. § 2501](https://delcode.delaware.gov/title12/c025/index.html)); the Recorder records instruments
  ([9 Del. C. § 9606](https://delcode.delaware.gov/title9/c096/index.html)); the Clerk of the Peace issues marriage
  licenses ([9 Del. C. § 9413](https://delcode.delaware.gov/title9/c094/index.html)).
- **Clerk of the county government**: appointed (Sussex § 7002(h); New Castle § 1148), records.
- **Department heads** (New Castle § 1120(b)): appointed, below the executive.

## `general_law` urls

Each url is one subchapter page; all together are under `WHOLE_TEXT_CHARS`, so each is read whole.

- [9 Del. C. ch. 3, subch. II](https://delcode.delaware.gov/title9/c003/sc02/index.html): § 334, the president.
- [ch. 11, subch. II](https://delcode.delaware.gov/title9/c011/sc02/index.html): New Castle's County Executive and
  Chief Administrative Officer.
- [ch. 11, subch. IV](https://delcode.delaware.gov/title9/c011/sc04/index.html): New Castle's County Council.
- [ch. 41, subch. I](https://delcode.delaware.gov/title9/c041/sc01/index.html): Kent's Levy Court and County
  Administrator.
- [ch. 70](https://delcode.delaware.gov/title9/c070/index.html): Sussex's County Council and County Administrator.

All three counties read all five, since a classification cannot tell one county from another. Each chapter names
its own county in its text ("In Kent County", "the government of Sussex County", "New Castle County").

## Net result

- `county` classification, lsad `county`, `governed_by: general_law`, the five urls above.
- `county_executive` (New Castle): County Council (Council Member, Council President, President Pro Tempore),
  County Executive (County Executive), County Officers (Chief Administrative Officer). §§ 1111, 1120, 1141, 1145.
- `commission` (Kent): Levy Court (Commissioner, Commission President), County Officers (County Administrator).
  §§ 334(b), 4103, 4108. Not listed: the Vice President the county's own page names, since no statute does (a
  title on it still parses to the level's Vice President role).
- `council_manager` (Sussex): County Council (Council Member, Council President, Vice President), County Officers
  (County Administrator). §§ 7002(e), 7003.
- All three forms carry suffix `county`, so no county's form resolves by name: each is saved on its jurisdiction by
  pipeline 2's form question, or a person (three counties).
- Role alias: `Chief Administrative Officer` for the County Manager role.
