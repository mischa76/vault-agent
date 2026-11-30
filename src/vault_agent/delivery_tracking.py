"""Delivery tracking (C59, ADR-0022): which load delivered which key.

A satellite stores a row when the payload changes, so a key its source no longer delivers reads as
current for ever. With ``run --track-deliveries`` every rendered satellite that has a hashdiff gets
a tracking table on AutomateDV's ``xts`` macro — one row per key and load that delivered it — and
every hub or link with a tracked satellite a „last seen" view in our own SQL (the pattern of the
point-in-time tables, ADR-0016).

Read in the installed package (AutomateDV 0.11.4, ``macros/tables/snowflake/xts.sql``):
``xts(src_pk, src_satellite, src_extra_columns, src_ldts, src_source, source_model)`` takes the
satellite's NAME from a column of the stage, so the stage carries one constant column per tracked
satellite (:func:`stage_constants`, applied by the staging pass).

Deterministic, no prompt. The plan is made from the raw vault's own metadata — the one place a
satellite's stage, key and hashdiff are decided — and kept in that metadata under
``delivery_tracking``; :func:`settle_delivery_tracking` renders from there, so the generator, the
source mapper's re-bind and the sign-off's Business Vault rebuild agree by construction.
"""
from __future__ import annotations

from typing import Any

from vault_agent.rules.naming import NamingProfile
from vault_agent.rules.platforms import PlatformProfile, platform_profile
from vault_agent.state import DVModel, FlagKind, PipelineFlag, VaultAgentState

METADATA_KEY = "delivery_tracking"
TABLE_PREFIX = "xts_"
VIEW_PREFIX = "last_seen_"
AGENT = "code_generator"
DISCLOSED_NAMES = 6  # names a disclosure spells out before it counts the rest

README_SECTION = """
## Delivery tracking

This project was generated with `--track-deliveries` (ADR-0022). For every satellite that has
a hashdiff, `models/raw_vault/xts_<satellite>.sql` is AutomateDV's extended tracking satellite:
one row per key and load that delivered it. `models/business_vault/last_seen_<hub or link>.sql`
reads them: per key and satellite the first and the last load that delivered it, the number of
such loads, the satellite's latest load, and — where the key is missing from that latest load —
the first load that came without it (`NOT_DELIVERED_SINCE`).

What it can and cannot say:

- A key missing from a load is a **deleted** key only where the source delivers in full. A
  source that delivers changes leaves most keys out of most loads; the view says „not delivered
  since", never „deleted".
- Loads are counted by their load date. It must be the delivery's stamp, the same for every row
  of one delivery; a source stamped row by row yields as many loads as stamps.
- Build each delivery in one `dbt build`. The tracking table matches on hashdiff, load date and
  satellite name: a key that arrives in a later build under a load date and a payload the table
  already holds for another key is not recorded.
- A hub or link without a standard or multi-active satellite is not tracked; an effectivity
  satellite carries no hashdiff. The tables grow by one row per key, satellite and load, and
  nothing prunes them.
"""


def _parent_keys(raw_metadata: dict[str, Any]) -> dict[str, str]:
    """Hub or link name -> its hash-key column, from the rendered raw vault."""
    keys: dict[str, str] = {}
    for layer in ("hubs", "links"):
        for name, meta in (raw_metadata.get(layer) or {}).items():
            keys[name] = str(meta["src_pk"])
    return keys


def _rendered_satellites(model: DVModel, raw_metadata: dict[str, Any]) -> dict[str, str]:
    """Rendered satellite model -> the model satellite it came from: its own name, or a
    per-source name on a multi-source hub (WP10, ``<satellite>_<source>``). A rendered name that
    is itself a satellite's name is that satellite; otherwise the longest satellite name it
    extends — `sat_a_b` is never read as a per-source model of `sat_a` when `sat_a_b` exists."""
    names = sorted((sat.name for sat in model.satellites), key=len, reverse=True)
    exact = set(names)
    owner: dict[str, str] = {}
    for rendered in raw_metadata.get("satellites") or {}:
        if rendered in exact:
            owner[rendered] = rendered
            continue
        for name in names:
            if rendered.startswith(name + "_"):
                owner[rendered] = name
                break
    return owner


