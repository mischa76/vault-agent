"""C94 (b) — a blank link participant is a missing one. AutomateDV 0.11.4's standardisation
(`NULLIF(UPPER(TRIM(CAST(col AS VARCHAR))), '')`) hashes a blank key like a NULL, but its
`null_columns` replaces a NULL only (`IFNULL(col, '-2')`): a blank participant's hub key was NULL
and the link, which loads no row with a NULL key, dropped the row a NULL participant keeps on the
zero key. The stage now derives each zero-keyed participant of a character type as
`NULLIF(TRIM(CAST(col AS text)), '')` — AutomateDV derives before it nulls — so a blank lands on
the zero key too. An integer participant cannot be blank and is left as it was.

Fixture: C93's subcategory–category link, both hubs keyed on their `Name`, the category's through
a translation view. Keyless."""
from __future__ import annotations

from vault_agent.agents.staging_generator import (
    StagingResult,
    _blank_keys_missing,
    build_staging,
)
from vault_agent.bindings import satellite_grain_gap, stage_key_needs
from vault_agent.rules.dv2_rules import character_type
from vault_agent.rules.platforms import platform_profile
from vault_agent.state import DVModel, SourceTable


def _cols(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"name": name, "type": type_} for name, type_ in pairs]


CATEGORY = SourceTable(table="ProductCategory", schema="Production", columns=_cols(
    ("ProductCategoryID", "int"), ("Name", "nvarchar(50)"), ("ModifiedDate", "datetime")))
SUBCATEGORY = SourceTable(
    table="ProductSubcategory", schema="Production",
    columns=_cols(("ProductSubcategoryID", "int"), ("ProductCategoryID", "int"),
                  ("Name", "nvarchar(50)"), ("ModifiedDate", "datetime")),
    foreign_keys=[{"columns": ["ProductCategoryID"], "references_table": "ProductCategory",
                   "references_columns": ["ProductCategoryID"],
                   "references_schema": "Production"}],
    primary_key=["ProductSubcategoryID"], unique_keys=[["Name"]],
)
TRANSLATION = {"referencing_column": "ProductCategoryID", "through_table": "ProductCategory",
               "through_schema": "Production", "surrogate_column": "ProductCategoryID",
               "natural_key_column": "NAME"}
LINK = "link_product_subcategory_product_category"
STAGE = "stg_product_subcategory_product_category"
SAT_STAGE = "stg_product_subcategory_product_category_details"
APART = "NAME_VIA_PRODUCTCATEGORY"
BLANK = "NULLIF(TRIM(CAST({} AS text)), '')"


def _model(*, category_key: str = "Name", translated: bool = True) -> DVModel:
    far: dict[str, object] = {"hub": "hub_product_category"}
    if translated:
        far["key_translation"] = {**TRANSLATION, "natural_key_column": category_key.upper()}
    return DVModel.model_validate({
        "hubs": [
            {"name": "hub_product_subcategory", "business_key": "Name",
             "source_entity": "ProductSubcategory", "description": "s"},
            {"name": "hub_product_category", "business_key": category_key,
             "source_entity": "ProductCategory", "description": "c"},
        ],
        "links": [{"name": LINK, "description": "a subcategory belongs to a category",
                   "connected_hubs": [{"hub": "hub_product_subcategory"}, far]}],
        "satellites": [
            {"name": "sat_product_subcategory_product_category_details", "parent": LINK,
             "attributes": ["ModifiedDate"], "source_table": "ProductSubcategory",
             "description": "when",
             "participation_translations": {"hub_product_category": far.get(
                 "key_translation", TRANSLATION)}},
        ],
    })


def _build(model: DVModel) -> StagingResult:
    return build_staging(
        model, [CATEGORY, SUBCATEGORY],
        source_overrides={"PRODUCT_SUBCATEGORY_PRODUCT_CATEGORY": "ProductSubcategory"},
        target_platform="postgres",
    )


