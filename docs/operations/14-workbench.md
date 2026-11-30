# 14 The workbench (WP66 backend, WP67 frontend)

The pipeline as a local web application (ADR-0014, WP65): a FastAPI backend over the CLI's
internals (WP66) and a single-page frontend over that API (WP67). The backend never
re-implements the CLI: a run started here is the same run the CLI
starts, pauses at the same checkpoint, and every action the API takes is recorded as the CLI
invocation it is equivalent to (`run.json`, `cli_equivalents`).

## 14.1 Starting it

```bash
uv sync --extra dev --extra demo --extra ui   # fastapi + uvicorn
(cd frontend && npm ci && npm run build)      # the bundle, once (needs Node 22; see 14.4)
uv run vault-agent ui --root ~/vault-agent-workbench --port 8765
```

Binds to `127.0.0.1` only — and has no option to change that (ADR-0015; pinned by
`tests/test_wp92_relocatable_root.py`). On a machine without a browser — a container, a server — reach
it through an SSH tunnel from the workstation: `ssh -L 8765:127.0.0.1:8765 <host>` and open
`http://127.0.0.1:8765/` locally. The tunnel is authenticated by SSH and open to one person, and the
server still has no listener on the network. VS Code's Remote-SSH forwards the port by itself when the
server starts. `--root` is the folder holding the projects; it is created. Keep it
**outside the repository**: a run holds the requirements, contracts and models of whoever started it,
and `workbench/` is git-ignored since 2026-10-22 (C14) because earlier runs had been committed. The
shipped demo is the exception — `--root demo/workbench-adventureworks`, from any working directory
(since WP92 a run is located by its place under the root, not by the path `run.json` recorded). Open
`http://127.0.0.1:8765/` — without a built bundle the page says so and names the build command;
the API (`/docs`) works either way.

## 14.2 Projects are folders

`<root>/<id>/project.json`, `inputs/` (the requirements document, the declared schema, an
optional profiling file), `runs/<stamp>/` — each run's output directory, exactly what
`vault-agent run --out` writes, plus `run.json`. A schema file is validated on upload with the
house loader; a malformed one is refused with the loader's message before any model is called.

