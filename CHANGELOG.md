# Changelog

All notable changes to vault-agent. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions follow [Semantic Versioning](https://semver.org/) and stay below 1.0 until the five criteria in
[`docs/status.md`](docs/status.md) are met (set 2026-10-23; they replace „the first live Databricks
build“, met on 2026-10-16 and overtaken by what a hands-on build found a week later). An
output-changing correction is a minor release, never a patch.

**One version, three places that must agree:** `pyproject.toml` (the source, bumped with
`uv version X.Y.Z`), the git tag `X.Y.Z` (no `v` prefix), and the section heading here.
`tests/test_release.py` fails when they drift; the release workflow refuses a tag whose version
is not the project's.

Versions up to 0.12.2 were released before this repository's present history began and carry no tag
here; tags start with 0.13.0.

## [0.13.3] - 2026-12-14

A patch release that fixes how the package installs; the generated output does not change. The wheel carries
the workbench frontend, the CLI runs without the `catalogue` extra, and an editor's state folder is out of the
package. Nothing else changed since 0.13.2.

### Fixed

- A release's wheel now carries the workbench frontend. `uv build` builds the wheel from the sdist, and the
  gitignored bundle was named as an artifact for the wheel only, so no released wheel up to 0.13.2 held it:
  installed from a release, `vault-agent ui` served only the API. The sdist names it too, and the release
  workflow refuses a wheel without it.
- Installed without the `catalogue` extra, `vault-agent` started no command at all: the CLI read a constant from
  the source reader, which imports SQLAlchemy. Now only `source-schema`, `infer-keys` and `profile` need the
  extra; without it they name it and exit 1. A checkout installed with `uv sync` never showed it.

### Removed

- An editor's state folder (`src/vault_agent/.vs/`, Visual Studio) had been tracked since 2026-10-11 and so shipped
  inside the package of every release; one of its files held the absolute Windows path of a developer's checkout.
  It is removed and ignored. The wheels and sdists of 0.13.0, 0.13.1 and 0.13.2 attached to their releases were
  rebuilt from their tags without it (2026-12-13); nothing else in them changed.

## [0.13.2] - 2026-12-12

A patch release that closes six security advisories in dependencies; the generated output does not change.
The Databricks extra moves to dbt-databricks 1.13, built again on a Databricks SQL warehouse; the workbench's
frontend takes a fixed dompurify. Nothing else changed since 0.13.1.

### Security

- The `demo-databricks` extra installs dbt-databricks 1.13 (was 1.12) and with it a Databricks SQL connector
  that admits oauthlib 4: the lock moves oauthlib from 3.3.1 to 4.0.1, which closes four advisories (two high).
  Every 1.12 release capped the connector below the first version that allows oauthlib 4. dbt-core stays 1.11.
  Built on a Databricks SQL warehouse (2026-12-12): the bank demo with the new adapter, PASS=36 of 36, a second
  build inserting nothing, the effectivity satellite's end-dating and the decimal balances as on 1.12.
- The workbench's frontend lock moves dompurify, which mermaid pulls in, from 3.4.17 to 3.5.0 (two advisories,
  one high); mermaid is unchanged.

## [0.13.1] - 2026-11-30

A patch release with one correction of wrong data: a link participant of blanks dropped its link row, where a
NULL one is kept on the zero key (C94). Stages with a zero-keyed participant of a character type change; the
warehouse's rows change only where such a participant is blank — AdventureWorks has none. The generated README
and the manual now say what a blank key does.

**Verified:** keyless on PostgreSQL — the AdventureWorks demo's project replayed through this release's generator
builds whole with the same rows in every hub, link and satellite, and a copy of one table with a blank currency
code keeps every link row. **Not verified:** Snowflake, Databricks, Fabric. The shipped demo is the output of
0.13.0.

### Fixed
- **Output-changing: a blank link participant lands on the zero key, as a NULL one does** (C94). AutomateDV's
  `null_columns` replaces a NULL with the zero key, while its hashing trims every key and treats an empty result as
  no key: a participant of blanks had a NULL hash key, and the link dropped the whole row. The stage now derives
  each zero-keyed participant of a character type as `NULLIF(TRIM(CAST(<column> AS <text>)), '')` under its own
  name, before `null_columns` reads it; its `<COLUMN>_ORIGINAL` is then NULL as well. Integer participants and
  reserved column names are left as they were. On PostgreSQL a copy of `CurrencyRate` with one blank currency code
  gives 13 532 link rows for 13 532 (before: 13 531); the AdventureWorks demo's project, replayed, changes 42 stages
  and builds 689 of 689 with the same rows in every hub, link and satellite (AdventureWorks has no blank
  participant). Stages with such a participant differ from earlier output; the warehouse's rows differ only where
  a participant is blank.

### Added
- **The generated README says what a blank key does** (C94): a section "Blank keys" in every project with a hub —
  a hub's own blank key is a missing one, not loaded and not invented; a missing participant, NULL or blank, sits
  on the zero key. Manual 9.3 says the same with the AdventureWorks case (the invariant culture, `hub_culture` 7 of
  8).

## [0.13.0] - 2026-11-30

A minor release: the generated output changes. A hub's key is decided from evidence before the modeler runs
(ADR-0021), hashdiffs keep the letter case, and every link's hub keys are tested against their hubs. **Two
corrections change the rows of a generated vault for unchanged inputs:** a link between two hubs keyed on a
same-named column hashed both from one column (C93), and a bridge through a zero-keyed hub paired every missing
participant with every other (C92) — both had built green; rebuild what was generated before. New and opt-in:
delivery tracking (ADR-0022). The workbench infers keys, asks the contested hub keys, follows a run that is
answered in the terminal, and carries a long list of fixes.

**Verified live:** paid AdventureWorks chains from 2026-11-14 to 2026-11-30 through the CLI and the workbench; the
last one is the shipped demo, whose final project builds whole on PostgreSQL — 689 of 689, no warning, no
hand-written view, a second build inserting nothing; delivery tracking ran on the chain of 2026-11-29. **Built
on PostgreSQL from a stored run, without a paid run through the changed code:** the bridge correction. **Keyless
only, no live case yet:** a link renamed off a hub's stage (WP135), the re-bind under another naming profile
(C89), a translated stage accepted at sign-off. **Not built on Databricks:** anything new in this release.

### Added
- **Delivery tracking** (C59, ADR-0022): `run --track-deliveries` — in the workbench the project setting
  *track deliveries* — generates a tracking table per satellite on AutomateDV's `xts` macro, one row per key and
  load that delivered it (`models/raw_vault/xts_<satellite>.sql`), and a last-seen view per hub or link
  (`models/business_vault/last_seen_<hub or link>.sql`): first and last load that delivered a key, the number of
  loads, the satellite's latest load and the first load that came without the key. Before, a key its source no
  longer delivered read as current for ever and nothing said when it was last delivered. Off by default — every
  output is what it was; an extension keeps the choice of the vault it extends. A missing key is a deleted key
  only where the source delivers in full; the view says „not delivered since". One `deliveries_tracked`
  disclosure per run. Built on PostgreSQL (manual 9.8); not on Databricks.
- The workbench's diagrams print and save (WP143, C49): every diagram tile of the Model perspective has
  „print" — the picture drawn light on a sheet of its own, with its title and the run, through the browser's
  print dialog — and „svg", the same picture as a well-formed SVG file with text labels.
- Keys are inferred from the workbench (WP140, C74): *infer keys* in the Source section runs
  `vault-agent infer-keys` over a schema input of the project and stores the byte-identical file
  (`POST /api/projects/{id}/infer-keys`, refused without `reads_rows: true`). A source that lacks a foreign
  key its data holds — `WorkOrderRouting.ProductID` in AdventureWorks — gets the key onto the resolution
  checkpoint without leaving the workbench. Nothing runs by itself: the action is a human's (ADR-0008 #4).
- **Output-changing: a hub's key is decided before the modeler runs** (WP125, C63, ADR-0021). From the key
  agent's candidates and the source catalogue's declared unique keys: where the requirements' first choice is a
  declared unique key, that is the key; a primary key that is itself a code stays. The modeler is given the key,
  and a new gate, `E_HUB_KEY_NOT_AS_DECIDED`, refuses a hub keyed otherwise. Where a technical primary key stands
  against a declared natural key the requirements did not name first, the resolution checkpoint asks
  (`resume --key "Table=Column"`, with `--key-reason` for the technical key); unanswered, the hub takes the natural
  key. A hub on a technical key is disclosed (`W_HUB_ON_TECHNICAL_KEY`). Before, the 5.5 models keyed most hubs on
  the source's generated primary key — `hub_product` on `ProductID` against a requirement that names the product
  number. A model regenerated on a catalogue with declared keys gets other hub keys and more translated stages
  (manual 7.5, 8.2, 9); an existing vault's hubs are never re-keyed. Without declared keys nothing changes.
- `source-schema` records whether a column is generated by the database (`generated:` on a column; WP127) where
  the dialect's reflection says so; the key rule takes a generated column, and an exact numeric one, as technical.
- The workbench's Review page shows the contested hub keys at the resolution checkpoint: a selection per table
  whose default is the declared natural key; the technical primary key takes a reason before the run can go on
  (WP126).
- Effectivity satellites in a generated project come with two dbt tests each — at most one open relationship per
  driving key, no record ending before it starts — and a README note that batches must be loaded in load order
  (WP124, C62). AutomateDV's effectivity satellite assumes that order; loaded in reverse it left two owners open.
- **Output-changing: a test per link participation** (C91): a project with links gets
  `models/raw_vault/link_keys.yml` — one dbt `relationships` test per participation, the link's hub key against
  the hub — and a README section that says what its warning means. A link key that is no row of its hub joins
  nothing; two such defects had built green (a sign-off alias onto a column of another meaning, and C93 below).
  Severity `warn`: the build goes on and reports the rows. Every existing project's build gains these tests (118
  on the AdventureWorks chain's fifth project, 1.4 s on PostgreSQL); a project without links is unchanged.
- The sign-off says what an alias must mean (C91): beside the alias field of the workbench's *Stage bindings*
  section and before the terminal's binding prompt — an alias must name a column of the same meaning as the stage
  column; an id where the hub is keyed on a number is accepted, builds and joins no hub row, and only the build's
  link-key tests then warn. The check itself is unchanged.

### Changed
- The workbench's start asks once (C55). A run had been started with another requirements document than the
  one selected before; the cause was not found. "Run the generator" now lists what the run will read — the
  requirements document, the source schema or that there is none, the profiling evidence, the run it
  extends, the platform — and the models are called only by "Start the run". The list, the selects and the
  request are built from one value. A line is added where the names disagree and another file of the
  project shows it: a schema or profile named like another requirements document
  (`production_source_schema.yml` beside a selected `hr_requirements.md` while `production_requirements.md`
  exists), or a file of the same kind named like the selected one. A hint, never a refusal. A choice whose
  file is no longer listed is shown and sent as no choice.
- The start form's selects keep to their cells (C55): in three narrow columns they lay over one another and
  a long file name was cut off under its neighbour. The requirements document has a line of its own.
- **Output-changing for a run with the Business Vault on: a proposed bridge is one decision per link pair
  and shared hub** (WP144, C53 option (a)), not one per path. The paths of a pair differ only in their ends;
  the `bridge_proposed` item names them all, the answer stays by path (`--bridge "<path>"`), and a pair left
  alone is declined whole. The terminal prompt asks once per pair and then which path; the workbench shows
  one card per pair. Fewer review decisions (22 where there were 174 on a stored chain); a decision count
  taken before is not comparable. A run without the Business Vault is unchanged.