def test_the_rule_names_the_character_types() -> None:
    for declared in ("nvarchar(50)", "nchar(6)", "varchar", "text", "character varying(8)",
                     "bpchar", "string"):
        assert character_type(declared), declared
    for declared in ("int", "bigint", "smallint", "date", "uuid", ""):
        assert not character_type(declared), declared


def test_a_character_participant_is_made_null_when_blank_before_the_zero_key() -> None:
    result = _build(_model())
    meta = result.metadata[STAGE]
    assert meta["derived_columns"]["NAME"] == BLANK.format("NAME")
    assert meta["null_columns"] == {"optional": ["NAME", APART]}
    # The hashes still name the stage columns: AutomateDV derives, then nulls, then hashes.
    assert meta["hashed_columns"]["PRODUCTSUBCATEGORY_HK"] == "NAME"


def test_a_translated_participant_is_wrapped_in_the_column_the_view_projects() -> None:
    meta = _build(_model()).metadata[STAGE]
    assert meta["derived_columns"][APART] == BLANK.format(APART)
    assert meta["expression_reads"][APART] == [APART]


def test_the_rendered_stage_derives_before_null_columns_and_says_why() -> None:
    sql = _build(_model()).models[STAGE]
    derived = sql.split("derived_columns:")[1].split("null_columns:")[0]
    # YAML single-quoted: the empty string's two quotes are doubled.
    assert "  NAME: 'NULLIF(TRIM(CAST(NAME AS text)), '''')'" in derived
    assert "derived_columns=metadata_dict['derived_columns']" in sql
    assert "A blank participant is a missing one (C94)" in sql


def test_an_integer_participant_is_left_as_it_was() -> None:
    """The category keyed on its id, not translated: the participant is an int — never blank."""
    meta = _build(_model(category_key="ProductCategoryID", translated=False)).metadata[STAGE]
    assert "PRODUCTCATEGORYID" in meta["null_columns"]["optional"]
    assert "PRODUCTCATEGORYID" not in (meta.get("derived_columns") or {})
    assert meta["derived_columns"]["NAME"] == BLANK.format("NAME")


def test_the_column_gate_reads_the_relation_column_not_the_expression() -> None:
    """WP130's reading: the stage's keys need relation columns; an expression's text is none."""
    meta = _build(_model()).metadata[STAGE]
    needs = stage_key_needs(meta)
    assert "NAME" in needs and APART in needs
    assert not any("NULLIF" in column for column in needs), needs


def test_the_grain_gate_maps_a_wrapped_key_back_to_its_column() -> None:
    """The link satellite's key covers `Name`, a declared unique key: no gap. Read as the
    expression's text, the wrapped column covered nothing and the gate would refuse a sound
    satellite (E_SAT_GRAIN_NOT_UNIQUE)."""
    result = _build(_model())
    stage = result.metadata[SAT_STAGE]
    assert stage["derived_columns"]["NAME"] == BLANK.format("NAME")
    sat_meta = {"src_pk": "LINK_PRODUCT_SUBCATEGORY_PRODUCT_CATEGORY_HK",
                "source_model": SAT_STAGE}
    assert satellite_grain_gap(sat_meta, stage, SUBCATEGORY) is None


def test_an_alias_is_wrapped_around_its_source_and_a_reserved_column_is_left() -> None:
    profile = platform_profile("postgres")
    derived, reads = _blank_keys_missing(
        {"PERSON_ID": "PERSONID", "GROUP_": {"source_column": '"group"', "escape": True}},
        ["PERSON_ID", "GROUP_", "CODE"], profile,
    )
    assert derived["PERSON_ID"] == BLANK.format("PERSONID")
    assert derived["CODE"] == BLANK.format("CODE")
    assert derived["GROUP_"] == {"source_column": '"group"', "escape": True}
    assert reads == {"PERSON_ID": ["PERSONID"], "CODE": ["CODE"]}


def test_pin_no_blank_columns_leave_the_derived_columns_as_they_were() -> None:
    profile = platform_profile("postgres")
    derived = {"A": "B"}
    assert _blank_keys_missing(derived, [], profile) == (derived, {})
    assert _blank_keys_missing(derived, None, profile)[0] is derived