| Endpoint | Does |
|---|---|
| `GET /api/projects` · `POST /api/projects {name}` · `GET /api/projects/{id}` | the store |
| `POST /api/projects/{id}/files {kind, name, content}` | `requirements` (.md/.txt/.pdf), `schema` or `profiling` (.yml/.yaml/.json). An input a run of the project has read is not replaced (C50, 2026-11-27): another text under its name is a 409 whose body carries, beside `detail`, `in_use` — `name`, `readers` (the runs) and `free_name` (the next numbered name neither listed, nor on disk, nor named by a run: `schema_2.yml`); the same text changes nothing and answers with the entry on record; a schema the loader refuses is a 400 first. The source routes below (`source-schema`, `profile`, `infer-keys`) apply the rule by the name alone, before the database is read |
| `POST /api/projects/{id}/runs {requirements, schema?, existing_run?, profiling?, target_platform?, pit?, bridges?, as_of_start?, as_of_end?, as_of_grain?, track_deliveries?}` `?wait=true` | start a run (brownfield when `existing_run` names an earlier run of the project; C59: `track_deliveries` asks for delivery tracking, 9.8 — left out, the project's setting decides, then the choice of the run being extended; WP91: `pit` with both bounds asks for point-in-time tables, 9.7 — 422 without them; WP115: `bridges`, a list of paths, the CLI's repeatable `--bridge`, the same bounds); 409 while another run is active |
| `GET /api/runs/{id}` | `run.json`: status `running / paused / finished / failed / crashed / interrupted / discarded`, thread, inputs, `cli_equivalents`; a run recorded as `paused` is compared with its folder first (C82, 14.5), as are the paused runs in `GET /api/projects/{id}`; `answering` — `{since, pid, host, by}` while another process is at work on the run, a terminal's `resume` (`by: terminal`) or another workbench (`by: workbench`), else `null` (C85, C87, 14.5): read from the run folder on every read, never stored. While it is set, `GET` and `POST …/checkpoint`, `POST …/continue` and `DELETE` answer 409 with `detail` and the same `answering` |
| `POST /api/runs/{id}/cancel` · `POST /api/runs/{id}/continue` `?wait=true` | WP69: stop the running task (the thread stays, status `interrupted`), and continue an interrupted or crashed run at its latest checkpoint — `vault-agent resume --out <run>`; `discard` through the checkpoint endpoint drops it |
| `GET /api/runs/{id}/events?after=N` | the run's trace lines from line N (the JSONL the CLI writes) and the status |
| `GET /api/runs/{id}/checkpoint` | `phase` — `resolution` (before the modeler: `links` — proposed links, relationship tables and key licenses with key, kind, target, note, evidence and — WP140 — `provenance` (`declared` \| `inferred`: the bulk answer declines an inferred one); `resolutions` — pending entity resolutions with claim and evidence and — WP142 — `proposed` (an existing hub, or `same_as_candidate`) and `same_as`; `hubs` — WP142: the hubs of the vault being extended, the only constructs a resolution answer may name; `keys` — WP125: every contested hub key with its table, the default the bulk answer takes, the primary key, the declared natural keys and the evidence; `answers`) or `signoff` (the review queue, decisions first, `blocked`, `unresolved` — the unresolved mapping concepts keyed in two or more source tables, with `mappings_command`, the command that ratifies the run's `mappings.review.yml` (null when there is none) — and `bindings` — WP82: every stage no rule could bind, with the relation it reads, why, the relation the rule tried, and the columns a binding must carry; and `bridges` — WP115: every proposed bridge path with its requirement ids and evidence, declined unless answered, and `role_change` — the note where the path enters a hub by one role and leaves it by another, else `null` (C92); since WP144 each with `group` (the decision it belongs to: `first_link+second_link@shared_hub`), `links` and `hub` — the decision is per group, the answer per path) — WP71 |
| `POST /api/runs/{id}/checkpoint {accept, discard, resolutions: {concept: answer}, owners: {asset: "Name <email>"}, links: {"Table.Column": true\|false}, bindings: {stage: {relation, columns: {STAGE_COLUMN: column}}}, mappings: {concept: "TABLE.COLUMN"}, mapping_sources, bridges: {"<path>": true\|false}, keys: {"<Table>": {columns: [...], reason}}}` `?wait=true` | the decision — through `_build_decision` and `_resume_pipeline`, or `_discard_pending`; `links` is `--link` / `--no-link` (WP71); `bridges` is `--bridge` / `--no-bridge` (WP115); `run.json` records which pause it answered (`checkpoints`) |
| `GET /api/runs/{id}/artefacts` · `GET /api/runs/{id}/artefacts/{path}` | the output directory (never `.vault-agent/`, never outside it) |
| `GET /api/runs/{id}/model` | the model as JSON, its Mermaid flowchart, and the **input** schema as a Mermaid `erDiagram` with foreign keys |
| `GET /api/runs/{id}/report` | the WP11 report |
| `GET /api/projects/{id}/settings` · `PUT /api/projects/{id}/settings {target_platform?, primary_model?, heavy_model?, anthropic_base_url?, naming?, track_deliveries?}` | WP113 (C3, 2026-10-31): `settings.json` per project — the platform a run takes unless its start names one, the two model ids and an Anthropic-compatible base URL it takes always; the answer carries `settings` (stored), `effective` (over the environment) and `environment` (the route, the models, `anthropic_api_key_set` as a boolean — never the key, which stays in `.env`). Blanks clear a field; a platform outside the known ones or a URL without `http`/`https` is a 422. A run records `llm` in `run.json`, and its CLI equivalent carries `--primary-model`/`--heavy-model`/`--anthropic-base-url`. WP114: `naming` (the seven fields of the naming profile) too — a run writes it as `<out>/naming-profile.yml` and its equivalent carries `--naming-profile`; an extension keeps its vault's |
| `DELETE /api/projects/{id}/files/{name}` | WP112 (C2, 2026-10-31): removes an input no run has read — a run's record and CLI equivalent name the files it read, so those are kept (409 naming the runs) |
| `DELETE /api/runs/{id}` | WP112: removes a run at rest whole (outputs, checkpoint, trace) and the server forgets it; a running run is cancelled first, a paused one decided or discarded first, a run another run extends (`existing_run`, any project) is kept while referenced — each a 409 that says why |
| `DELETE /api/projects/{id}` | WP112: removes the project folder with its inputs and runs once none of its runs is running or paused and no other project's run extends one of them (409 otherwise); answers how many runs and files went |
| `GET /api/source` · `GET /api/source/tables?schema=…` | WP119 (C46, 2026-11-07): the source database the workbench's own `VAULT_AGENT_SOURCE_URL` names — `state` (`unset` / `ok` / `driver_missing` / `unreachable`, never a 5xx), the URL with its password hidden, the dialect, the catalogue's schemas, `detail` for the last two states; and the `(schema, table)` pairs of the named schemas. No request carries a URL and no answer a password (ADR-0015: secrets stay in `.env`) |
| `POST /api/projects/{id}/source-schema {schemas, views?, name?}` · `POST /api/projects/{id}/profile {schemas, tables?, checks?, sample?, examples?, name?, reads_rows}` | WP119: `vault-agent source-schema` and `vault-agent profile` through one core with the commands (`produce_source_schema`, `produce_profiling`) — the same arguments write the byte-identical file, stored as a `schema` or `profiling` input (default names `source_schema.yml`, `profiling.yml`) through the upload's path, the loader validating a schema as an upload is validated; the input records `command`, the command that writes the same file (without `--url`: it takes the same variable). `profile` reads rows and is refused (422) without `reads_rows: true`; its answer names every column the database refused (`refused`). Variable unset 409, driver missing or connection refused 502, a schema, table or check the catalogue lacks 422 naming what it holds |
| `POST /api/projects/{id}/infer-keys {schema, name?, candidates?, reads_rows}` | WP140 (C74): `vault-agent infer-keys` over a schema input of the project (`schema`), through one core with the command (`produce_inferred_keys`) — the byte-identical file, stored as a `schema` input under `name` (default: onto the input itself), the input recording the command that writes it. Reads rows and is refused (422) without `reads_rows: true`; the answer carries `summary` (`tables`, `tables_read`, `unique`, `foreign`) and `refused` — every column or table the database refused or does not hold. `candidates` is `name` (default) or `type`. Variable unset 409, driver missing or connection refused 502, a project or input that does not exist 404, an input that is no schema 422 |

The Project perspective's *Source* section (WP119, above Inputs) shows the connection or how to set it, offers the
catalogue's schemas, reads the catalogue, and — folded out, because it reads rows — makes a profile from a table choice,
the checks as toggles (`examples` marked as the one that writes values) and the sample size, after a confirmation that
says what is read; the answer's command is shown under the file it wrote. Since WP140 a third fold, *infer keys*
(6.1): a choice among the project's schema inputs (the one added last first), the file name (the input itself unless
changed), a confirmation that rows are read; the answer says how many tables were read, how many keys inferred and
what the database refused, and the file becomes the run form's schema. A large profile takes as long as the command:
the request is synchronous, without progress or cancel. Each of the two files is named in a field beside its button,
by default after the chosen schemas (`production_source_schema.yml`, `production_profiling.yml`; two schemas
`sales_person_…`), so the steps of a chain keep their own inputs; a typed name is kept when the choice changes. A file
of the same name is replaced — unless a run has read it (C50): then nothing is read or written, the section says
which run read it and puts the API's free name into the name field, and the next press writes there. Inferring keys
onto an input a run has read (the fold's default name) goes the same way; its confirmation is asked before the
refusal, so it is asked twice. An attached file of such a name is kept by the page and offered under the free name
(„attach as …", or „leave it"). A file written into `inputs/` by a command in the terminal is outside the rule: the
store sees only what goes through the API.
The Project perspective's *Settings* section edits these (the start form's platform follows the stored default)
and shows the route and whether the API key is set. The section's *naming profile* folds out the seven technical names (WP114). *track deliveries* pins delivery
tracking for the project's runs (C59, 9.8): checked, every run gets `--track-deliveries`; unchecked, a run tracks only
when it extends a run that did.
Deleting asks first in the frontend (a `delete` button per input, per run at rest and for the project) and shows the
API's reason where a rule refuses. Run ids are `<project>:<stamp>`; a project id is what its name slugs to (`[a-z0-9-]+`), a stamp the start's UTC stamp, and the store answers 404 to any other shape before a path is built (WP118, C43: `%2E%2E` reaches a route as `..`). A paused run's state is read from its checkpoint, a finished
run's from `.vault-agent/state.json` (written when it finishes, beside the trace — the same
sensitivity, never published), so a restarted server serves both. One active run per process:
the checkpointer and `pending.json` are single-slot per directory. A second start answers 409.

