"""C93 — a translated key named like the relation's own HUB KEY. `ProductSubcategory` is keyed on
its `Name` and references `ProductCategory`, keyed on its `Name` too (ADR-0021's natural keys).
The link's stage reads `ProductSubcategory`: the subcategory's key is the relation's own `Name`,
the category's key arrives through a translation. The spec held one string, `NAME`, for both;
WP89's pass, which projects a translated key apart from a same-named column of the relation,
renamed „every hash key taken over it" — the subcategory's too. Built, the link held 4 rows for
37 subcategories, each with its category's key in both places (every chain since 2026-11-15).

The translated key is projected apart BEFORE anything is recorded over it, as WP100 does for two
translations. Committed red before the change; the last test is a pin. Keyless."""
from __future__ import annotations

import re

from vault_agent.agents.staging_generator import StagingResult, build_staging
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
)
TRANSLATION = {"referencing_column": "ProductCategoryID", "through_table": "ProductCategory",
               "through_schema": "Production", "surrogate_column": "ProductCategoryID",
               "natural_key_column": "NAME"}
LINK = "link_product_subcategory_product_category"
STAGE = "stg_product_subcategory_product_category"
VIEW = STAGE + "_via_productcategory"
APART = "NAME_VIA_PRODUCTCATEGORY"


def _model(*, translated_first: bool = False, satellite: bool = False,
           subcategory_key: str = "Name") -> DVModel:
    own = {"hub": "hub_product_subcategory"}
    far = {"hub": "hub_product_category", "key_translation": TRANSLATION}
    return DVModel.model_validate({
        "hubs": [
            {"name": "hub_product_subcategory", "business_key": subcategory_key,
             "source_entity": "ProductSubcategory", "description": "s"},
            {"name": "hub_product_category", "business_key": "Name",
             "source_entity": "ProductCategory", "description": "c"},
        ],
        "links": [{"name": LINK, "description": "a subcategory belongs to a category",
                   "connected_hubs": [far, own] if translated_first else [own, far]}],
        "satellites": [
            {"name": "sat_product_subcategory_product_category_details", "parent": LINK,
             "attributes": ["ModifiedDate"], "source_table": "ProductSubcategory",
             "description": "when",
             "participation_translations": {"hub_product_category": TRANSLATION}},
        ] if satellite else [],
    })


def _build(model: DVModel) -> StagingResult:
    return build_staging(
        model, [CATEGORY, SUBCATEGORY],
        source_overrides={"PRODUCT_SUBCATEGORY_PRODUCT_CATEGORY": "ProductSubcategory"},
        target_platform="postgres",
    )


def _aliases(view_sql: str) -> list[str]:
    [projection] = re.findall(r"^select t\.\*, (.*)$", view_sql, flags=re.MULTILINE)
    return [part.split(" as ")[1] for part in projection.split(", ")]


def test_each_hub_is_hashed_from_its_own_column() -> None:
    result = _build(_model())
    hashed = result.metadata[STAGE]["hashed_columns"]
    assert hashed["PRODUCTSUBCATEGORY_HK"] == "NAME", hashed
    assert hashed["PRODUCTCATEGORY_HK"] == APART, hashed
    assert hashed["LINK_PRODUCT_SUBCATEGORY_PRODUCT_CATEGORY_HK"] == ["NAME", APART]


def test_the_order_of_the_participations_does_not_matter() -> None:
    hashed = _build(_model(translated_first=True)).metadata[STAGE]["hashed_columns"]
    assert hashed["PRODUCTSUBCATEGORY_HK"] == "NAME" and hashed["PRODUCTCATEGORY_HK"] == APART
    assert hashed["LINK_PRODUCT_SUBCATEGORY_PRODUCT_CATEGORY_HK"] == [APART, "NAME"]


def test_the_view_projects_the_translated_key_apart_and_the_metadata_says_so() -> None:
    result = _build(_model())
    assert _aliases(result.models[VIEW]) == [APART]
    [join] = result.metadata[STAGE]["key_translation"]["joins"]
    assert join["projects"] == APART


def test_each_participant_is_zero_keyed_over_its_own_column() -> None:
    """The null groups follow their keys: a missing category is told on the translated column,
    a missing subcategory name on the relation's own — two columns, two hubs."""
    result = _build(_model())
    stage = result.models[STAGE]
    optional = stage.split("null_columns:")[1].split("hashed_columns:")[0]
    assert f"- '{APART}'" in optional and "- 'NAME'" in optional
    assert set(result.zero_key_hubs) == {"hub_product_subcategory", "hub_product_category"}


def test_the_link_satellites_stage_follows() -> None:
    result = _build(_model(satellite=True))
    sat_stage = "stg_product_subcategory_product_category_details"
    hashed = result.metadata[sat_stage]["hashed_columns"]
    assert hashed["LINK_PRODUCT_SUBCATEGORY_PRODUCT_CATEGORY_HK"] == ["NAME", APART], hashed


def test_pin_a_translated_key_named_like_no_own_key_is_projected_as_before() -> None:
    """The subcategory keyed on its id: the relation's own `Name` is payload, and WP89's pass
    alone moves the translated key apart — the hub's key is untouched either way."""
    result = _build(_model(subcategory_key="ProductSubcategoryID"))
    hashed = result.metadata[STAGE]["hashed_columns"]
    assert hashed["PRODUCTSUBCATEGORY_HK"] == "PRODUCTSUBCATEGORYID"
    assert hashed["PRODUCTCATEGORY_HK"] == APART
    assert _aliases(result.models[VIEW]) == [APART]
