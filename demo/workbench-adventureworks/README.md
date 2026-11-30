# The workbench demo: AdventureWorks, five domains modelled step by step

Five finished workbench runs, one per AdventureWorks schema, each a brownfield extension of the one before,
generated on 2026-11-30 through the workbench API in one paid chain, on the generator of release 0.13.0. Browse
it without an API key:

```bash
uv sync --extra ui && (cd frontend && npm ci && npm run build)   # once
uv run vault-agent ui --root demo/workbench-adventureworks        # from any working directory
```

Do not start new runs here — use a root outside the repo for your own work.

| Run | Domain | Extends | Constructs (hubs / links / sats) | Minutes |
|---|---|---|---|---|
| `20261130T013017969730Z` | Person (greenfield) | — | 7 / 5 / 17 | 3.9 |
| `20261130T013423693596Z` | HumanResources | Person | 10 / 7 / 26 | 2.4 |
| `20261130T013655260990Z` | Production | HumanResources | 25 / 23 / 56 | 7.5 |
| `20261130T014434482866Z` | Purchasing | Production | 28 / 27 / 66 | 3.1 |
| `20261130T014749609798Z` | Sales | Purchasing | 39 / 50 / 95 | 6.4 |

**The hub keys are the business's, not the source system's** (ADR-0021). `hub_product` is keyed on
`ProductNumber`, `hub_customer` on `AccountNumber`, `hub_sales_order` on `SalesOrderNumber`, the reference hubs on
their names or codes; 14 of the 39 hubs sit on a single `…ID` column — 13 tables whose catalogue declares no
natural key, each disclosed in its run's report (`W_HUB_ON_TECHNICAL_KEY`), and `hub_culture`, whose `CultureID` is
a code.

**The last run's project builds whole on PostgreSQL: PASS=689, WARN=0, ERROR=0, SKIP=0 of 689** (452 models, 237
tests), and a second build inserts nothing (184 of 184 incremental models `INSERT 0 0`). **No hand-written view is
needed**: every stage is bound to a declared relation (149) or generated (35 zero-key stages). Of the 32 hubs that
are fed by one table and keyed on one of its own columns, 31 hold exactly the source's distinct keys;
`hub_culture` holds 7 of 8 — the invariant culture's code is six blanks, and a blank key is treated as missing.

**A key inferred from the data.** `WorkOrderRouting` carries a `ProductID` and declares no foreign key to
`Product`, so nothing could tell the generator where the routing's product comes from. The production schema input
of this demo went through `infer keys` first (its header says so; 19 unique and 2 foreign keys inferred from the
data, each marked as an inference). At the production run's resolution checkpoint the two inferred foreign keys were
proposed, declined by default; `WorkOrderRouting.ProductID → Product` was allowed, the other left declined. The link
that reads the routing, `link_work_order_product_location`, is bound to `WorkOrderRouting` and reaches the
product's number and the location's name through one translation view with two joins: 67 131 rows, the table's
own, every product key a row of `hub_product`. The demo shipped until 2026-11-30 needed a hand view here.

**Every link's keys are tested against their hubs.** `models/raw_vault/link_keys.yml` holds one dbt
`relationships` test per link participation — 115 for the 50 links — of severity `warn`: a link key that is no row
of its hub joins nothing, and the build says so. All 115 pass. That test is why this demo was regenerated: on the
demo of 2026-11-15 it finds `link_product_subcategory_category` with 4 rows for 37 subcategories — both hubs are
keyed on their table's `Name`, and the stage hashed the subcategory from the category's translated name. Here
`link_product_subcategory_product_category` holds 37 rows, and its (subcategory, category) pairs are the source's.

**The bill of materials** is still the case to look at. `link_product_assembly_component` takes `hub_product` twice
— the assembly and its component — and `hub_unit_measure`, from a table that carries two product ids and no product
number. Its stage reads one translation view with two joins through `Product`: 2 484 link rows, the distinct
(assembly, component, unit) of the table's 2 679 rows; 97 of them have no assembly (a top-level component) and sit
on the hub's zero key. Its detail satellite is multi-active on `StartDate`: the validator refused the first draft,
whose key did not cover the table's unique key, and the modeler followed the remedy (`E_SAT_GRAIN_NOT_UNIQUE`; read
from the run's traces, which are not shipped).

**What else to look at.** The Model perspective by subject area, with zoom, full screen, print and SVG per diagram.
In the run records' history (`run.json`, CLI equivalents) the checkpoint decisions: the first, fourth and fifth run
paused on contested hub keys (five tables — a technical primary key against a declared natural key the requirements
did not name first) and took the natural key by the bulk answer. In `models/staging/` 49 translation views
(`stg_<construct>_via_<relation>`): a referencing table carries the product's id, the hub is keyed on its number,
and the view joins the number in through the foreign key — visible SQL, not a hidden mapping. Employee, vendor,
sales person and store are subtypes of `hub_business_entity`, no hubs of their own. Nine multi-active and three
effectivity satellites; links whose participant may be missing carry zero keys (`null_columns` in 60 staging
models).

**Not in this demo.** The Business Vault constructs — point-in-time tables, bridges — and delivery tracking are
opt-in and were left off, as in the demo before; manual chapter 9 describes them. One chain is one shape: another
run of the same inputs may cut the routing or the bill of materials differently.

**Building it yourself** needs the AdventureWorks tables in PostgreSQL under the schemas the generated
`sources.yml` names (`"Person"`, `"HumanResources"`, …) with `load_datetime` and `record_source` added. Microsoft's
CSVs are MIT-licensed; `uv run python -m eval.adventureworks.load_postgres --url postgresql://… ` fetches and
loads them (68 tables, 759 239 rows). Then
`uv run dbt deps|build --project-dir demo/workbench-adventureworks/adventureworks/runs/20261130T014749609798Z`.

**How the checkpoints were answered.** By rule, by the script that drove the chain, not by a person: the bulk
answer at the resolution checkpoint (every declared link proposal and key licence taken, contested keys left to the
declared natural key, a same-as claim left unresolved, an inferred key declined except the one named above); at
sign-off every contract owner `John Doe <john.doe@acme.com>`, no binding, accept.

**What was changed for publishing.** Local paths were made repo-relative, and the connection named in the inferred
schema's header was reduced to the database's name. Not shipped: checkpoint databases and LLM traces
(`.vault-agent/` except `state.json`), `dbt_packages/`, `target/`, logs. The event stream is per session, so a demo
run shows no events; finished runs have no open checkpoint. The demos of earlier dates are in the git history.