**Two pauses in a grounded run (WP71).** With a declared schema the pipeline pauses first at
the resolution checkpoint, before the modeler — key licenses from declared foreign keys, link
proposals, entity resolutions — and again at sign-off. The CLI tells them apart with
`_paused_at_resolution` and its interactive loop answers both; the API's `phase` is that
predicate, and a decision at the resolution phase carries `links` and `resolutions`, never
owners (they are applied at sign-off). Everything left as proposed is ratified by `accept`, as
`--accept` does. The frontend opens the next phase when the run pauses again.

**Cancel, interrupt, continue (WP69).** Cancelling a running run stops its task and leaves the
thread's latest checkpoint in place, exactly as a crash does: `pending.json` gets the CLI's
`crashed` phase with the error `cancelled from the workbench`, the status becomes
`interrupted`, and `continue` re-executes the node that was running — the same
`vault-agent resume --out <run>` the terminal would run, recorded as such. When the server
itself dies mid-run, the next start reconciles: a `run.json` left at `running` with a thread and
a checkpoint database becomes `interrupted` (continuable), one without becomes `failed`. The run
folder is read first (C88, 2026-11-28): a terminal's `resume` may have taken the run up while no
server ran, and a run it finalised — no pending pointer, the final state beside the trace — is
`finished` (with a `terminal` entry), not a thread to continue; before, such a run was shown as
`interrupted` and its *Continue* failed. A run the terminal only brought to a checkpoint is still
called `interrupted`; *Continue* brings it to that checkpoint. The pointer written for an
interrupted run keeps the models the run was started with. Run one server per root — two on the
same root would reconcile each other's runs.

