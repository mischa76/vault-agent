{{ config(materialized='incremental') }}

{%- set source_model = "stg_sales_territory_assignment_details" -%}
{%- set src_pk = "LINK_SALES_TERRITORY_ASSIGNMENT_HK" -%}
{%- set src_cdk = ["STARTDATE"] -%}
{%- set src_hashdiff = "SALES_TERRITORY_ASSIGNMENT_DETAILS_HASHDIFF" -%}
{%- set src_payload = ["ROWGUID", "MODIFIEDDATE"] -%}
{%- set src_ldts = "LOAD_DATETIME" -%}
{%- set src_source = "RECORD_SOURCE" -%}

{{ automate_dv.ma_sat(src_pk=src_pk, src_cdk=src_cdk, src_hashdiff=src_hashdiff,
                      src_payload=src_payload, src_ldts=src_ldts, src_source=src_source, source_model=source_model) }}
