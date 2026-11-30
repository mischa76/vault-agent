---
type: adr
status: keyless-only
updated: 2026-11-29
---

# ADR-0022: Delivery tracking — which load delivered which key, on AutomateDV's `xts`

**Status:** Accepted (2026-11-29, Mischa Eismann — option A as presented: a tracking table per satellite on
AutomateDV's macro, a „last seen" view of our own, a switch that is off by default, and a disclosure that a
missing key is a deleted key only where the source delivers in full)
**Date:** 2026-11-29
**Decision makers:** Mischa Eismann

## Context

Candidate C59 (2026-11-09): the generated vault cannot tell that a key has disappeared from its source. A
satellite stores a row when the payload changes; a key the source no longer delivers simply gets no new row, and
its last version reads as current for ever. Nothing in the vault says when a customer, a product or an order was
last delivered. In continuous operation every full or snapshot delivery can drop keys, and a mart built on the
vault reports them as live.

Data Vault 2.0 answers this with a record tracking satellite: one row per key and load that delivered it
(Linstedt/Olschimke, *Building a Scalable Data Warehouse with Data Vault 2.0*, record tracking satellites). The
generated vault is AutomateDV's (ADR-0003); what vault-agent renders itself is limited to the Business Vault
constructs of ADR-0016.

Read in the installed package (AutomateDV 0.11.4, `macros/tables/snowflake/xts.sql`): the `xts` macro builds an
extended tracking satellite — per stage and satellite the parent key, the satellite's hashdiff, the satellite's
name, the load date and the record source, inserting in an incremental build what the table does not hold,
matched on hashdiff, load date and satellite name. Built on PostgreSQL on a stage as vault-agent generates it,
with one constant column added to the stage (2026-11-28): one row per key and load, a key absent from two of
four full deliveries has rows for the other two, a repeated build inserts nothing.

## Decision

**A — a tracking table per satellite on AutomateDV's `xts`, and a „last seen" view per hub or link in our own
SQL; off unless asked for.**

1. **The switch.** `run --track-deliveries` (in the workbench: a project setting). Off by default, so every
   output is what it was. An extension adopts the choice of the vault it extends unless the run says otherwise.
2. **The tracking table.** For every rendered satellite that has a hashdiff — a standard or a multi-active
   satellite, per source on a multi-source hub — one model `xts_<satellite base>` in `models/raw_vault/`,
   rendered with `automate_dv.xts` from the satellite's own stage, parent key, hashdiff, load date and record
   source. The stage gets one derived constant column per such satellite, holding the satellite's name, because
   the macro reads the name from the stage.
3. **The view.** For every hub or link with at least one tracked satellite, one view
   `last_seen_<hub or link>` in `models/business_vault/`: per key and satellite the first and the last load that
   delivered it, the number of such loads, the satellite's latest load, and — where the key is absent from that
   latest load — the first load that came without it. Plain SQL over the tracking tables, the pattern of the
   point-in-time tables.
4. **The disclosure.** One per run at sign-off: what is tracked, what is not, and that a key missing from a
   load is a deleted key only where the source delivers in full. The generator is not told which sources do,
   and does not guess: the view says „not delivered since", never „deleted".

## Alternatives considered

- **B — an effectivity satellite on hub membership for full-delivery sources**, end-dating a key absent from a
  full load. It states a deletion, which needs to know which sources deliver in full — a new input for every
  source — and a load that knows it sees the whole table. More than the vault can know today.
- **C — a delete flag passed through where the source carries one.** Right for change-data-capture sources and
  no answer for a snapshot delivery; a column of the source is payload already and needs no generator change.
- **D — a disclosure only**, that deletes are not tracked. Honest and free; it leaves the mart with no way to
  find out.
- **A tracking table in our own SQL.** Not needed: AutomateDV has the macro, and the rule that the raw vault is
  AutomateDV's holds for it.
- **One tracking table per hub over all its satellites.** The macro selects every listed satellite from every
  listed stage; a hub's satellites read different stages, so one table per satellite is the shape that fits it.

## Consequences

- No exception to the stack rule for the tracking table. The view is SQL of our own in the Business Vault,
  under ADR-0016's exception, extended by this record to one more read-only construct.
- **What is tracked is what has a satellite.** A hub or link without a standard or multi-active satellite has no
  hashdiff to give the macro and gets neither table nor view; an effectivity satellite carries none either.
  The disclosure names them.
- **The load date must be the delivery's.** The view counts loads by distinct load dates. A source stamped row
  by row, not per delivery, yields as many „loads" as stamps, and „not delivered since" means nothing there.
- **A delivery built in two parts can miss a key.** The macro's incremental match does not include the parent
  key: a key that arrives in a later build under a load date and a hashdiff the table already holds for another
  key is not recorded. Within one build every key of a delivery is. Recorded as a limit (manual 9).
- A tracking table grows by one row per key, satellite and load — on a daily full delivery, the size of the
  satellite's key set per day. Nothing prunes it.
- Turning the switch off on a later step removes the models from the project; the tables stay in the warehouse
  as they are (an extension adds and never migrates).
- Not decided here: telling the generator which sources deliver in full, and stating deletions on that
  ground (alternative B stays open).

## References

- Candidate C59 (2026-11-09).
- ADR-0003 (AutomateDV), ADR-0007 (automation scope per layer), ADR-0016 (Business Vault in our own SQL).
- AutomateDV 0.11.4, `macros/tables/snowflake/xts.sql` (`xts`, `default__xts`).