- The workbench's checkpoint decisions are named answers side by side (WP142, C52, C51): a link, a key
  licence, an inferred key and a bridge path each show both answers, the chosen one filled — no checkbox
  whose word is its state. An entity resolution is answered from a list in plain words, the proposal first
  and preselected, the vault's hubs by name; the checkpoint API carries `proposed`, `same_as` and `hubs`
  for it. What is sent to the run is unchanged.
- The workbench's buttons follow a written rule (WP141, C45; manual 14.4): `primary` once per perspective,
  `add` for what adds (the attach controls are buttons now, with a „+"), `danger` for everything that
  destroys — the small per-file and per-run deletes included —, `ghost` for navigation. The error colour
  moves to a red clearly apart from the accent.
- The shipped workbench demo (`demo/workbench-adventureworks/`) is regenerated: five runs of 2026-11-30, hubs on
  natural keys (ADR-0021: `hub_product` on `ProductNumber`; 14 of 39 hubs on a single `…ID` column). Its last project
  builds whole on PostgreSQL — PASS=689 of 689, no warning, a second build inserts nothing — and needs **no
  hand-written view**: the one key the source does not declare (`WorkOrderRouting.ProductID`) was inferred from the
  data and allowed at the resolution checkpoint. The demo of 2026-11-15 needed two hand views and carried the
  subcategory link of C93 (4 rows for 37); it, a first chain of that day and the demo of 2026-10-23 are in the git
  history.
- A translation over a declared foreign key is a disclosure in the review queue, no longer one decision per key
  (WP128, ADR-0013's note of 2026-11-14). The decision per key remains where the key was inferred from data or a
  homonym stands beside it. With hubs on natural keys (WP125) the translation is the ordinary case; confirming each
  declared join had cost about 55 decisions per AdventureWorks chain.
- **Output-changing: hashdiffs keep the letter case** (WP123, C61). AutomateDV upper-cases hash input by default for
  keys and hashdiffs alike, so a change of case only was never historised. Each hashdiff column is now hashed as the
  hex of its UTF-8 bytes; hash keys are unchanged. An existing vault's satellites gain one row per key on the first
  load after regenerating (manual 9.4), or rebuild with `--full-refresh`.
- The workbench API answers 404 by a typed exception, `ProjectNotFoundError`, raised at the nine lookup sites
  (project, run, input file, artefact, session state); before, `_guard` chose 404 when the message began with
  „no " (C44). Same answers for every existing route; a refusal whose wording starts with „no " is a 400 now.
- The README's gate count and the manual's gate catalogue are pinned to the codes the validator passes to
  `_issue` (`tests/test_c44_gate_count_pinned.py`): a drifted number or a missing catalogue row fails the suite.

### Fixed
- **Output-changing: a link between two hubs keyed on a same-named column hashes each from its own column**
  (C93). Where a link's stage carries one hub's key itself and reaches the other hub through a key translation,
  and both keys have one name — `ProductSubcategory.Name` beside `ProductCategory.Name` — the stage took both hash
  keys over the translated column. The link held one row per category instead of one per subcategory (4 for 37 on
  AdventureWorks), each with the category's key in both places, and every build was green. It showed in every
  AdventureWorks chain since hubs are keyed on natural keys (WP125). The translated key is now projected apart
  before anything is hashed over it, in the link's stage and in a link satellite's own stage. Built on PostgreSQL:
  37 rows, every pair the source's.
- **Output-changing for a bridge that walks through a zero-keyed hub: a missing participant ends the path**
  (C92). A link row whose participant is missing carries the hub's zero key, one key for every missing instance;
  a bridge's join from one link to the next through that hub paired every such row of the one link with every
  such row of the other. The first bridge built on AdventureWorks held 19 388 959 rows per as-of date — 701
  customers without a person times 27 659 orders without a sales person — and not one path. The join now leaves
  out the keys of the hub's zero-key stage; the model's header and the `bridge_generated` line name the hub, and
  `metadata/automatedv.yml` records the stage on the hub's step. A bridge over one link, the first hub's own
  rows, the last participation and a hub without zero keys are unchanged. A bridge named at start is re-rendered
  when the re-bind settles which hubs are zero-keyed. Built on PostgreSQL (manual 9.7).
- **A proposed bridge path that changes role inside a hub says so** (C92): where a path enters a hub by one
  participation's role and leaves it by another's, the `bridge_proposed` item, the prompt, the pause's list and
  the workbench's card (`role_change` in the checkpoint's `bridges`) carry the note beside the path.
- **Output-changing for a run under another naming profile than the house style: the source mapper's
  re-bind keeps the profile** (C89). The re-bind regenerates staging with the ratified and proposed bindings and
  called the staging pass without the run's profile: the stages came back as `stg_…` with the house style's
  columns while every raw-vault model still read `stage_…`, a project that does not parse. It showed in every
  such run whose re-bind did something — a mapped hub key, an offer, a stage bound at sign-off. The house style
  is unchanged.
- **The re-bind keeps the effectivity satellites' load-order tests** (C90): the two generated tests per
  effectivity satellite and the README section that explains them (WP124) were added by the code generator and
  dropped when the re-bind replaced the scaffolding. A project with an effectivity satellite whose run re-bound
  a stage carried neither. Keyless.
- The start form keeps its choices (C83). The Project perspective's form was built anew whenever it was
  shown — after a run was opened, after another perspective — with the first requirements document, the
  first schema and no profile, whatever had been chosen. The requirements document, the schema, the
  profile, the run to extend and the Business Vault fields are now kept per project for the browser tab's
  session; a remembered file or run that is no longer listed is no choice, and the target platform keeps
  following the project's settings.
- A workbench started again reads the run folder before it calls a run interrupted (C88). A record left at
  `running` by a server that went down was taken for a run nobody had touched since; where a terminal's
  `resume` had finalised the run meanwhile, the finished run was shown as `interrupted`, a pointer was
  written for a thread that no longer exists, and *Continue* failed. Such a run is `finished` now. The
  pointer written for an interrupted run keeps the models the run was started with (it dropped them, and
  the continue ran on the defaults).
- A link bound by its name and refused for a hub key's column is told which key is missing (C86). A link
  named like its table (`link_work_order_routing`) had its stage bound to that table by the name rule and
  the binding refused, because the table declares no foreign key into one of the link's hubs and so carries
  no column for that hub's key (`binding_rejected`); the review said what the stage lacks, not what would
  supply it. The `link_key_missing` disclosure — until now told only for a link no relation offers — is told
  beside such a refusal too: which hub the relation has no key into, which of its columns is named like that
  hub's primary key, and the two ways to supply the key (declare it, or `infer-keys` and accept it). Told
  only where every column the refusal names is such a hub's key. The staging result carries the refusal as
  fields (`refused`: stage, relation, columns).
- `resume` reads the mark too, and the workbench sets it for its own work (C87). While the workbench's own
  modeler worked, a `vault-agent resume` for the run in a terminal was taken, ran the modeler a second time
  in its own process, and its answer was lost; two terminals on one run did the same. The workbench now
  marks the pending pointer while its answer or continue works (`answering.by`: `workbench` or `terminal`),
  and `resume` — the discard and the prompt's confirmed answer included — exits 1 without changing anything
  while the mark's process lives, naming who is at work and since when. Where the process has ended,
  `resume` says so and continues the run to its next checkpoint; an answer given with the command is not
  applied (before, it was dropped without a word and filed in the record under a checkpoint nobody had
  seen), and the record lists a continue. In a terminal without decision flags the prompt then asks at the
  checkpoint reached, not at the thread's half-way state.
- A workbench answer cancelled from the page is an `interrupted` run, continuable and discardable; it was
  left at `running` for as long as the server lived.
- A run a terminal is answering is shown as that, and takes no second answer (C85). While `vault-agent
  resume` worked on a paused run — the modeler building, for minutes — the workbench read the thread's
  half-way state as a sign-off checkpoint and offered its buttons; an answer given there started a second
  pass of the modeler over the same thread and was itself lost. `resume` now marks the pending pointer
  while it works (`answering`: since when, which process, which machine) until the outputs of the next
  pause are written. The workbench shows the mark in place of the checkpoint, asks the run folder again
  every few seconds, and refuses a decision, a discard, a continue and a delete with a `409` that carries
  it. A `resume` stopped at work leaves a mark whose process has ended: the run is `interrupted` and can be
  continued or discarded, instead of showing a checkpoint that is none. `pending.json` is replaced in one
  step.
- A crashed run continued in a terminal keeps its pinned models at the checkpoint it reaches: the pointer
  written there dropped `llm`, and the answer that followed ran on the default models and endpoint.
- The workbench replaced an input a run had read (C50). An upload, a catalogue read, a profile or inferred
  keys under the name of an existing input wrote over it without a word; the run's record and its CLI
  equivalent then named a file holding another text. Such a name is now refused: `409`, with the message
  and — as fields, `in_use` — the name, the runs that read it and a name that is free (`schema_2.yml`,
  counting on). The three routes that read the source database refuse before they read it. The same text
  under the same name changes nothing and is no refusal; an input no run has read is replaced as before,
  and a name is free again once its runs are deleted. The Project page offers the free name for the file
  it holds ("attach as …"); the Source section puts it into the name field for the next press. A file
  written into `inputs/` by a command in the terminal is not seen by this rule.
- The workbench did not follow a run that was answered in the terminal (C82). A run paused in the workbench
  and answered with `vault-agent resume` stayed `paused`: the serving process kept showing the checkpoint it
  had read, and after a restart the run was paused with an empty checkpoint — on the path two texts of the
  Review page send the reader down. Every read of a paused run now asks the run folder: the pending pointer
  gone with the final state beside the trace is `finished`, gone without it `discarded`, a crashed pointer
  `crashed`; a run paused again shows its new checkpoint. `resume` keeps the final state
  (`.vault-agent/state.json`) in a folder that holds a workbench's `run.json` — a plain CLI run is
  unchanged. `run.json` records that the change was noticed (`terminal`), the Run perspective says so, and
  an open page asks again when its window gets the focus back. `run.json` is now replaced in one step —
  two requests at the same moment could meet a half-written file (a `500`).
- `vault-agent resume` records its own command in a workbench's run folder (C82, second part). The
  workbench followed such a run but could not know the command, so the run's list of CLI equivalents ended
  before it. Where the folder holds a `run.json`, `resume` adds the line it is about to run to
  `cli_equivalents`, to `terminal_commands` and, for a checkpoint's answer, to `checkpoints`: the flags as
  given, or — for answers typed at the prompt — the flags that say the same. The list replays the run
  again; a refused command and an unanswered prompt record nothing, a plain CLI folder gets nothing.
- A crashed or interrupted workbench run that was continued or discarded in the terminal stayed `crashed`
  or `interrupted` in the workbench (C82, second part): only paused runs were compared with their folder.
  Those are now compared too — finished, discarded, or paused at the checkpoint the terminal reached.
- The workbench's "Project" tab did nothing while a run was open (C83): the address was turned back into
  the run's. The tab now shows the project and the run stays open — its address, status line and tabs —
  and a run's address without a perspective still opens on the run. Deleting the open run from the
  project's history closes it.
- The controls of the Project page's Settings section lay over one another (C84): a select or input wider
  than its column covered its neighbour — six pairs at 1500 px with the naming profile open, the platform
  select over the base-URL field among them. Every control keeps to its cell now (none at 1500, 1100 and
  900 px).
- The workbench's sign-off page had a field that did nothing, and lacked one it was built to have (C78).
  The section titled "Unresolved concepts (entity resolution)" lists mapping concepts — business keys that
  are a column of two or more source tables — and its field sent an entity-resolution answer that nothing
  takes. The section now says what it lists and what such a key needs: a `sources:` list in the run's
  `mappings.review.yml`, ratified with the command shown (the checkpoint API's `mappings_command`). The
  `reads` field for one source (`--map`) never appeared on an unresolved mapping: the page asked the review
  queue for an item kind it does not give. It is shown now and its answer reaches the run.
- A business key found in several source tables was not recognised as such when its concept has an entity
  (C78): the concept's whole key (`entity::label`) was compared with the column names instead of its label.
  The terminal asked for one source where it should point to the mappings file, and the workbench did not
  list the key. Both do now.
- A refused schema upload in the workbench deleted the input it would have replaced (C77): the content was
  written to `inputs/<name>` and validated afterwards, and a file the loader refused was removed — with it the
  earlier, valid file of that name, which the project went on listing. The content is now judged before
  anything is written; a refusal leaves the folder as it was. The refusal names the file by its name, no
  longer by its path on the machine. `source_schema.parse_source_schemas` reads a schema from text;
  `load_source_schemas` and its messages are unchanged.
- The workbench's resolution checkpoint showed an inferred key as allowed and declined it (WP140): it stood
  among the declared keys with its box checked, and the page sent no answer for an untouched box — which the
  bulk answer declines for an inference. Inferred keys now have a section of their own, unchecked; a check is
  the yes (`--link`). The checkpoint API's entry carries `provenance` as a field.
- `infer-keys` left out a whole table when the database refused to count one of its columns (WP139, C76):
  PostgreSQL has no equality for `xml`, and on the AdventureWorks copy five tables — `Person` among them —
  got no inferences and could not be the target of one. The table is now counted again column by column, as
  the profiler does; only the refused column is named and left out. On a catalogue without declared keys
  that is 94 inferred foreign keys where there were 83, none lost; on the catalogue with its declarations
  four more inferred unique keys and the same four foreign keys. Write an older file again.
- `infer-keys` checked an inclusion within one table against the wrong statement (WP138, C75): it asked
  whether any row carries the same value in both columns. A pair therefore „held“ as soon as one such row
  existed — three false inferred foreign keys on AdventureWorks, among them `Department.groupname →
  Department.name` with 11 of 16 rows violating it — and a real reference into the own table, a hierarchy's
  parent column, was never inferred. The key's side is now an alias of the table. On the full catalogue the
  command writes 4 inferred foreign keys (7 after WP137); pairs across two tables are unchanged. A file
  written before carries the false ones: write it again.
- `infer-keys` over a catalogue that declares keys no longer infers what the declarations already answer
  (WP137, C73). A column with a declared single-column foreign key got the next key column holding its values
  as inferred target (`WorkOrder.ProductID → ProductProductPhoto.productid`), a declared key was inferred
  backwards, and a composite key's component was offered twice, once declared and once inferred. On the full
  AdventureWorks catalogue the command wrote 36 inferred foreign keys and writes 7; at the resolution
  checkpoints of one chain 29 inferred offers become 2, both keys the catalogue lacks. This changes what
  `infer-keys` writes and what the proposer offers from a file with inferred keys — write an older file
  again. A catalogue without declared foreign keys, and every run without inferred keys, is unchanged.
- A link that takes a hub no declared key leads to (WP136, C64 — `WorkOrderRouting.ProductID` has no foreign key
  to `Product`; one such link in each of 36 stored chains). An inferred key accepted at the resolution checkpoint
  is now read by the binder — it was ratified and had no effect; the link binds and is translated as under a
  declared key. A new hub named after the concept is bound to the table its model names when staging is
  generated, so the validator's gates judge it. **Output-changing** for a run that meets either shape; a run
  without inferred keys changes only in the review: the unbound link's `link_key_missing` disclosure names the
  relation, the hub and the column, and a hub's stage refused for a link's columns is a `binding_rejected`
  decision where it was a `source_binding` disclosure.
- A link named like a hub that reads another relation no longer takes the hub's stage down with it (WP135, C71).
  `link_product_subcategory` and `hub_product_subcategory` are staged by one model; the hub reads
  `ProductSubcategory`, the link `Product`, and the binding was refused for both (60 links over 36 stored
  chains). **Output-changing:** such a link of a new increment is renamed after its hubs
  (`link_product_product_subcategory`), gets a stage of its own and is bound by its offer; the rename is a
  `link_renamed` disclosure. Existing links keep their names.
- A binding made at sign-off is judged by the gates that read a stage's relation (WP134, C70). The validator
  runs before the sign-off, so a stage a human bound there was never grain-judged: a binding whose relation is
  unique on more columns than a satellite on the stage covers is now refused with `E_SAT_GRAIN_NOT_UNIQUE`'s
  finding, before anything resumes. The same check no longer asks a relation for the keys a stage's translation
  view projects — it refused every binding of such a stage — and asks for the columns the view joins on instead;
  the checkpoint's list of expected columns follows.
- A link that takes one hub twice gets both keys (WP131, C67). Where one participation carries a role and the
  other none — the component and the assembly of a bill of materials — only the role-named one got its key
  translation; the stage hashed a column its relation does not carry and the warehouse refused it. The
  participation without a role now reads the one ratified key the roles leave.
- A stage that reads through a translation view is checked like any other (WP132, C68; WP133, C69). Neither the
  column check (`E_STAGE_COLUMN_NOT_IN_SOURCE`, and the refusal of a binding) nor the satellite grain gate
  (`E_SAT_GRAIN_NOT_UNIQUE`) looked at such a stage — and since hubs sit on natural keys (WP125) most link stages
  are one. A binding whose relation and view carry not every key is refused and disclosed; a satellite whose key
  does not cover a unique key of its relation is refused with the multi-active remedy. `metadata/automatedv.yml`
  names, per translation join, the relation's column the projected key stands for (`reads`).
- A stage can be bound at sign-off again when it carries a hashdiff (WP130, C66). Since hashdiffs keep the letter case
  (WP123) the check behind `resume --bind` and the workbench's sign-off took the generated expressions for column names
  and refused every such binding; the checkpoint listed the expressions as expected columns.
- A translation view's name always fits the platform's identifier limit when its stage's name does (WP129, C65). The
  short form `<stage>_via_<n>_<digest>` adds 13 characters, so on PostgreSQL a stage longer than 50 characters got a
  view the warehouse refused — one satellite of the twenty-sixth AdventureWorks chain. The view now keeps as much of
  the stage's name as fits. Names that fitted are unchanged.
- The validator's column gate (`E_STAGE_COLUMN_NOT_IN_SOURCE`) refused a stage whose derived column is a generator
  expression — WP121's `xml` cast among them, so a run on a relation with such a column would have been refused. The
  stage metadata now records the column each expression reads (`expression_reads`), and the gate judges that.
- Bridge proposals no longer return after a decline, and no path ends where it starts (WP122, C53): a declined
  path is recorded in `metadata/bridge_decisions.yml` and an extension does not propose it again. On the
  twenty-fifth chain's models: 49 bridge decisions over five steps instead of 89.
- A satellite whose payload holds a PostgreSQL `xml`, `json` or geometric column failed on build: AutomateDV merges
  its ghost record by `UNION`, which PostgreSQL refuses for those types (*could not identify an equality operator*).
  Every bound stage now derives such a column as the platform's unbounded text (`text` on PostgreSQL, `string` on
  Databricks); the hashdiff is unchanged, the value is the column's text (WP121, C54). Output changes only for
  relations that declare one of these types.
- Python is pinned to 3.12 (`.python-version`). Without a pin uv chose the newest interpreter it found or could
  fetch; on 3.14 dbt-core 1.9's `mashumaro` fails to import (`UnserializableField: Field "schema" …`), so the
  demos could not run. `requires-python` keeps no upper bound: the core package and its suite run on 3.14
  (CI did until this pin), only the dbt 1.9 demo extra does not. The README says that `uv run` uses the
  project's `.venv`, not a separately created virtualenv (reported by Satyasai Gurazada, DVAUnited).
- `demo/bank_postgres/README.md`: the expected result is `PASS=36` (4 seeds, 4 staging views, 7 raw-vault
  models, 21 data tests) since WP8, not `PASS=29`; the verification table lists `link_transfer`; the
  last-verified note is current. PostgreSQL 18.6 is noted as reported working; 16 stays the verified baseline
  (reported by Satyasai Gurazada, DVAUnited).
- `pyproject.toml`: the `demo-databricks` comment no longer calls the extra keyless-only — it has had real
  workspace builds since WP72 (2026-10-16).
- The README points Windows users to the installer first (reported by Satyasai Gurazada, DVAUnited).
- `demo/bank_postgres/analyses/verify_vault.sql` counts `link_transfer` too (seven vault tables since WP8).

### Changed (CI)
- CI tests on Python 3.12 (the pin) and 3.14 (the newest), so the core keeps its coverage on the newest Python
  that the pin would otherwise have dropped.
- The workbench checks a project id and a run stamp before building a path (WP118, C43): a project id must be
  what its name slugs to, a stamp the start's UTC stamp, anything else is the 404 a wrong id gets. Before, a
  client sending `%2E%2E` reached the store with `..`, and with a `project.json` in the root's parent that was a
  readable, writable and deletable project. Exposure was small (loopback, one user); the check is in the store,
  so every route has it.
- The workbench's client-route fallback served any readable file for an absolute or dot-dot path (`%2F`
  arrives as `/`, and `static / "/etc/hostname"` replaces the base; found by WP118's CodeQL triage): a file is
  served only when its resolved path lies under the bundle directory, anything else answers the SPA.
- `--owner` and the checkpoint form's owner parse without regular expressions: the two patterns backtracked
  quadratically (7 s and 11 s on a 60 000-character spec). Same answers, pinned by a table against the old code.

## [0.12.2] - 2026-11-02

0.12.1's workflow got past lint, type-check and the frontend and failed on one test: the only one of 1575 that
needed an API key. Nothing in the generated output changes — a patch.

### Fixed
- `test_the_client_carries_the_base_url` (WP113) built the Anthropic client, which reads `Settings()`, which
  refuses without a key; the author's `.env` had supplied one, CI has none. The test sets a dummy key and
  clears the settings cache around it, as `test_config.py` does. The definition of done now runs the suite
  with the key unset *and* `.env` set aside (`CONTRIBUTING.md`); an empty variable is not the
  same as an unset one — two tests tell them apart.

## [0.12.1] - 2026-11-01

(The tag exists; its workflow failed on the test above, so there is no GitHub release of it either.)


0.12.0's tag was pushed, and its release workflow failed in the first step: CI on `main` had been red since
2026-10-30 and nobody had read it. Nothing in the generated output changes — a patch.

### Fixed
- CI and the release workflow install the `catalogue` extra, so mypy sees SQLAlchemy's types:
  `source_schema_reader.py` (WP96) and `profiler.py` (WP98) subclass and return them, and without the extra
  mypy strict reported five errors on every push from 2026-10-30 17:01 on. `CONTRIBUTING.md` names the same
  command.
- The workbench's Project test answered a settings save with the settings alone, where
  `PUT /api/projects/{id}/settings` answers with the whole view; the perspective then read `environment` of
  nothing and vitest exited red on two unhandled errors while all 34 tests passed (since WP113, 2026-10-31).
- An import block in WP117's test file was unsorted; ruff's local cache had reported the tree clean, so the
  definition of done before 0.12.0 held on a stale answer — `ruff check --no-cache` finds it.

## [0.12.0] - 2026-11-01

(The tag exists; its workflow failed before building, so there is no GitHub release of it. 0.12.1 is the
same tree plus the fixes above.)


Nine days and work packages WP82, WP92–WP117 after 0.11.0. The positioning is decided (ADR-0015: the
consultant's single-user tool, a project root that moves whole) and the source system becomes an input in
its own right: the declared schema, column profiles and data-inferred keys are read from the database by
explicit, scoped commands (`source-schema`, `profile`, `infer-keys`; ADR-0018), and where no requirements
document exists yet, `draft-requirements` drafts one from the catalogue for a human to correct (ADR-0019 —
measured first as an experiment with two paid chains, then built; no source-driven mode). The Business
Vault gains bridges along a named or ratified link path (ADR-0016's second half), the generator a naming
profile, the workbench project settings and deleting. A stage no rule can bind is bound at sign-off and
carried; composite-key translations, role columns from foreign keys and optional participants as links of
their own close the hands-on-build and chain findings. Eight corrections came out of keyless PostgreSQL
builds of the paid chains' projects (WP100–WP103, WP105–WP108): two would have hashed a link from one
column or loaded another table's unit as a product's — so the count for 1.0 criterion 2 (two consecutive
minors without a wrong-data fix, `docs/status.md`) starts after this release.
Live: three paid five-step chains (2026-10-30 twice, 2026-10-31), all green; the fifth projects build
PASS=421 of 421 and PASS=484 of 514 keyless on PostgreSQL. No export into another generator (ADR-0020).

### Added
- `vault-agent draft-requirements` (WP117, 2026-10-31, ADR-0019, backlog C1 and C27 stage 4): a requirements
  document drafted deterministically from the declared source schema — what each table is, what identifies
  it, what it records, how it refers to other tables, in the catalogue's words and nothing else — headed by a
  typed `status: unreviewed` mark a human clears after correcting it; `run` flags an unreviewed draft
  (`requirements_unreviewed`, a decision) and the proposed ADR names the provenance. No source-driven mode.
- Bridges (WP115, 2026-10-31, backlog C22's open half, ADR-0016): a bridge along a link path
  `hub,link,hub[,link,hub…]` (a role as `hub:role`) over the as-of spine, each link valid by its
  effectivity satellite or its load date, in vault-agent's own SQL as the PIT is. Named at start
  (`vault-agent run --bridge PATH`, the workbench's `bridges`) or proposed from two links that cite
  the same requirement around a shared hub and ratified at sign-off (`resume --bridge` /
  `--no-bridge`, the Review perspective; unanswered, a proposal is declined). Verified by a keyless
  PostgreSQL build of the bank demo: every as-of date's pairs equal the effectivity rows' validity
  and the seed's own dates, the second build idempotent.
- A naming profile (WP114, 2026-10-31, backlog C3, the naming half): `rules/naming.py` holds the physical
  names the generator writes — staging prefix, hash-key and hashdiff suffixes, the load-date, record-source
  and effectivity columns, upper or lower technical case — as one typed value a run carries; the default
  is the house style and renders byte-identically. `vault-agent run --naming-profile FILE`, a project's
  settings (`naming`), `metadata/naming.yml` beside a non-default vault's model, and an extension adopting
  its vault's profile (a different one is refused). Construct prefixes and CamelCase stay deferred.
- Project settings in the workbench (WP113, 2026-10-31, backlog C3, the settings half): `settings.json` per
  project — target platform, the two model ids and an Anthropic-compatible base URL — edited in the Project
  perspective, applied to every run the project starts, recorded in `run.json` and reproduced by the run's CLI
  equivalent; `vault-agent run` gains `--primary-model`, `--heavy-model` and `--anthropic-base-url`, and a
  run's `pending.json` carries them so `resume` and `continue` build the agents the run started with. The API
  says whether the key is set, never its value. The naming profile is WP114.
- Deleting in the workbench (WP112, 2026-10-31, backlog C2): `DELETE /api/projects/{id}/files/{name}`,
  `DELETE /api/runs/{id}` and `DELETE /api/projects/{id}`, with the rules that keep what another run
  depends on — a file a run has read, a run another run extends (in any project), a running run until
  cancelled and a paused run until decided or discarded — each a 409 that names the reason; the server
  forgets a deleted run; the frontend asks before each deletion and shows the reason when refused.
- A coverage floor for the workbench package (WP111, 2026-10-31, backlog C19): CI runs the suite with
  `--cov=vault_agent.ui` and `[tool.coverage.report] fail_under = 85` fails the job under it; 45 tests
  through the API cover every action that hands a path to the disk or a subprocess, every error branch
  and every console command — `vault_agent.ui` from 82 % to 94 % line coverage. A local `uv run pytest`
  is unchanged.
- An AdventureWorks data loader (WP110, 2026-10-31, backlog C23): `uv run python -m
  eval.adventureworks.load_postgres --url postgresql://… [--csv-dir DIR] [--replace]` fetches Microsoft's
  68 CSVs (MIT) into a cache, creates the schemas, tables, keys and unique indexes of the DDL instrument
  (column names folded to lowercase, as the generated projects reference them), adds `load_datetime` and
  `record_source`, copies each file as the install script's own `BULK INSERT` options say — now transcribed
  into `schema_extract.json` as `bulk_insert` — and applies the 90 foreign keys last. 759 239 rows in 29 s,
  Microsoft's counts to the row; the chain's fifth project builds PASS=421 against it.
- `W_UNTRACED_CONSTRUCT` (WP109, 2026-10-31, backlog C6): a hub, link or satellite of this run that
  cites no requirement while requirements were parsed is a validation warning — a disclosure, never an
  error. The links the ratified-proposal appliers build are exempt (recognised by the appliers' own
  naming), an existing vault's constructs are not this run's. On every kept chain the modeler cites,
  so the gate fires nowhere today; it guards the next model release and hand-edited models.
- The C1 experiment's instrument and cases (`eval.adventureworks.draft_requirements`, six
  `adventureworks_drafted_*` cases, `eval.c1_compare`): requirements drafted deterministically from the
  catalogue, run as a chain against the analyst's documents on one commit (2026-10-30). The draft kept
  Microsoft's natural keys where the prose had lost them and cost 60 % more review decisions.
- Keys inferred from data (ADR-0018 accepted 2026-10-30, Option B; WP99, backlog C27 stage 3): `vault-agent infer-keys
  --source-schema FILE --out FILE [--candidates name|type]` reflects the tables a declared schema
  names and writes, beside the declarations under their own `inferred_keys` key, the columns
  unique over every row and the inclusion dependencies the data holds — each with the rows
  checked, the distinct values on both sides, the candidate tier, the tied key columns of equal
  domain and the wider ones that also contain every value; one inference per column. The link
  proposer offers them with `provenance: inferred`, resolving a tie through the key column an
  existing hub binds; `--accept`
  declines them on the record and only `--link Table.Column` (or a yes at the prompt, whose default
  is no) builds one; the modeler's prompt and the travelling catalogue never see them. Measured on
  the key-less AdventureWorks data copy against the extract's declared keys.
- Profiling read from the source system: `vault-agent profile --schema S [--table T] --out
  profiling.yml` writes the file `run --profiling` reads — row counts, null and distinct ratios
  exact over all rows; `range` (numeric and temporal columns only), `lengths` and value `patterns`
  selectable by `--check`, `--examples` off by default; a column the database refuses is omitted
  and named, never zeroed. The house format grows by `min`, `max`, `min_length`, `max_length` and
  `patterns`, which reach no model input; the mapper finds a profile by normalised name as the
  validator does. ADR-0008 #4's explicitly invoked, read-only, scoped step — the pipeline still
  reads no row (WP98, backlog C27 stage 2; measured on the AdventureWorks data copy, PostgreSQL 16).
- Bindings at sign-off: a staging model no rule could bind is bound by the human — `resume --bind
  "STAGE=RELATION"` or `--bind "STAGE=RELATION(STAGE_COLUMN=column, …)"` with aliases where the relation
  carries a key under another name; the workbench's checkpoint lists every such stage with what a
  binding must carry, and the interactive prompt asks. Checked before anything resumes (the relation
  must carry every hashed column after the aliases); applied last among the binding rules; the
  binding and its aliases travel to the next increment with the catalogue (WP82, backlog C18's
  second half). On the paid chain's last step, seven of the eight stages that still needed a
  hand-made view bind this way; the eighth is a join (backlog C28).
- CLI/workbench parity (WP82, backlog C4): the workbench takes `--map` (`mappings`), the edited
  mapping file's multi-source answers (`mapping_sources`), `--profiling` and `--target-platform`;
  a test holds every option of `run` and `resume` against the API's request models, in both
  directions, so the next CLI option cannot bypass the workbench silently.
- Positioning decided (ADR-0015, accepted 2026-10-26, Option C): vault-agent is the consultant's
  single-user tool, run inside an engagement; a team tool with logins and a shared checkpointer is a
  later ADR of its own. Its consequences (WP92): a workbench root can be copied or moved to another
  path or machine and opened there from any working directory — a run is located by its place under
  the root, never by the path `run.json` recorded (backlog C24; the shipped demo no longer needs the
  repository root as working directory); the loopback-only binding is pinned by a test; a handover
  chapter in the operations manual (15) says what the customer receives, what stays, and what the
  checkpoint's owner field proves.
- Composite-key translation (WP93, backlog C28): a foreign key on a surrogate now reaches a hub
  keyed on several columns through one LEFT JOIN that projects every key column — the proposer's
  trigger reads the hub's key columns, the gate admits a translation over the whole key, the stage
  hashes the projected columns in the hub's order. A NULL surrogate is a NULL participant, not a
  dangling reference: the translation view's `not_null` tests hold `where "<surrogate> is not null"`
  (every translation, WP36's included), and a translated participation is zero-keyed when both the
  surrogate and the projected key are of null-safe types. The paid chain's last step builds without
  any hand-made view (release criterion 3's AdventureWorks clause).
- An optional participation whose hub cannot be zero-keyed is a link of its own (WP94, backlog
  C30): `E_LINK_OPTIONAL_PARTICIPANT` refuses a link of three or more
  participations that takes such a hub through a column declared nullable or profiled with NULLs —
  AutomateDV drops every row with a NULL foreign-key hash, with all its other relationships — and
  its remedy names `link_<anchor>_<hub>`; without evidence of nullability the same finding is the
  warning `W_LINK_OPTIONAL_PARTICIPANT`. The catalogue can now say that a column is `nullable`
  (`SourceColumn.nullable`, carried by `metadata/source_catalogue.yml`).
- A role-qualified participation reads the relation's foreign-key column that resolves to its hub
  (WP95, backlog C29): the alias a human typed at sign-off (`SALES_PERSON_BUSINESSENTITYID=
  SalesPersonID`) is derived from the catalogue — one key into the hub, or the column the role names,
  or the last role with the last column — before WP73 judges the relation, and the evidence tier no
  longer declines a relation for an alias the modeler invented (`StoreID` on `Store`). Recorded as
  `role_columns` in the staging metadata and carried as `stage_aliases`. The chain's last step needs
  four sign-off bindings instead of seven; none of them an alias for a role.
- A table's own comment in the declared source schema (WP97, backlog C31): `comment:` on a table entry,
  read verbatim from the catalogue by `source-schema`, carried by the AdventureWorks derivation (66 of 68
  tables), shown to the entity resolver and the source mapper beside the column comments — and to no other
  agent, because a change to the modeler's input is a measured change. Absent, nothing changes.
- The declared source schema read from the source system's catalogue (WP96, backlog C27 stage 1,
  ADR-0017 accepted 2026-10-30, Option A): `vault-agent source-schema --schema S --out FILE` with the SQLAlchemy URL in
  `VAULT_AGENT_SOURCE_URL` transcribes tables, columns in order with the vendor's type spelling and
  nullability, column comments verbatim, primary and unique keys and foreign keys into the file
  `run --source-schema` reads — deterministic, metadata only, no row read, the password never in the
  file or a message. Extra `catalogue` (SQLAlchemy); the driver is the operator's. Measured on
  PostgreSQL 16 against the AdventureWorks DDL (`eval/adventureworks/postgres_ddl.py`, the schema half
  of C23): 68 tables, 465 columns, 90 foreign keys, 440 comments, every key equal to the extract's; a
  PostgreSQL `xml` column is spelled `xml`, which SQLAlchemy's dialect alone did not.

### Changed
- A translation is ratified once per key (WP116, 2026-10-31, backlog C42): the review queue asks one decision
  per translated key — the hub, the relation joined through, the natural key — and discloses the per-construct
  `link_translation` and `sat_translation` items under it, grouped by key; before, every translated link and
  satellite was its own decision although the gates already refuse an unratified translation (60 decisions
  for 21 relations on the C1 experiment's drafted arm). The review record's two second-generation samples are
  re-read under the rule (91 → 90, 95 → 94).
- `metadata/source_catalogue.yml` carries a table's primary key, unique keys and foreign keys in the
  house shape where declared (WP106, 2026-10-31, backlog C41), so a relation carried into a later
  increment can be judged by the same rules as one of the increment (WP95's role derivation at
  binding time); a table without keys renders byte-identically.
- The eval metric `stage_refs_inferred` counts every stage a human must still bind — inferred
  (`SOURCE_BINDING`) and refused (`BINDING_REJECTED`) alike, each once (WP105, 2026-10-31, backlog
  C39); it had read 0 for a project with two refused stages. Archived results keep their numbers.
- The WP34 §6 review record is split, within a modeler model, into product generations (WP104,
  2026-10-31): `eval.wp34_check.REVIEW_GENERATIONS` draws a boundary at the first chain under new
  decision classes, and a chain is judged against its own generation's chains before it, „cannot be
  judged" until three exist (the WP62 precedent). The 5.5 record's second generation begins at the
  twenty-second chain (2026-10-30, WP79–WP99: `link_binding_evidence`, `link_translation`), whose 91
  seeds it; the seven chains before it close the first; no sample is pruned and no archived judgement
  of the first generation moves.
### Fixed
- A flag the code generator or the model merger raised for an earlier modeler attempt no longer
  reaches the sign-off (WP108, 2026-10-31, backlog C8): both re-derive their flags on every run. On
  three kept chains every recorded generator flag — 19 of 19, seven of one chain's 95 review
  decisions — was a first-attempt gap the second attempt had repaired. The modeler's repair-memory
  flags stay: they record what the memory did and cannot be re-derived from the final model.
- `dbt_project.yml` carries a `seeds:` block, and the contract-pinned seed column types, only for
  stages that read a seed (WP107, 2026-10-31, backlog C10): a grounded project whose stages all read
  `source()` relations or the `inferred` block has no `seeds:` key, so dbt no longer warns on every
  parse and build that the paths apply to no resource. Ungrounded projects and the bank demos are
  byte-identical.
- The eval harness carries a step's `stage_aliases` into the next step as `run --existing` and the
  workbench do (WP106, 2026-10-31, backlog C40): a role column WP95 derived or a human typed had
  travelled in the product and not in a measured chain, where WP73 then refused the carried relation.
- A link's staging binding an earlier increment made is no longer overruled by a later increment's
  offer (WP105, 2026-10-31, backlog C38): the link's relation resolution answers the carried binding
  first, at every call site, so the gates and staging agree. The twenty-third chain's step 4 had
  re-pointed two product→unit-measure stages from `Product` (bound in step 3 by the evidence tier)
  to `ProductVendor`, the one relation Purchasing offered, and loaded the vendor's purchasing unit
  as the product's size and weight unit — 265 link rows each, none agreeing with the source, every
  gate green. Measured keyless: the chain's fifth project builds PASS=421 of 421 (was 417), both
  links holding all 504 products with the real unit on 176 and 205 of them; three kept chains
  otherwise byte-identical. A ratified mapping, a ratified proposal and a human's binding still
  win over a carried binding.
- Two surrogate→natural-key translations in one stage whose hubs are keyed alike (`Department.Name` and
  `Shift.Name` in one link) rendered a view projecting `NAME` twice, which dbt and the warehouse refuse —
  and which, accepted, would have hashed both hubs from one column. The second and every later translation
  projecting a name an earlier one took is now projected as `<KEY>_VIA_<THROUGH>` (`NAME_VIA_SHIFT`), the hash
  keys, the link key and the tests following; the renderer refuses a duplicate projection outright (WP100,
  2026-10-30, found by the C1 experiment's build).
- A hub that became multi-source on one step lost its grandfathered stage name on the next (`stg_unit_measure`
  renamed `stg_unit_measure_unitmeasure` while the satellite it carried still read the old name — the project
  did not parse), and from the first multi-source step on every feed's stage hashed that satellite's payload,
  one of them a `NAME` its relation lacks. The carried catalogue's `stage_bindings` now says which feed is
  grandfathered on every later step, an existing satellite's payload goes to that feed's stage alone, both
  generators name that stage through one helper, a satellite whose legacy feed cannot be identified is flagged
  instead of guessed, and `project_self_contained` also fails on a raw-vault model reading a stage the project
  does not render (WP101, 2026-10-30, found by the same build).
- A translation view joining several relations could be named longer than the warehouse allows
  (`stg_sales_order_customer_via_customer_and_creditcard_and_…`, 103 characters; PostgreSQL ends at 63 and
  dbt refuses the relation). The platform profile now carries its identifier limit (PostgreSQL 63, Databricks
  255); a translation name that would not fit becomes `stg_<link>_via_<n>_<digest>` — deterministic, the joined
  relations still named in the view's header and metadata — and any other staging name over the limit is
  flagged rather than truncated (WP102, 2026-10-31, found by WP100's build).
- The derived AdventureWorks cases declare every column's nullability from the extract (465 columns, 77
  nullable), in the key order `vault-agent source-schema` writes; WP94's optional-participant gate, which had
  only been able to warn there, refuses on them — both chains of 2026-10-30 had carried the warning on their
  fifth step over the link that lost 17 489 of 31 465 orders (WP103, 2026-10-31, found by WP102's build).

### Security
- Dependabot alerts 44–46 (`dompurify` 3.4.16, one critical), 47 (`certifi` 2026.5.20, critical),
  48–55 (`pypdf` 6.19.0) closed on 2026-10-24 by lock-only upgrades: pypdf 6.21.2, certifi 2026.10.23,
  dompurify 3.4.17, undici 8.12.3 — the last pre-empting two `undici` advisories and three `pypdf` highs
  published the same evening, which never became alerts.
- Dependabot alert 56 (`langgraph-checkpoint-sqlite` 3.1.1, GHSA-6hmw-9432-67qq: namespace labels
  containing `.` reach other namespaces in the SQLite store) closed by a lock-only upgrade to 3.1.2
  (`langgraph-checkpoint` 4.3.0 came with it); alert 43 (`katex` < 0.18.2, prototype pollution
  bypassing trust restrictions) closed by moving the workbench to `mermaid` 12 (katex 0.18.10). Mermaid 12
  lays out with ELK by default; the workbench pins `layout: "dagre"`, so every diagram is drawn as before
  and the ELK chunk is never fetched. Alerts 25 and 26 (`oauthlib`) stay as before.

## [0.11.0] - 2026-10-23

One day after 0.10.0 in calendar time, a week in work: the data defects a hands-on build of the
whole AdventureWorks vault found are closed and measured (zero keys for nullable link participants and the hub
rows they point at, multi-active satellites on multi-source hubs, a satellite-grain gate, homonym keys), link
stages that several relations offer bind from the catalogue's evidence instead of staying inferred, and the
Business Vault starts: point-in-time tables in vault-agent's own SQL, because AutomateDV 0.11.4 deprecates its
`pit()`/`bridge()` (ADR-0016). That vault builds PASS=421 with PITs, 180 of 180 incremental models
idempotent, three hand-made views left of seven. Verified keyless on PostgreSQL throughout; one paid chain
(2026-10-23) all green with the new grain gate firing and followed live. Releases stay below 1.0 — the
criteria are now written down (`docs/status.md`).

### Fixed
- A link no longer hashes a same-named column that means something else: a ratified foreign key's
  translation wins over it (`SalesOrderHeader.AccountNumber`, a financial account, beside
  `CustomerID → Customer`), and the translated key is projected beside the homonym (WP89, backlog C26).
- A link's zero key now points at a hub row: every hub a zero-keyed participation reaches gets `-1`/`-2`
  rows through a generated view (keys cast to the hub stage's warehouse type at run time) and stage in its
  `source_model` list (WP86, backlog C25).
- A link no longer drops a source row whose participant key is NULL, and a satellite on it no longer
  orphans that row: every stage that hashes a link key declares the participant columns as
  AutomateDV `null_columns: optional` (zero key `-2`) when the bound relation types them integer or
  character; the source catalogue now carries declared column types so later increments apply it to
  earlier domains' links (WP83, backlog C12 phase 1). Zero-key rows in the hubs are phase 2.
- A multi-active satellite bound to one feed of a multi-source hub is generated as `automate_dv.ma_sat`
  with its child-dependent key; before, it was a plain `sat` that lost the key and re-inserted on every
  run (WP84, backlog C11).
- The AdventureWorks extract reads every primary key (it found none: the install script writes
  `WITH CHECK ADD`), clustered unique indexes, and ignores commented-out key columns; the datasets
  carry `primary_key` / `unique_keys` (WP85).

### Added
- Business Vault, first increment: `--pit --as-of-start --as-of-end [--as-of-grain]` (and the workbench's
  run start) generates `models/business_vault/` — a `dbt_utils` as-of spine and one point-in-time table per
  hub with two or more descriptive satellites, in plain SQL (AutomateDV deprecates its `pit()`); ghost
  entries are AutomateDV ghost records, which the project now enables when PITs are on (WP91, ADR-0016,
  backlog C22).
- A link several declared relations offer binds to the one its satellites' payload or its
  participations' primary key singles out, as a `link_binding_evidence` review decision naming the
  rivals (WP90, backlog C18).
- Every workbench diagram has zoom (in, out, fit, 1:1, Ctrl+wheel), two-way scrolling in a height-capped tile
  and full screen; the zoom is remembered per tile while the page is open (WP88, backlog C5).
- At sign-off a bare email is accepted as an owner and stored as address with its local part as name, in CLI and
  workbench alike; the workbench says at the field what is wrong (WP87, backlog C9).
- `demo/workbench-adventureworks/` regenerated on the fixed generator: five runs, the last one PASS=340 and
  idempotent on PostgreSQL.
- Gate `E_SAT_GRAIN_NOT_UNIQUE`: a satellite whose key covers no primary or unique key of its relation
  is refused, with the missing columns as the remedy's child-dependent key — such a satellite holds
  several rows per key and load date and re-inserts on every load (WP85, backlog C13). 36 gates.

## [0.10.0] - 2026-10-22

Six weeks and work packages WP11–WP80 after 0.9.1: brownfield extension with entity resolution and
links from declared foreign keys, ratified before modelling; composite keys; the AdventureWorks
five-domain chain all-green on Sonnet/Opus 5.5 and built on PostgreSQL and Databricks; a project that
carries its catalogue and stage bindings from step to step; and the browser workbench (ADR-0014). A
step-by-step build of AdventureWorks ships as `demo/workbench-adventureworks/`. Known open
defects found by that build are tracked as C11–C13.

### Added
- `demo/workbench-adventureworks/`: five finished workbench runs — all AdventureWorks domains modelled
  step by step as brownfield extensions — to browse with `vault-agent ui --root demo/workbench-adventureworks`
  without a key; owner identity replaced by `John Doe <john.doe@acme.com>`, paths repo-relative,
  `inferred_views.sql` for the seven link stages no rule binds (C14).
- The workbench's Model perspective shows the vault **by subject area**: one diagram per source
  schema, with the hubs and links of other areas it reaches drawn dashed, derived from the
  relation each construct's stage reads — no model field, no flag (WP80). Constructs whose stage
  is inferred form the `(unbound)` area, the Project section's „to provide“ list as a picture.

### Fixed
- A source column named like a reserved word (`Group`, `Primary`) made the staging view
  unparseable on PostgreSQL and Snowflake while it built on Databricks — AutomateDV renders
  columns unquoted. The stage now escapes such a column through AutomateDV's `escape: true` with
  the platform's physical spelling and exposes it as `GROUP_`, which every raw-vault model names
  (WP79). PostgreSQL's 101 reserved keywords are the list.
- A brownfield step lost the stage bindings earlier increments had made by resolution (the offer
  tier, a ratified proposal or mapping) — they were re-derived from the increment's tables alone
  and fell to `raw_<base>`; the twentieth chain's whole-vault build showed 24 of 34 unbound stages
  had been bound in an earlier step. The catalogue now carries `stage_bindings` and staging keeps
  them unless this run's own resolution binds the stage (WP77).
- A hub declared with a single feed counted as multi-source, so a satellite on its own relation
  under it was refused as feed-ambiguous — and the WP56 relation inference re-set the relation
  the gate's remedy had dropped, attempt after attempt (the nineteenth chain's red step). Two or
  more feeds are multi-source now; the inference withholds a relation a gate would refuse; a
  re-bind replaces its `binding_rejected` refusals instead of appending them (WP75).
- The source mapper's re-bind rebuilt staging without the vault being extended, so a brownfield
  run renamed a grandfathered `stg_<entity>` to `stg_<entity>_<source>` and rebound it, while the
  raw-vault hub still read `stg_<entity>` — a vault that cannot build. Replayed from a recorded
  paid run of the brownfield case; live since 2026-09-17.
- A tool answer that double-encodes an object-valued field (the value as a JSON string) is
  decoded instead of crashing the run; each repair is counted as a backstop in the trace. One
  paid run was lost to this before the backstop existed.
- In brownfield mode the modeler's links to existing hubs, and satellites on existing hubs or
  links, were dropped while parsing its answer: only hubs the delta itself emitted counted as
  known, although the extension prompt asks for links to existing hubs by name. The defect
  dates from the brownfield merge (2026-07-29). Existing hubs and links now count; a reference
  to a hub in neither the delta nor the vault is still dropped.
- A chain's `validation_gate` and `pipeline_health` read the final step only, so a red step under
  a green last step scored a healthy chain (WP52). Both are now the minimum over all steps, as
  preservation already was; the details name every step and the worst.
- A satellite the key gate refused and the modeler re-emitted unchanged was always dropped into a
  review decision, although its remedy had named the parent whose key the relation carries. With
  exactly one such parent it now moves there (`retired_reparented`, a disclosure; WP52).

- A chain resumed with `--resume-chain` scored its resumed steps from reconstructed states that
  carry only the model, so the chain's `validation_gate` read 0.0 (WP52's minimum over steps)
  and its review counts summed only the steps actually run (42 of 127 on the seventh chain).
  Resumed steps now take their scores and counts from their persisted result files
  (2026-10-07).
- A connection dropped while an answer was streaming surfaced as a raw `httpx.ReadError` and
  ended the run unretried: the SDK wraps transport errors only around the initial request. The
  retry loop now catches `httpx.TransportError` beside `APIConnectionError` (2026-10-07, the
  seventh chain's step 5).

### Changed
- The workbench's project root belongs outside the repository: `workbench/` and `workbench-demo*/` are
  git-ignored, the runs committed under `workbench/myproject/` and `workbench-demo$/` are no longer
  tracked, and README, evaluator guide and chapter 14.1 start the workbench with
  `--root ~/vault-agent-workbench` (C14).
- The AdventureWorks eval datasets declare base types where the install script used one of its
  six alias types (`Name`, `Flag`, `NameStyle`, `Phone`, `AccountNumber`, `OrderNumber`): the
  extractor transcribes the `CREATE TYPE` definitions and the derivation resolves them (WP64).
  42 columns change from an alias to `nvarchar(n)`/`bit`; comments are untouched.
- A contract field's type is the declared column type where the source schema declares one
  (WP63): SQL Server base types map deterministically to JSON Schema types, the model's answer
  counts only for undeclared or user-defined types, and `undetermined_type` is raised only
  then. The agent had asked the model for types it already held — Sonnet 4.6 guessed them from
  the names, Sonnet 5.5 answered `unknown`.
- The default models are Claude Sonnet 5.5 (primary) and Claude Opus 5.5 (the modeler), in the
  auto tool-call mode (WP62, 2026-10-09): on the first 5.5 chain the pipeline was twice as fast
  and 29 % cheaper with zero backstop fires. `FORCED_TOOL_CHOICE=true` with the 4.x models remains
  a valid configuration. The WP34 §6 review record is kept per modeler model; the 5.5 record
  starts empty and judges from its third chain.
- The WP34 §6 review clause judges a chain's decisions against a distribution (WP53): the
  one-sided 95 % prediction bound over the recorded normal chains before it, the run itself and
  later ones excluded, instead of one chain's number (148). Six chains are recorded; fewer than
  three cannot judge. The sixth chain (156) still fails against its five predecessors (151.9).
- `extension_conflict` — the merger refusing a delta that re-states an existing hub's key, an
  existing link or an existing satellite — is an advisory flag, not an error (WP52). The vault is
  kept unchanged as before and the flag stays a review decision; a run no longer fails
  `pipeline_health` on it, because nothing in the generated vault is wrong.

### Changed
- The WP34 §6 review ceiling has a floor (WP70): max(the one-sided 95 %
  prediction t-bound, mean + 5 decisions). The 5.5 record's spread (sd 0.5) had made the t-bound
  a demand for sameness; every 4.x verdict reproduces, the report line names which bound
  applied. `eval.wp34_check.REVIEW_TOLERANCE`, `review_bounds`.

### Added
- The workbench's Run perspective shows whether the written dbt project resolves (the stages
  dbt cannot resolve, the stages a human must still provide) and parses it on request with
  `dbt parse` when dbt is installed — keyless, no warehouse, persisted per run (WP78). A build
  stays outside the workbench.
- The source catalogue travels with the model (WP74): `metadata/source_catalogue.yml` beside
  `dv_model.yml`, loaded by `--existing` into `carried_schemas` — read by staging alone — so a
  brownfield step's project keeps every earlier increment's bindings and source blocks and
  parses whole; `unresolved_stage_refs`, the metrics `stage_refs_unresolved` /
  `stage_refs_inferred` and the scorer `project_self_contained` (gated on the chain). Found by
  WP72's Databricks build: the fifth step's project was unparseable, and no chain had built one.
- A grounded project declares its inferred relations under an `inferred` source block in the
  target schema (WP76), so the project parses whole and a build fails only on the stages whose
  relation nobody provided; seed-world projects keep the bare name. Eighteen chains had produced
  projects dbt could not parse.
- `E_STAGE_COLUMN_NOT_IN_SOURCE` (WP73): a staging model bound to a declared relation that
  lacks a column its hash keys or derived columns read is refused — the generalisation of
  `E_SAT_KEY_NOT_IN_SOURCE` to every construct. `bind_sources` refuses such an override or name
  match itself (`binding_rejected`, a review decision), so the mapper's re-bind cannot
  re-introduce what the validator refused; and a ratified link proposal binds a link only when
  its hub is built from the proposal's table alone (a multi-source hub bound every link on it to
  the last license's table — 13 stagings in WP72's chain, in every chain, seen only by a build).
- `demo/bank_databricks/` (WP72 stage 1): the bank demo's twin on Databricks, built live on a
  Free Edition warehouse — WP35's four open acceptances held and its three questions answered
  (append semantics without a `unique_key`, UPPER_SNAKE identifiers resolve, the profile's
  catalog suffices). Stage 2 the same day: the person step's generated project built against
  the real 13 AdventureWorks tables on the workspace (`PASS=48`, hubs equal to their sources'
  keys). Stage 3: the five-step chain generated for Databricks and its increments built across
  all 68 AdventureWorks tables (37/39 hubs, 32/51 links, 92/96 satellites); nothing failed for a
  platform reason, and the build exposed two generator findings no chain could see — a brownfield
  step's project is not self-contained, and 13 link stagings are bound to relations lacking a
  hashed column (WP candidate).
- The resolution checkpoint in the workbench (WP71): `GET …/checkpoint` says its `phase`
  (`resolution` before the modeler, `signoff` after — the CLI's own predicate) and at the
  resolution phase lists the pending links, relationship tables, key licenses and entity
  resolutions as the CLI prints them; `POST …/checkpoint` takes `links: {key: build}` as
  `--link` / `--no-link`; `run.json` records which pause each decision answered. The Review tab
  shows the phase with build/decline per proposal and no owner fields before sign-off. Found by
  the demo rehearsal: a grounded run pauses twice, and the workbench had shown the sign-off
  view both times.
- Workbench cancellation and restart robustness (WP69): `POST /api/runs/{id}/cancel` stops a
  running run into an `interrupted` thread the CLI continues (`vault-agent resume --out <run>`)
  or discards; `POST …/continue` does the former through the API; a finished run's state is
  persisted beside its trace so Model, Artefacts and the console answer after a restart; a run
  the server died on is reconciled at the next start. `_run_pipeline` takes an optional
  `thread_id`. The Run tab gains Cancel, Continue and Discard.
- The workbench console (WP68, ADR-0014 §4 phase 1): the right pane explains a run from its
  state with no model call — `status`, `items`, `explain`, `why`, `show`, `gates`, `flags`,
  `steering`, `cli`, `what if …` (the CLI command an action would be, without running it) —
  through `POST /api/runs/{id}/console`. `rules/catalogue.py` carries every gate code's and
  flag kind's one-line meaning, guarded against the validator, `FlagKind` and chapter 8.
  Operations manual chapter 14.6.
- The workbench frontend (WP67, ADR-0014): `frontend/` (Vite + React + TypeScript + Tailwind)
  served by `vault-agent ui` at `/` — projects, runs, a status strip derived from the trace, the
  checkpoint decided in the browser, both graphs, the artefacts, the event log; every action is
  recorded as its CLI equivalent. `GET /api/graph` (the nodes with their tool names), a
  project's run history, and the contract-owner decision now carries its contract as `asset`.
  Operations manual chapter 14.4–14.5; a frontend CI job; the release builds the bundle.
- The workbench backend (WP66, ADR-0014): `vault-agent ui` serves the pipeline as a local API on
  `127.0.0.1` — projects as folders, runs as background tasks over the CLI's own internals with
  the equivalent CLI invocation recorded, the checkpoint read and decided through the CLI's
  decision paths, events from the trace, the model as JSON and Mermaid, and the declared source
  schema as an `erDiagram`. Extra `ui` (fastapi, uvicorn). Operations manual chapter 14.
- `FORCED_TOOL_CHOICE=false` (WP60): the LLM client asks for its tool with `tool_choice: auto` and an
  instruction line, retrying a text-only answer — the mode Opus 5.5,
  Sonnet 5.5 and Fable 5.1 need, which return a 400 on forced tool use. The default (forced)
  request is unchanged.
- The modeler's retry is a repair, not a new draft (WP57): the payload carries the previous
  attempt's model (`previous_model`, the delta) beside the validation issues, and a steering line
  (`repair_not_redraft`) asks for exactly the changes the issues name. Until now every attempt was
  drawn afresh and a fix could vanish in the next attempt.
- `hub:role` in a link's `connected_hubs` is read as a role-qualified participation (WP58), the
  notation `driving_key` already used; two links written that way had been dropped as unknown hubs.
- A satellite without a `source_table` whose attributes are all columns of exactly one declared
  table reads that table (WP56): on a collapsed one-hub link it moves with the inferred relation
  instead of being dropped; on a hub a relation other than the hub's own is set
  (`relation_inferred`, a disclosure; backstop `satellite_relation_inferred`). A lone timestamp
  infers nothing.
- A link with one known hub is collapsed into that hub (WP55): its satellites that declare a
  relation move to the hub (`link_collapsed`, a disclosure; backstop `one_hub_link_collapsed`)
  instead of the link and its satellites being dropped as two `dropped_record`s and the payload
  lost for the attempt.
- A gate for the lost payload (WP54): `E_HUB_PAYLOAD_UNREAD` refuses a hub built from a declared
  table of the increment whose payload columns no satellite reads, naming the columns and the
  parent to hang them on. Until now a hub without any satellite on its table raised only the
  `W_HUB_NO_SAT` warning, and two tables' descriptive columns vanished from a live chain unseen.
  Verified keyless and on PostgreSQL (`demo/fk_links_postgres`, four satellites added: PASS=134).
- A link's relation resolved by more than its name (WP42): a link used to be tied to its source
  relation by its construct name, and the modeler names links freely — over six recorded chains the
  name bound 84 of 348 links, leaving the rest invisible to every key repair and every link gate.
  The relation is now found by name first and otherwise by the single declared relation whose
  offer — the hubs built from it plus the hubs its single-column foreign keys resolve to, counted
  with multiplicity — covers the link's participations; two fitting relations bind nothing. Replayed
  over those chains: role warnings 18 → 5, repaired participations 103 → 199, and three links whose
  name never matched a table are now refused for hashing a hub from another entity's key
  (`link_store_sales_representative` from `Store.BusinessEntityID`). A link bound this way also
  stages from that relation instead of an inferred `raw_<name>`: over the same chains the number of
  link stages left to an inferred binding fell from 185 to 47 — 45 ambiguous or unbindable, 2
  sharing a hub's stage, which the hub's binding decides. Built on PostgreSQL (`demo/fk_links_postgres`,
  `link_bom`) and verified in a paid chain (2026-09-17): role warnings 4 → 0, no link stage left
  inferred while one declared relation offers it.
- Role columns from declared keys (WP41): a role-qualified link participation takes its key from a
  ratified foreign key — the only key into its hub, or the one whose column its role names
  (`component` → `ComponentID`) — instead of demanding `ROLE_<key>`. Same-named and renamed keys
  are derived, translations projected under the role column, so `hub_product` as assembly and
  component through one table stays two columns; link satellites follow per participation. A
  ratified key also repairs the `E_LINK_KEY_WRONG_COLUMN` shape instead of refusing it. Built on
  PostgreSQL (`demo/fk_links_postgres`, every link row joining the right entities); no live run.
- `E_LINK_KEY_WRONG_COLUMN`: a link participation is refused when its stage would hash the hub's
  key from a same-named column of the link's source table while that table declares its foreign
  key into this hub on a different column — `hub_person` from `BusinessEntityContact.BusinessEntityID`
  (the organisation), where the table declares `PersonID → Person`. Such a link builds and joins the
  wrong entity. Grounded runs with declared foreign keys only. Replayed on five recorded
  AdventureWorks chains it refuses exactly that link, in step 1 of three. A greenfield step has no
  checkpoint to ratify the alias, so expect that step's gate to fail unless the modeler changes the
  link. Keyless; no live run.
- Key licenses (WP40): a declared foreign key into a table of the same increment that has no hub
  yet is a `Table.Column` decision at the link checkpoint instead of a skip. Resolved after
  modelling, a ratified license — and a ratified translated or renamed link proposal — repairs the
  staging of links and satellites the modeler built from that table, never building one; link
  satellites carry per-participation translations. Built on PostgreSQL and live once
  (2026-09-15): 27 and 16 licenses, all resolved.
- Two-hop translation (WP39): a foreign key into a table that has no hub of its own, whose key is
  itself a declared foreign key (`SalesOrderHeader.SalesPersonID → SalesPerson → Employee`), is
  translated through the end table; the nearest hub always decides. Subtype feeds (WP38) also
  cover tables keyed on the subtype's key (`SalesPersonQuotaHistory`). Keyless, replayed on a
  recorded chain, built on PostgreSQL (`demo/fk_links_postgres`); no live run.
- Translated subtype feeds (WP38): a ratified same-as whose join the source schema declares
  (`SalesPerson.BusinessEntityID → Employee`, `hub_employee` keyed on `NationalIDNumber`) no
  longer prompts an own hub; the subtype table's satellites on the supertype hub are staged
  through the WP36 translation view, with `E_SAT_TRANSLATION_UNRATIFIED` and
  `E_SAT_KEY_NOT_IN_SOURCE`. Built on PostgreSQL (`demo/fk_links_postgres`) and live once
  (2026-09-15): no `hub_sales_representative`, two translated satellites on `hub_employee`.

### Added
- Every inferred staging binding carries a typed reason (WP47): `none` (nothing declares the
  relation), `ambiguous` (two or more declared relations offer the link's participations — a
  review decision), `shared` (the stage is a hub's). `PipelineFlag.reason`, part of the flag's
  identity; `flag_reasons` in eval results. A chain variant `adventureworks_incremental_cumulative`
  hands each step the catalogue of the steps before it (`chain.cumulative_schema`).
- Composite foreign keys are read per component (WP46): a component whose referenced column is
  itself one declared single-column key onward is a key into that table and licenses the same
  translations a declared single key would; components without an onward key stay a typed
  `composite_key` skip naming them. `E_SAT_KEY_NOT_IN_SOURCE` now carries a remedy naming the
  parents whose key the relation carries, and retires the satellite's shape: an unchanged copy in
  a later attempt is dropped into a `retired_orphan` decision. Built on PostgreSQL in
  `demo/fk_links_postgres` (`link_sales_order_line`, `PASS=130`).
- The eval persists each run's and each chain step's review queue (`…review-queue.md`) and its
  typed flags, issues, retirements and roled queue items (`…review.json`) beside the result JSON,
  so a paid run is re-analysable from disk.
- Composite business keys (WP45). A hub names its key columns in `business_key_columns`; the
  stage hashes the list, the hub's `src_nk` is the list, satellites and unqualified link
  participations hash the same list from their relations, and the key gates read it. The
  multi-source, role, alias and translation shapes are refused by the new gate
  `E_HUB_COMPOSITE_UNSUPPORTED` rather than staged from one column. The modeler's `A + B`
  notation is typed by the backstop `composite_key_split` when every part is declared. Built
  on PostgreSQL in `demo/fk_links_postgres` (`hub_currency_rate`, `PASS=113`).

### Fixed
- A dropped hub's payload moves to its kept twin (WP51): the retirement records the hub the remedy
  kept, and the memory re-parents the dropped hub's satellites and re-points its link participations
  there instead of orphaning them; a link the twin already takes part in is dropped. On the fifth
  chain of 2026-10-06 the kept twin had ended without a satellite and seven payloads as decisions.
- `E_LINK_KEY_WRONG_COLUMN` carries a remedy with memory against the second hub of one person (WP50):
  when the relation's declared key for the hub is a ratified key resolving to another hub and the
  modeler's hub is built from the table that key references, the remedy names the ratified hub and
  retires the second one by shape. On the fourth chain of 2026-10-06 `hub_sales_person` beside
  `hub_employee` had kept step 5 red for three attempts.
- The repair memory retires a hub by its shape — source entity and key — beside its name (WP49):
  on the third chain of 2026-10-05 the modeler re-emitted a retired duplicate under a new name on
  the last attempt and the name-keyed memory let it through. The retry payload now forbids the
  shape, and `drop_retired` drops a renamed copy with the links naming it.
- `E_SAT_ATTR_OVERLAP` carries a remedy with memory (WP48): the rule names the satellite that keeps
  the attribute (an existing one, else the first by name) and retires it on the others; a
  re-emitted copy loses it again. On the cumulative chain of 2026-10-05 one such overlap, left
  unrepaired by the loop, had made four steps red by inheritance.
- `W_HUB_NO_SAT` fired once per link for the last hub instead of once per satellite-less hub —
  WP45's link loop had captured the per-hub check (55 warnings for one hub on the paid chain of
  2026-10-04); back in the hub loop, guarded by `tests/test_validator_hub_no_sat_once.py`.
- The re-model loop no longer loses a repair it was given (WP44). A hub the `E_HUB_HK_COLLISION`
  remedy retired is refused if a later attempt re-emits it, with the links and satellites that
  named it; the construct is a `retired_reemitted` disclosure, an orphaned dependent a
  `retired_orphan` decision, and each fire is a `backstop` trace event. On 2026-09-17 step 5 had
  dropped `hub_shopping_cart_item` as told in attempt 2 and brought it back in attempt 3.

### Changed
- `eval.wp34_check`'s review clause reads `review_decisions` against 148 (the 2026-10-04 chain)
  instead of the signal count against 619, which had fallen by construction when WP43 took the
  extension inventory out of the queue; the signal count is reported beside it, unjudged, and a
  pre-WP43 result without a decision count cannot satisfy the clause. WP34 spec §11.
- The review queue tells decisions from disclosures (WP43). Every item carries a typed role: a
  *decision* needs an answer (assign, accept/discard, ratify, fix); a *disclosure* states what was
  assumed, inferred, dropped or declined. All three renderers list every decision before every
  disclosure, the status line counts both, and the WP5 aggregation now also collapses validation
  warnings of one code. The extension inventory is emitted as `I_EXISTING_EXTENDED` with the new
  severity `info` (was the warning `W_EXISTING_EXTENDED`) and is no longer a review item — read
  it in `extension-diff.md` or the report's Extension section. Eval results gain
  `review_decisions` and `review_disclosures`. On the saved 2026-09-17 chain this is 532 → 373
  items, of which 120 decisions (pre-registered from the saved counts, not re-run).
- `E_SAT_KEY_NOT_IN_SOURCE` now refuses every satellite with a declared `source_table` whose
  relation lacks its parent's key column(s), not only translated ones. Such a stage could never
  build; the refusal moves the failure from `dbt build` into the re-model loop. Expect runs that
  passed validation before to fail it now: replayed on four recorded AdventureWorks chains it
  refuses 2 to 11 satellites each.
- `eval.wp34_check`: the named-regression half of §6's invention clause is reported, not
  failing — `hub_sales_representative` is the outcome WP29's ratified same-as prompt
  prescribes ("keyed differently: model it as its OWN hub"), not an invention. Recorded as a
  correction of a pre-registered criterion (2026-09-14). WP38 is the planned
  answer to the hub itself.

### Fixed
- WP37's applier re-used the resolution of a pending relationship participation from an
  earlier modelling attempt; when the re-model loop dropped that hub, the link was built to a
  hub no longer in the model (`E_LINK_UNKNOWN_HUB`) and the next attempt re-created the hub.
  A pending participation is now resolved against each attempt's merged model
  (`Participation.resolved_by_applier`).
- The translation view's generated `schema.yml` (WP36) rendered `to: {{ ref('x') }}` — not
  valid YAML, so dbt refused to parse every project that carried a translated link. Found by the
  first `dbt build` of one (2026-09-13); now `to: ref('x')` / `to: source('a', 'b')`.
- A link with two translated participations (a WP37 relationship link such as `ProductVendor`)
  got one translation view, the last translation overwriting the first, and its stage hashed a
  natural key the view never projected. A stage now carries a list of translations, rendered as
  one view with one LEFT JOIN each (`stg_<link>_via_<a>_and_<b>`); `automatedv.yml` records
  them under `key_translation.joins`.

### Added
- The re-model feedback for `E_HUB_HK_COLLISION` now carries a `remedy` that names the hub
  to drop (`rules.hub_collision_remedy`: an inherited pair is unrepairable, an existing hub
  stays, the higher-ranked business-key candidate stays, a key that references another hub's
  entity is dropped) and the modeler is told to apply it. Keyless; replayed over the day's
  recorded attempts with `eval.replay_collision_remedy`; no live datapoint yet.
- `eval.run --resume-chain <stamp>`: a chain step now leaves its model beside its result, and
  a chain that died mid-way is continued from the first step without one instead of being
  bought again (`metrics.resumed_from` says what was reused).
- `demo/fk_links_postgres/`: the keyless, runnable capture of WP36 and WP37 — a translated link
  and a three-way relationship link built green on local PostgreSQL through the real proposer,
  applier and generator (`tests/test_demo_fk_links_postgres.py` guards it).
- Relationship-table links (WP37): a declared table with two or more single-column foreign
  keys and no hub of its own is proposed as the link among the tables it references — one
  `Table.*` decision at the checkpoint, participations pending on this increment's own tables
  are resolved after the modeler ran, translations (WP36) per participation, a
  `link_relationship_incomplete` review item where a participation cannot be resolved. The
  applier now finds a hub by the table it was built from (`source_entity`, WP10 feeds), not only
  by name, so `hub_purchase_order` built from `PurchaseOrderHeader` counts as that table's hub.
  Measured live over five chains (2026-09-13 to 15): 16, 16, 16, 17, 21 cross-domain links
  against arm A's 16. The fifth — with the brownfield parser fix, WP38 and the collision
  remedy — passed every gate and held all four clauses of WP34 §6 as originally written. The
  sixth, with WP39 and WP40, held them again at 23 links.
- Surrogate→natural-key translation for FK-derived links (WP36, ADR-0013 accepted 2026-09-12):
  a foreign key that references a surrogate while the hub is keyed on the natural key is now a
  proposal (`declared_fk_translated`) instead of a skip; a ratified one renders a translation
  model (LEFT JOIN through the referenced relation, with `not_null`/`relationships` tests) that
  the link's stage reads, a `link_translation` review item, and a gate branch. Keyless-only.
- The modeler's tool schema no longer exposes the proposer-owned `LinkHubRef` fields
  (`source_key_column`, `key_translation`), and `E_LINK_TRANSLATION_UNRATIFIED` refuses a
  translation no ratified proposal produced — added after a paid run showed the modeler filling
  the field the moment it could see it.

### Fixed
- `eval/adventureworks/extract.py` read only the first constraint of a multi-constraint
  `ALTER TABLE`; 44 of AdventureWorks' 90 foreign keys were missing from every derived schema.
  Re-derived; one pre-registered step-order edge (Person↔Sales) is now a recorded cycle.

### Measured
- Fifth normal chain (`20261006T032619166848Z`, ≈ $6.79): **the second all-green chain**, and the first
  the repair memory made green — step 2's third attempt re-emitted two retired hubs, which were
  dropped with three links and four satellites (seven orphan decisions). WP34 §6 failed only on the
  invention clause, one of the three satellite-less hubs being the kept twin whose payload went to a
  decision.
- Fourth normal chain (`20261005T234048650821Z`, ≈ $6.24): steps 1–4 green, WP34 §6 all four clauses
  held, step 5 red on `E_LINK_KEY_WRONG_COLUMN` — the modeler built `hub_sales_person` beside
  `hub_employee` and the ratified key for `Store.SalesPersonID`, resolved to `hub_employee` before
  modelling, repaired nothing on the new hub. The two-hubs-on-one-person defect from the key side;
  two deterministic answers proposed.
- Third normal chain (`20261005T160357535338Z`, ≈ $6.50): steps 1–4 green, step 5 red on a duplicate
  hub the modeler re-emitted under a new name after the remedy had retired the old one — the WP44
  memory keys hubs by name; it must key them by shape. WP47's reasons live (`ambiguous` 6 of 189),
  WP48's remedy followed in four steps with no backstop fire.
- Cumulative-catalogue chain (`adventureworks_incremental_cumulative`, `20261005T092147230544Z`,
  ≈ $9.36): three of five predictions failed — 227 calls, 193 contract owners, four red steps on an
  inherited `E_SAT_ATTR_OVERLAP` — because the pipeline reads a declared schema as this increment's
  tables (contracts, proposals, grounding) and a red step skips the mapper where links bind. The
  catalogue's binding effect stays estimated by the offline replay (154 → 21).
- Arm A (`adventureworks_full`, one pass over 68 tables, `20261004T171256542998Z`, ≈ $7.10): 134
  review decisions against arm B's 135 and 148 — the charter claim's review axis is a tie as measured;
  disclosures 21 against 218–230; cross-schema links by one rule 13 against 15; gate green. WP34 spec §12,
- Chain `20261004T140130528908Z` (2026-10-05, one repeat, ≈ $6.62): **the first all-green chain** —
  `validation_gate` 1.0 in all five steps, WP34 §6 all four clauses (22 cross-domain links), review
  353 items / 135 decisions. Three steps went to a second attempt and the modeler followed every
  remedy (two collisions dropped, the `WorkOrderRouting` satellite re-parented onto
  `hub_work_order`); the WP44 memory and the WP45 backstop were never needed.
- Chain `20261004T013339024833Z` (2026-10-04, one repeat, ≈ $6.44): WP43/44/45 live. No hash-key
  collision in any step (the modeler built the cart item as a link); the modeler filled
  `business_key_columns` for `hub_currency_rate` itself; the composite-key errors are gone;
  steps 3 and 5 red on a different class (a link satellite whose product participation has no
  declared key to translate through); WP34 §6 all four clauses held (22 cross-domain links);
  review 378 items corrected, 148 decisions.
- WP30 arm-B rerun (2026-09-12, one repeat, ~$17): 7 cross-domain links (was 2), review load 519
  (< 619), all gates green; WP34 §6 not met (7 < 8, `hub_sales_representative` returned). One
  translated link built live; three of four blocked by the applier's near-hub rule.
- `LLM_PROVIDER=anthropic|bedrock|vertex` selects the route to Claude — the data-residency
  switch from `docs/architecture/deployment-residency.md`, now wired: one client factory,
  construction-time validation naming the missing variable, optional extras `bedrock` and
  `vertex`. Keyless-only: no run has gone through Bedrock or Vertex yet (manual 5.5).
- The route is reported: `llm route:` in the run summary, an `llm_route` header event in every
  trace segment, and a `client` field on every call event naming the SDK client that carried it.

### Security
- Dependabot alerts 34–41 (`pypdf` < 6.19.0, eight high: long runtimes or large memory on crafted
  PDFs) closed by a lock-only upgrade to 6.19.0; `pyproject.toml` (`pypdf>=6.15.0`) unchanged.
- Dependabot alerts 23, 24 (`anyio`), 27–29 (`urllib3`), 30 (`PyJWT`) and 31–33 (`tornado`) closed
  by a lock-only upgrade: anyio 4.15.1, urllib3 2.8.0, PyJWT 2.15.1, tornado 6.5.10 (`uv lock
  --upgrade-package`, no change to `pyproject.toml`). Alerts 25 and 26 (`oauthlib` < 4.0.0) stay
  open: `databricks-sql-connector` caps oauthlib below 4 up to its current 4.6.0, which is why the
  Dependabot update of 2026-10-01 found no resolution (2026-10-03).

## [0.9.1] - 2026-09-12

### Changed
- The two dbt extras `demo` (dbt-core 1.9, dbt-postgres — the line verified on PostgreSQL) and
  `demo-databricks` are declared mutually exclusive (`[tool.uv] conflicts`) and resolved as
  separate forks; `demo-databricks` moves to dbt-databricks 1.12 / dbt-core 1.11, whose
  connector admits `thrift >= 0.24`. `uv sync` installs one or the other, never both.
- Versioning and release process: `pyproject.toml` is the single source of the version,
  `vault-agent --version` reports it, this changelog exists, a test pins tag/code/changelog
  agreement, and pushing a tag `X.Y.Z` builds the package and publishes the GitHub release.

### Security
- Dependabot alerts 20–22 (`thrift 0.20.0`, transitive via the Databricks adapter) closed by the
  extras split; alert 16 (`sqlparse 0.5.5`) dismissed as not reachable — the affected
  `ReindentFilter` is never instantiated on this project's call graph (2026-09-12).

### Documentation
- Corrections recorded, not rewritten: the Postgres line is live-verified many times over
  (`dbt build` green since 2026-06-23); "live" now has to say which live — a paid LLM run
  verifies modelling, a keyless `dbt build` verifies the warehouse output
  (definition of done).

## [0.9.0] - 2026-09-12

The first tagged state: a requirements document in, a reviewed, runnable AutomateDV/dbt project
out — hubs, links (including role-qualified self-referencing and transactional), standard,
multi-active and effectivity satellites, the staging layer with every hash key and hashdiff, data
contracts with dbt tests, an ADR. Ten agents as a LangGraph state machine, bounded self-correction,
a persisted human checkpoint with `resume`, source-schema grounding (ADR-0004), business↔source
mapping with ratification (ADR-0008), brownfield mode (`run --existing`), Databricks as a
selectable target platform (`--target-platform`). Full notes: the GitHub release.

Verified: both Postgres demos build green on PostgreSQL 16 without an API key; 891 keyless tests.
Open: no live Databricks build yet — that is what 1.0 waits for.

> Recorded for honesty: the tag `0.9.0` points at `6eeac6b`, whose `pyproject.toml` and
> `__version__` still said `0.1.0`. The version in code was not bumped for this release. From
> 0.9.1 on, tag and code agree, and a test and the release workflow enforce it. The tag was not
> moved — a published tag stays where it is.

## [0.1.0] - 2026-06-11

Project start.
