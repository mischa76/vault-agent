-- Generated AutomateDV staging model for the raw-vault constructs on 'sales_order_line_product_special_offer'.
-- Computes the hash keys / hashdiffs the raw-vault models reference and passes
-- the source columns through (source binding: declared source schema).
{{ config(materialized='view') }}
{%- set yaml_metadata -%}
source_model: 'stg_sales_order_line_product_special_offer_via_2_08c09c'
null_columns:
  optional:
    - 'SALESORDERID'
    - 'SALESORDERDETAILID'
    - 'PRODUCTNUMBER'
    - 'SPECIALOFFERID'
hashed_columns:
  SALESORDERDETAIL_HK:
    - 'SALESORDERID'
    - 'SALESORDERDETAILID'
  SALESORDERHEADER_HK: 'SALESORDERNUMBER'
  PRODUCT_HK: 'PRODUCTNUMBER'
  SPECIALOFFER_HK: 'SPECIALOFFERID'
  LINK_SALES_ORDER_LINE_PRODUCT_SPECIAL_OFFER_HK:
    - 'SALESORDERID'
    - 'SALESORDERDETAILID'
    - 'SALESORDERNUMBER'
    - 'PRODUCTNUMBER'
    - 'SPECIALOFFERID'
{%- endset -%}
{% set metadata_dict = fromyaml(yaml_metadata) %}

{{ automate_dv.stage(include_source_columns=true,
                     source_model=metadata_dict['source_model'],
                     derived_columns=none,
                     null_columns=metadata_dict['null_columns'],
                     hashed_columns=metadata_dict['hashed_columns'],
                     ranked_columns=none) }}