def plan_delivery_tracking(
    model: DVModel, raw_metadata: dict[str, Any], naming: NamingProfile,
    profile: PlatformProfile,
) -> tuple[dict[str, dict[str, Any]], list[PipelineFlag]]:
    """The tracking tables this model gets, keyed by model name, and the gaps: one table per
    rendered satellite that has a hashdiff and hangs off a rendered hub or link. A name over the
    platform's identifier limit, or one a raw-vault model already has, is flagged and left out —
    a truncated or shared name is another model than every reference to it."""
    from vault_agent.agents.code_generator import _base_name, _to_column

    parent_keys = _parent_keys(raw_metadata)
    parent_of = {sat.name: sat.parent for sat in model.satellites}
    taken = {
        name for layer in ("hubs", "links", "satellites")
        for name in (raw_metadata.get(layer) or {})
    }
    tables: dict[str, dict[str, Any]] = {}
    flags: list[PipelineFlag] = []
    satellites = raw_metadata.get("satellites") or {}
    for rendered, satellite in _rendered_satellites(model, raw_metadata).items():
        meta = satellites[rendered]
        parent = parent_of[satellite]
        if "src_hashdiff" not in meta or parent not in parent_keys:
            continue  # an effectivity satellite; a parent the generator could not render
        if meta.get("src_pk") != parent_keys[parent] or not isinstance(meta["source_model"], str):
            continue
        name = TABLE_PREFIX + _base_name(rendered)
        if len(name) > profile.max_identifier_length:
            flags.append(PipelineFlag(
                agent=AGENT,
                message=(
                    f"tracking table {name!r} for {rendered} is {len(name)} characters long; "
                    f"{profile.name} identifiers end at {profile.max_identifier_length}, so it is "
                    f"not generated — the satellite needs a shorter name to be tracked"
                ),
                kind=FlagKind.GENERATION_GAP,
                asset=name,
            ))
            continue
        if name in taken or name in tables:
            flags.append(PipelineFlag(
                agent=AGENT,
                message=(
                    f"tracking table {name!r} for {rendered} would share its name with another "
                    f"model of this vault; it is not generated"
                ),
                kind=FlagKind.GENERATION_GAP,
                asset=name,
            ))
            continue
        tables[name] = {
            "satellite": rendered,
            "parent": parent,
            "source_model": meta["source_model"],
            "src_pk": str(meta["src_pk"]),
            "src_hashdiff": str(meta["src_hashdiff"]),
            "name_column": naming.satellite_name_column(_to_column(_base_name(rendered))),
            "src_ldts": str(meta["src_ldts"]),
            "src_source": str(meta["src_source"]),
        }
    return tables, flags


