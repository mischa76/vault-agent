# Generated Data Vault project (vault-agent)

A runnable dbt project: `models/staging/` computes the hash keys / hashdiffs via
AutomateDV's `stage` macro, `models/raw_vault/` holds the generated hubs, links, and
satellites. Review `review-queue.md` and `contracts/` before agreeing the model.

## Provide the raw inputs

Each staging model reads one raw relation by name — provide it either as a dbt seed
(`seeds/<name>.csv`, headers exactly as listed) or as a table/view in the target schema:

- `raw_customer` → feeds `stg_customer` (expected columns: NATIONAL_CUSTOMER_ID, CUSTOMER_NAME, DATE_OF_BIRTH, LOAD_DATETIME, RECORD_SOURCE)
- `raw_account` → feeds `stg_account` (expected columns: ACCOUNT_NUMBER, BALANCE, STATUS, LOAD_DATETIME, RECORD_SOURCE)
- `raw_account_customer` → feeds `stg_account_customer` (expected columns: ACCOUNT_NUMBER, NATIONAL_CUSTOMER_ID, EFFECTIVE_FROM, EFFECTIVE_TO, LOAD_DATETIME, RECORD_SOURCE)

Every raw relation must also carry `LOAD_DATETIME` and `RECORD_SOURCE`.

## Run it

1. Define a `vault_project` profile in `profiles.yml` (any AutomateDV-supported warehouse).
2. `dbt deps`
3. `dbt seed` (if using seeds), then `dbt build`.

## Effectivity satellites: load in load order

AutomateDV's effectivity satellite closes a relationship when its driving key's partner
changes, judged against the rows already loaded — it assumes batches arrive **in load
order**. Loaded out of order (a later snapshot before an earlier one), a driving key can end
up with two open relationships and a record whose end precedes its start, without an error.
`tests/<satellite>__one_open_per_driving_key.sql` and `tests/<satellite>__end_after_start.sql`
fail `dbt build` when that happened; rebuild the satellite with `--full-refresh` and load the
batches in order.

## Link keys against their hubs

`models/raw_vault/link_keys.yml` holds one dbt `relationships` test per link participation: every
hub key a link carries must be a row of its hub. A missing participant passes — it sits on the
hub's zero key, which the hub holds. A test that finds rows means the link joins nothing
there: a stage bound to a column of another meaning (an alias onto an id where the hub is
keyed on a number), or a source row that arrived before its hub's. The severity is `warn`:
`dbt build` goes on and reports `WARN` with the number of rows — read it, a green build with
a warning here is a vault with links that lead nowhere.

## Blank keys

AutomateDV trims every key before it hashes it and treats what is left empty as no key: a
business key of blanks hashes like a NULL, and a hub, link or satellite loads no row without its
key. A hub's own blank key is therefore not in the hub, nor are that source row's satellite rows —
a blank key counts as a missing one, the vault invents no value for it. A link participant that
is missing — NULL, or blank in a text column — is set to its hub's zero key (`-2`) before hashing,
where the stage declares `null_columns`, so the link row stays; the stage keeps the original in
`<COLUMN>_ORIGINAL`, which is NULL for a blank participant as well.