## 14.3 What it does not do

Decide anything the agents or the human decide; call a model from the API process (the run
does); serve beyond localhost; render model text — the JSON is raw, the Mermaid sources and the
report escape as the report always has. Cancellation, parallel runs and the frontend (WP67)
were not in the first phase; WP67 and WP68 brought the first two, WP69 cancellation and
restart robustness. Parallel runs remain out.

## 14.4 The frontend (WP67)

`frontend/` is a Vite + React + TypeScript + Tailwind application; `npm run build` writes it to
`src/vault_agent/ui/static/`, which is gitignored and shipped in the wheel as a build artifact
(the release workflow builds it). For development, `npm run dev` serves it on Vite's port with
`/api` proxied to a running `vault-agent ui`. Its own checks: `npm run check` (TypeScript),
`npm test` (Vitest — the trace derivations, the router, the review grouping); CI runs them in a
separate Node job, the Python suite stays Node-free.
The Python side of the workbench has a coverage floor since WP111 (2026-10-31): CI runs the
suite with `--cov=vault_agent.ui`, and `[tool.coverage.report] fail_under` in `pyproject.toml`
fails the job when the package's lines drop under it — every action that hands a path to the
disk or a subprocess, every error branch and every console command is tested through the API.
A local `uv run pytest` is unchanged.

**The build is a snapshot, and nothing tells you it is stale.** `npm ci` and `npm run build`
run once and exit; no Node process stays behind — the only server is `vault-agent ui`
(uvicorn), which serves the API and the built files from `static/`. After a `git pull` that
touches `frontend/`, the server keeps serving the old bundle without a hint: the page simply
looks like before. Rebuild, then reload:

```bash
(cd frontend && npm run build)     # npm ci again only if package-lock.json changed
```

`npm run dev` (Vite on its own port, `/api` proxied to the running server) is for working on
the frontend itself, not for using it.