def stage_constants(raw_metadata: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Stage model -> {column: constant}: the satellite-name column each planned tracking table
    reads. Empty when the run does not track deliveries — the staging pass is then untouched."""
    tracking = raw_metadata.get(METADATA_KEY) or {}
    constants: dict[str, dict[str, str]] = {}
    for table in (tracking.get("tables") or {}).values():
        constants.setdefault(table["source_model"], {})[table["name_column"]] = table["satellite"]
    return constants


def render_tracking_table(table: dict[str, Any]) -> str:
    """One ``automate_dv.xts`` model, in the shape of the other raw-vault models (the
    ``source_model`` line is what `unresolved_raw_vault_refs` reads)."""
    from vault_agent.agents.code_generator import _set_block

    satellite = (
        '{"SATELLITE": {"sat_name": {"SATELLITE_NAME": "' + table["name_column"] + '"}, '
        '"hashdiff": {"HASHDIFF": "' + table["src_hashdiff"] + '"}}}'
    )
    return (
        "{{ config(materialized='incremental') }}\n"
        f"-- Generated by vault-agent (ADR-0022): which load delivered which key of "
        f"{table['parent']},\n"
        f"-- by the rows {table['satellite']} was offered — one row per key and load.\n\n"
        + _set_block(
            [
                ("source_model", f'"{table["source_model"]}"'),
                ("src_pk", f'"{table["src_pk"]}"'),
                ("src_satellite", satellite),
                ("src_ldts", f'"{table["src_ldts"]}"'),
                ("src_source", f'"{table["src_source"]}"'),
            ]
        )
        + "\n{{ automate_dv.xts(src_pk=src_pk, src_satellite=src_satellite, src_ldts=src_ldts,\n"
        + "                   src_source=src_source, source_model=source_model) }}\n"
    )


def render_last_seen(
    parent: str, src_pk: str, src_ldts: str, tables: list[str], naming: NamingProfile
) -> str:
    """The view over a hub's or link's tracking tables. Plain joins and aggregates only — no
    correlated subquery — so it reads the same on every platform AutomateDV builds on."""
    f = naming.fold
    sat, first, last = f("SATELLITE_NAME"), f("FIRST_SEEN"), f("LAST_SEEN")
    loads, latest, since = f("LOADS_SEEN"), f("LATEST_LOAD"), f("NOT_DELIVERED_SINCE")
    selects = "\n    union all\n".join(
        f"    select {src_pk}, {sat}, {src_ldts} from {{{{ ref('{table}') }}}}" for table in tables
    )
    return "\n".join([
        "{{ config(materialized='view') }}",
        f"-- Generated by vault-agent (ADR-0022): when each key of {parent} was last delivered.",
        "-- One row per key and satellite: the first and the last load that delivered the key,",
        "-- how many loads did, the satellite's latest load, and — where the key is missing from",
        f"-- that load — the first load that came without it ({since}). A missing key is",
        "-- not a deleted key unless the source delivers in full; loads are counted by load date,",
        "-- which must be the delivery's stamp.",
        "with deliveries as (",
        selects,
        "),",
        "loads as (",
        f"    select distinct {sat}, {src_ldts} from deliveries",
        "),",
        "latest as (",
        f"    select {sat}, max({src_ldts}) as {latest} from loads group by {sat}",
        "),",
        "seen as (",
        f"    select {src_pk}, {sat}, min({src_ldts}) as {first}, max({src_ldts}) as {last},",
        f"           count(distinct {src_ldts}) as {loads}",
        f"    from deliveries group by {src_pk}, {sat}",
        "),",
        "missed as (",
        f"    select s.{src_pk}, s.{sat}, min(l.{src_ldts}) as {since}",
        "    from seen s",
        f"    join loads l on l.{sat} = s.{sat} and l.{src_ldts} > s.{last}",
        f"    group by s.{src_pk}, s.{sat}",
        ")",
        f"select s.{src_pk}, s.{sat}, s.{first}, s.{last}, s.{loads}, t.{latest}, m.{since}",
        "from seen s",
        f"join latest t on t.{sat} = s.{sat}",
        f"left join missed m on m.{src_pk} = s.{src_pk} and m.{sat} = s.{sat}",
        f"-- {VIEW_PREFIX}{parent}",
        "",
    ])


def _named(names: list[str]) -> str:
    """A list a reviewer can read: the first few names, the rest counted — the whole list is in
    the metadata. A whole landscape's tracking tables in one sentence is not a disclosure."""
    if len(names) <= DISCLOSED_NAMES:
        return ", ".join(names)
    return (
        ", ".join(names[:DISCLOSED_NAMES])
        + f" and {len(names) - DISCLOSED_NAMES} more"
    )


def _disclosure(
    model: DVModel, tables: dict[str, dict[str, Any]], views: dict[str, dict[str, Any]]
) -> PipelineFlag:
    tracked_parents = {table["parent"] for table in tables.values()}
    parents = [hub.name for hub in model.hubs] + [link.name for link in model.links]
    untracked = [name for name in parents if name not in tracked_parents]
    message = (
        f"delivery tracking generated (ADR-0022): {len(tables)} tracking table(s)"
        + (f" — {_named(sorted(tables))} —" if tables else "")
        + f" and {len(views)} last-seen view(s), listed in metadata/automatedv.yml under "
        f"`{METADATA_KEY}`. A key missing from a load is a deleted key "
        "only where the source delivers in full, and the load date must be the delivery's "
        "stamp; the views say „not delivered since\", never „deleted\""
    )
    if untracked:
        message += (
            f"; {len(untracked)} hub(s) and link(s) are not tracked, having no standard or "
            "multi-active satellite to track through: " + _named(untracked)
        )
    return PipelineFlag(agent=AGENT, message=message, kind=FlagKind.DELIVERIES_TRACKED)


def settle_delivery_tracking(state: VaultAgentState) -> None:
    """Bring the tracking tables, the views, the metadata and the flags in line with the staging
    that now exists. A planned table stands when its stage carries its name column as the
    constant; where the staging pass could not add it — the bound relation already has a column
    of that name, which the constant would replace — the table is dropped and the gap flagged.
    Idempotent; a no-op on a run that does not track deliveries."""
    metadata = state.artifacts.automatedv_yaml
    tracking = metadata.get(METADATA_KEY)
    if not isinstance(tracking, dict):
        return
    staging = metadata.get("staging") or {}
    profile = platform_profile(state.target_platform)
    kept: dict[str, dict[str, Any]] = {}
    gaps: list[PipelineFlag] = []
    for name, table in (tracking.get("tables") or {}).items():
        derived = (staging.get(table["source_model"]) or {}).get("derived_columns") or {}
        if derived.get(table["name_column"]) == "!" + table["satellite"]:
            kept[name] = table
            continue
        state.artifacts.dbt_models.pop(name, None)
        gaps.append(PipelineFlag(
            agent=AGENT,
            message=(
                f"tracking table {name!r} for {table['satellite']} is not generated: its stage "
                f"{table['source_model']} cannot carry the satellite's name as column "
                f"{table['name_column']} — the relation it reads already has a column of that "
                f"name, which the constant would replace"
            ),
            kind=FlagKind.GENERATION_GAP,
            asset=name,
        ))
    by_parent: dict[str, list[str]] = {}
    for name, table in kept.items():
        by_parent.setdefault(table["parent"], []).append(name)
    previous = set(tracking.get("views") or {})
    views: dict[str, dict[str, Any]] = {}
    rendered: dict[str, str] = {}
    for parent, names in by_parent.items():
        view = VIEW_PREFIX + parent
        if len(view) > profile.max_identifier_length:
            gaps.append(PipelineFlag(
                agent=AGENT,
                message=(
                    f"last-seen view {view!r} is {len(view)} characters long; {profile.name} "
                    f"identifiers end at {profile.max_identifier_length}, so it is not generated "
                    f"— the tracking table(s) {', '.join(names)} hold the same rows"
                ),
                kind=FlagKind.GENERATION_GAP,
                asset=view,
            ))
            continue
        first = kept[names[0]]
        views[view] = {"parent": parent, "src_pk": first["src_pk"], "tables": list(names)}
        rendered[view] = render_last_seen(
            parent, first["src_pk"], first["src_ldts"], names, state.naming
        )
    tracking["tables"] = kept
    tracking["views"] = views
    for name, table in kept.items():
        state.artifacts.dbt_models[name] = render_tracking_table(table)
    business = {
        name: sql for name, sql in state.artifacts.business_vault_models.items()
        if name not in previous
    }
    business.update(rendered)
    state.artifacts.business_vault_models = business
    ours = {g.asset for g in gaps} | {VIEW_PREFIX + p for p in by_parent}
    state.flags = [
        f for f in state.flags
        if f.kind != FlagKind.DELIVERIES_TRACKED
        and not (f.kind == FlagKind.GENERATION_GAP and f.agent == AGENT and f.asset in ours)
    ] + gaps + [_disclosure(state.dv_model, kept, views)]