The layout: a navigation pane (projects → runs), a workspace with **perspectives**, and a right
pane with the syslog-style event stream and, below it, the console (14.6). The footer
is the status line: run state, elapsed, calls, tokens.
With a run open the tab bar holds all six perspectives. „Project" shows the project with the run still open
(C83, 2026-11-27: the tab had done nothing) — its address is `/p/<project>/r/<run>/v/project`, the status
line and the other tabs stay, and the run is not read again on the way back; a run's address that names no
perspective opens on Run. The project's entry in the navigation pane closes the run, as before. Deleting the
open run from the project's history closes it too. **The start form keeps its choices** (C83, 2026-11-28):
the requirements document, the schema, the profile, the run to extend and the Business Vault fields are
kept per project in the browser tab's session storage, so the form shows the last choice when the
perspective is shown again — behind the tab of an open run, after a reload, by the project's entry in the
navigation pane. Until then it was built anew each time with the first requirements document and the
first schema. A remembered file or run the project no longer lists is no choice; a new tab starts fresh;
deleting the project forgets its choices. The target platform is not kept there — it follows the project's
settings. The confirmation before a start (C55) still lists what the run will read.

| Perspective | Shows | Acts |
|---|---|---|
| Project | name, inputs, run history | create, attach `.md`/`.txt` requirements and `.yml`/`.json` schemas (a PDF goes through the CLI), start a run — greenfield or extending a finished run of the project. The start asks once (C55): „Run the generator" lists what the run will read (requirements, schema or none, profiling, the run it extends, the platform) and „Start the run" calls the models; a line names a schema or profile whose file name fits another requirements document of the project better than the selected one — a hint, the start is not refused |
| Run | the graph's nodes as a status strip **derived from the trace** (dashed nodes make no model calls and are inferred), tokens and calls, the run's `cli_equivalents` | open the checkpoint; cancel a running run; continue or discard an interrupted or crashed one (WP69) |
| Review | at the resolution phase: the proposed links, relationship tables and key licenses, each a pair of named answers side by side (WP142: `Build`/`Allow` first and chosen, `Decline` beside it — no checkbox whose word is its state); inferred keys in a section of their own, `Decline` chosen — declined unless allowed, as `--accept` declines them (WP140); the entity resolutions with a list in words (WP142: „Keep the proposal — is `<hub>`" preselected, „New hub", „Leave unresolved", the vault's other hubs by name; what is sent is the CLI's `--resolve` value), and the contested hub keys (WP126) — a selection per table whose default is the declared natural key, the technical primary key only with a reason, which blocks the button until it is given (a composite key is answered in the terminal); at sign-off: decisions first with an owner input per contract (on the item's `asset`), the business keys found in several source tables with their evidence and the command that ratifies a `sources:` list in `mappings.review.yml` (7.6; the page has no field for a list), a `reads` field for one source on every unresolved mapping (the CLI's `--map`), disclosures folded ; proposed bridges one card per link pair (WP144): `Decline` | `Build`, and for a pair with several paths the path to build | ratify and build the model; accept, record without accepting, discard — the same `POST …/checkpoint` the CLI flags reach |
| Model | the output model and the input `erDiagram`, the inventory, a construct's definition; since WP80 the model **by subject area** (14.8) | select a construct; choose the whole model or one area; zoom, fit, full screen (WP88); **print** and **save SVG** per diagram (WP143: the tile's own picture — the area when one is chosen — drawn again light, with text labels; print puts it on a sheet of its own with the title and the run and opens the browser's print dialog, whose PDF is the export; a wide model is scaled to the sheet, the SVG scales without loss) |
| Artefacts | the output directory as a tree; text files in place, the report in a sandboxed iframe | open raw |
| Log | every trace line, filterable by kind, tool and text | — |

What it does not know: anything the API does not say. Node order and tool names come from
`GET /api/graph`; there is no price table in the bundle (tokens, not money); model text is
rendered as text, Mermaid runs under `securityLevel: 'strict'` as the report does.

**The buttons follow one rule** (WP141, C45; `BUTTON_KINDS` in `frontend/src/components/ui.tsx` owns it, every
button carries its kind as `data-kind`):

| kind | look | for |
|---|---|---|
| `primary` | filled accent | the one step that moves the project forward — at most one per perspective: run the generator, open the checkpoint, ratify or accept, continue |
| `add` | accent outline | adds something and destroys nothing: attach a file, read the catalogue, make a profile, infer keys, save settings, record without accepting, parse, create a project |
| `danger` | red outline | destroys or abandons, at every size: delete a project, a file or a run; discard; cancel |
| `ghost` | grey outline | navigation and toggles |

A new control takes the kind its action has, not the one that looks right beside its neighbours. The error
colour (`--color-bad`) is a red of its own hue, 24° from the accent, so that `danger` does not read as the accent.

## 14.5 Replaying a workbench run from the terminal

Every action is recorded in `run.json` as the CLI invocation it is equivalent to and shown in
the Run perspective — a run driven from the browser reads, for example:

```
vault-agent run <root>/<project>/inputs/requirements.md --out <root>/<project>/runs/<stamp>
vault-agent resume --out <root>/<project>/runs/<stamp> --owner 'customer=Jane Doe <jane@example.com>' --accept
```

**The other direction: a workbench run answered in the terminal (C82).** A run paused in the workbench can
be answered with `vault-agent resume --out <root>/<project>/runs/<stamp> …` — the Review page itself points
there for a composite hub key and for a key in several source tables. The workbench follows: every read of
a run recorded as `paused` — or as `crashed` or `interrupted`, which `resume` continues or discards — asks
the run folder first.

| The run folder says | The workbench records |
|---|---|
| the pending pointer is gone, the final state lies beside the trace (`.vault-agent/state.json`) | `finished`, at the time the state was written |
| the pending pointer is gone, no final state | `discarded` |
| the pending pointer is in the crashed phase | `crashed` with the pointer's error — continue or discard as after the workbench's own crash |
| the pending pointer is still paused | `paused`; the checkpoint shown is read again when the checkpoint database has changed |
| the pending pointer carries the mark of a process at work (`answering`) and that process lives | the record stays as it is; the run is shown as being worked on — in a terminal, or by another workbench — and takes no decision (below) |
| the pending pointer is paused and carries the mark of a process that has ended | `interrupted` — the `resume` was stopped at work; continue or discard, here or in the terminal |
| the record says `crashed` or `interrupted` and the pending pointer waits at a checkpoint | `paused` — the run was continued in the terminal and stopped at the checkpoint; the workbench answers it |

`run.json` gains a `terminal` entry (`noticed`, `status`) and the Run perspective says so. **The terminal's
command is recorded by `resume` itself** (2026-11-27): in a folder that holds a workbench's `run.json` it
adds the line it is about to run to `cli_equivalents`, to `terminal_commands` (`at`, `command` — which lines
of the list came from a terminal) and, for a checkpoint's answer, to `checkpoints` — after its flags were
checked, before the run goes on. Flags are written as given, a file option as an absolute path; answers
typed at the prompt are written as the flags that say the same, once they are confirmed; `--discard` and
the continue of a crashed run are recorded too (a continue the workbench already listed is not listed
twice). The list therefore replays the run again. A command the CLI refuses, and a prompt left without an
answer, record nothing; a `run.json` that cannot be read is left as it is and the run goes on. A run
answered by an earlier version has the `terminal` entry without the command, and the Run perspective says
that the list ends before it. The record is written by two processes without a lock between them: both
replace the file in one step, and `resume` writes before it changes anything the workbench reacts to.
A page left open asks again when its window gets the focus back; a decision sent from a page that has not
asked is refused (`400`, „… is finished, not paused") and the page then shows the run as it is. `resume`
keeps the final state only in a folder that holds a `run.json` — a plain CLI run is unchanged.

**While the terminal works (C85, 2026-11-28).** Between the answer and the next checkpoint the modeler runs
— minutes on a real landscape — and the thread's state is half-way: the decision applied, the model not
built. For that time `resume` marks the pending pointer (`answering`: `since`, `pid`, `host`, `by`), from just
before the pipeline runs until the outputs of the next pause are written; the end and a crash leave a
pointer without the mark, a failure before the pipeline ran takes it off again. The workbench reads the
mark on every read of the run: `GET /api/runs/{id}` carries it as `answering`, the Run and the Review
perspective say „a terminal's `vault-agent resume` is at work on this run since … (process … on …)" in
place of the checkpoint and its buttons, and the page asks the run folder again every few seconds until
the mark is gone — then it reads the checkpoint the terminal reached, or shows the run finished. A decision,
a discard, a continue or a delete sent meanwhile is refused with `409` (`detail`, `answering`); before the
mark existed, an answer given there started a second pass of the modeler over the same thread and was
itself lost. A page that has not asked since the terminal started still shows the old checkpoint: its
button is refused, and the page then shows who is at work.

**A `resume` stopped at work** — Ctrl-C, a closed terminal, a kill — leaves its mark behind. A mark whose
process has ended is how the workbench tells: the run becomes `interrupted` („the terminal's resume …
ended before the run reached its next checkpoint"), continuable or discardable from the Run perspective as
the workbench's own interrupted run is, and a `vault-agent resume` in a terminal takes it up as before.
Whether a process has ended can be asked only of the machine the workbench runs on (and not on Windows): a
mark from another machine counts for as long as it stands, and so does one whose process number the system
has meanwhile given to another process — the time in the mark is shown for that case. The way out of such
a mark, which nobody stands behind and nobody can be asked about: remove the `answering` entry from
`<run>/.vault-agent/pending.json`.

**Both sides read the mark (C87, 2026-11-28).** The workbench marks the pointer for its own work as well
(`by: workbench`): from the moment the record says `running` for an answer or a continue until the outputs
of the next pause are written; the end and a crash leave a pointer without it, and so does the page's
*Cancel* — a cancelled answer is an `interrupted` run, as a cancelled run is. And `resume` reads the mark
before it touches the thread:

| `resume` finds | It does |
|---|---|
| a mark whose process lives, or cannot be asked | nothing: exit 1, „The workbench is at work on the run …" or „Another `vault-agent resume` is at work on the run …" with the process, the machine and the time, and the way out above. `--discard` is refused too. Neither the pointer nor the record is changed |
| a mark on a paused pointer whose process has ended | says so („Continuing the run …: … that was answering it … ended before the run reached its next checkpoint"), continues the thread to its next checkpoint and reports that one. **An answer given with the command is not applied**, and the command says so: the thread no longer waits at the checkpoint the answer was written for. The record lists a continue. In a terminal without decision flags the checkpoint reached is then asked at the prompt |
| no mark | what it did before |

The prompt reads the mark once more when its answer is confirmed — it may have waited for minutes. Before
this, a `resume` sent while the workbench's modeler worked was taken, ran the modeler a second time in its
own process, and its answer was lost; two terminals on one run did the same. What the mark does not cover:
two commands started in the same instant both find no mark (it is read, then written, without a lock), and
a prompt that waited while another process answered *and finished* gives its answer to the checkpoint the
run is at now. A process that ended between its mark and its first step cannot be told from one that ended
later: the rule is the same, the run pauses where it waited, and the answer is given again.

## 14.6 The console (WP68)

The right pane's console explains a run from its state — deterministically, with no model
call, and it never runs or decides anything. It answers for a paused run and for a finished
run of this server session (a finished run's state is not reloaded after a restart; the
artefacts are). Commands, also listed by `help`:

| Command | Answers |
|---|---|
| `status` | run status, modeler attempts, validation result, model counts, what the checkpoint holds |
| `items [decisions\|disclosures]` | the review queue, numbered — the numbers are positions in the queue |
| `explain <n>` · `explain <asset>` · `explain <CODE>` · `explain <flag_kind>` | what an item means (kind and role, WP43), how to answer it and the CLI flag that does; a gate's meaning and whether it fired here, with the remedy; a flag kind's meaning and where it was raised |
| `why <construct>` | every issue (code, message, remedy, what it retires), flag (kind, reason), review item and retirement that concerns a hub, link or satellite, with the attempt count |
| `show <construct>` | the construct as the model carries it — key, source entity, feeds, satellites and links of a hub; participations and driving key of a link; parent, type and attributes of a satellite — and its concerns |
| `gates` · `gate <CODE>` | the validator's catalogue (`rules/catalogue.py`, every code the validator emits) and which gates fired in this run |
| `flags` | the typed flags of this run by kind |
| `steering [id]` | the prompt steering the modeler was given — id, backstop, origin (WP16's registry, `active_modeling_rules()`) |
| `cli` | the CLI commands the run is equivalent to so far |
| `what if accept` · `what if discard` · `what if owner <asset>=<Name <email>>` · `what if resolve <concept>=<answer>` | the `vault-agent resume …` command that action would be, with the option's own help text — **nothing runs**; the Review tab performs it |

Free text that names a construct, a gate code, a flag kind or an item's asset is routed to the
matching command; anything else answers with the help. Answers carry jumps to the perspective
where the thing is (open Review, open Model). The catalogue's one-liners are the product's
short answer; chapter 8 remains the manual with the history behind each gate. The transcript
lives in the page for the session; it is not an artefact of the run.

## 14.7 Does the project resolve, does it parse (WP78)

The Run perspective's **Project** section answers, for a run that has written its dbt project,
what the eval harness measures as `project_self_contained` — without a warehouse and without a
model call:

- **Staging models** — how many `stg_*` views the project holds.
- **Resolves** — the stages whose relation dbt cannot resolve (`unresolved_stage_refs`, WP74): a
  `source()` whose block or table `sources.yml` does not declare, or a bare name that is not
  another model. One is enough to make `dbt parse` refuse the whole project; since WP76 and WP77
  a grounded project has none.
- **To provide** — the stages whose binding is inferred (`source_binding: inferred` in
  `metadata/automatedv.yml`): declared under the `inferred` source block, so the project parses,
  but a build fails on exactly these until a human provides a table or view of that name in the
  target schema or maps the relation at the checkpoint. They are the `source_binding` and
  `binding_rejected` items of the review, seen from the build's side.
- **dbt** — whether `dbt-core` and an adapter (`dbt-postgres` from the `demo` extra, or
  `dbt-databricks` from `demo-databricks`) are installed in the workbench's own environment.
- **dbt parse** — on request: `dbt deps` (when `dbt_packages/` is absent) and `dbt parse` in the
  run's output directory with a throwaway profile whose connection values are placeholders —
  `dbt parse` opens no connection. The result (status, adapter, seconds, the error lines, the log
  under `.vault-agent/dbt-parse.log`) is persisted in `run.json` and the command joins the CLI
  equivalents. `GET /api/runs/{id}/project` and `POST /api/runs/{id}/parse` are the endpoints.

Nothing here gates or changes a run. A `dbt build` with a real profile is deliberately not part of
the workbench (14.3): the build belongs to your CI, the workbench shows what it will meet.

## 14.8 The model by subject area (WP80)

One diagram of a whole AdventureWorks vault — 185 constructs and eleven feed cylinders on the
twenty-first chain's fifth step — is a picture nobody reads. The Model perspective therefore
offers, above the output diagram, a strip of **subject areas**: „whole model“ and one button per
area with its member count, the increment's area marked. Choosing an area swaps the diagram for
the area's and narrows the inventory to its members.

**What an area is.** The schema of the relation a construct's stage reads: a hub's bound
relation, a link's, a satellite's own `source_table` or its parent's, a multi-source hub's feeds
(it is a member of every area one of its feeds lives in — `hub_business_entity` belongs to
Person, HumanResources, Purchasing and Sales). The model carries no subject-area field; the
partition is read from the generated project's staging metadata (`metadata/automatedv.yml`,
`source_model` and `source_binding` per stage — what the project reads, including the mapper's
re-bind) and the catalogue's schemas (WP74), or recomputed with the generator's own binding
pass before a project exists. Two bracketed areas are special: **`(no schema)`** gathers the
relations declared without a schema (the seed world has one area, the whole model, and the
strip is not shown), **`(unbound)`** gathers the constructs whose stage is inferred — exactly
the stages the Project section lists under „to provide“ (14.7), as a diagram with the hubs they
would connect.

**Neighbours.** An area's diagram shows its members and, dashed, the hubs and links of other
areas its links participate in or its satellites hang on — the node only, no feeds, no
satellites, no edges of its own. Without them a link to a hub of another area would lose its
edge, which is what made a DBeaver ER diagram of one schema look like isolated tables
(2026-10-18). The inventory tags a neighbour.

**What it is not.** Not a model statement, not a flag, not a gate: changing a binding at the
checkpoint is the only thing that moves a construct between areas. The report keeps the
whole-model graph. `GET /api/runs/{id}/model` carries the areas as `areas` (`name`, `increment`,
`hubs`, `links`, `satellites`, `neighbours`, `mermaid`); `src/vault_agent/subject_areas.py` is
the rule, `build_model_mermaid(model, members=…, neighbours=…)` the scoped renderer.
