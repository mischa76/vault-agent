# Generated Data Vault project (vault-agent)

A runnable dbt project: `models/staging/` computes the hash keys / hashdiffs via
AutomateDV's `stage` macro, `models/raw_vault/` holds the generated hubs, links, and
satellites. Review `review-queue.md` and `contracts/` before agreeing the model.

## Provide the raw inputs

Each staging model reads one raw relation by name — provide it either as a dbt seed
(`seeds/<name>.csv`, headers exactly as listed) or as a table/view in the target schema:

- `BusinessEntity` → feeds `stg_business_entity_businessentity` (expected columns: BUSINESSENTITYID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Person` → feeds `stg_business_entity_person` (expected columns: BUSINESSENTITYID, TITLE, FIRSTNAME, MIDDLENAME, LASTNAME, SUFFIX, NAMESTYLE, MODIFIEDDATE, PERSONTYPE, EMAILPROMOTION, ADDITIONALCONTACTINFO, DEMOGRAPHICS, LOAD_DATETIME, RECORD_SOURCE)
- `EmailAddress` → feeds `stg_business_entity_emailaddress` (expected columns: BUSINESSENTITYID, EMAILADDRESS, MODIFIEDDATE, EMAILADDRESSID, LOAD_DATETIME, RECORD_SOURCE)
- `Password` → feeds `stg_business_entity_password` (expected columns: BUSINESSENTITYID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Employee` → feeds `stg_business_entity_employee` (expected columns: BUSINESSENTITYID, JOBTITLE, HIREDATE, SALARIEDFLAG, CURRENTFLAG, LOGINID, MODIFIEDDATE, NATIONALIDNUMBER, BIRTHDATE, GENDER, MARITALSTATUS, VACATIONHOURS, SICKLEAVEHOURS, ORGANIZATIONNODE, ORGANIZATIONLEVEL, LOAD_DATETIME, RECORD_SOURCE)
- `EmployeePayHistory` → feeds `stg_business_entity_employeepayhistory` (expected columns: BUSINESSENTITYID, RATE, PAYFREQUENCY, MODIFIEDDATE, RATECHANGEDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Address` → feeds `stg_address` (expected columns: ADDRESSID, LOAD_DATETIME, RECORD_SOURCE)
- `AddressType` → feeds `stg_address_type` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `ContactType` → feeds `stg_contact_type` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `PhoneNumberType` → feeds `stg_phone_number_type` (expected columns: PHONENUMBERTYPEID, LOAD_DATETIME, RECORD_SOURCE)
- `CountryRegion` → feeds `stg_country_region` (expected columns: COUNTRYREGIONCODE, LOAD_DATETIME, RECORD_SOURCE)
- `StateProvince` → feeds `stg_state_province` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `Department` → feeds `stg_department` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `Shift` → feeds `stg_shift` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `JobCandidate` → feeds `stg_job_candidate` (expected columns: JOBCANDIDATEID, LOAD_DATETIME, RECORD_SOURCE)
- `BusinessEntityAddress` → feeds `stg_business_entity_address` (expected columns: BUSINESSENTITYID, ADDRESSID, ADDRESSTYPEID, LOAD_DATETIME, RECORD_SOURCE)
- `BusinessEntityContact` → feeds `stg_business_entity_contact` (expected columns: BUSINESSENTITYID, PERSONID, CONTACTTYPEID, LOAD_DATETIME, RECORD_SOURCE)
- `PersonPhone` → feeds `stg_business_entity_phone_number_type` (expected columns: BUSINESSENTITYID, PHONENUMBERTYPEID, LOAD_DATETIME, RECORD_SOURCE)
- `Address` → feeds `stg_address_state_province` (expected columns: ADDRESSID, STATEPROVINCEID, LOAD_DATETIME, RECORD_SOURCE)
- `StateProvince` → feeds `stg_state_province_country_region` (expected columns: NAME, COUNTRYREGIONCODE, LOAD_DATETIME, RECORD_SOURCE)
- `EmployeeDepartmentHistory` → feeds `stg_business_entity_department_shift` (expected columns: BUSINESSENTITYID, DEPARTMENTID, SHIFTID, STARTDATE, ENDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `JobCandidate` → feeds `stg_job_candidate_business_entity` (expected columns: JOBCANDIDATEID, BUSINESSENTITYID, LOAD_DATETIME, RECORD_SOURCE)
- `PersonPhone` → feeds `stg_business_entity_phone` (expected columns: BUSINESSENTITYID, PHONENUMBERTYPEID, MODIFIEDDATE, PHONENUMBER, LOAD_DATETIME, RECORD_SOURCE)
- `BusinessEntityAddress` → feeds `stg_business_entity_address_details` (expected columns: BUSINESSENTITYID, ADDRESSID, ADDRESSTYPEID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Address` → feeds `stg_address_details` (expected columns: ADDRESSID, ADDRESSLINE1, ADDRESSLINE2, CITY, POSTALCODE, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Address` → feeds `stg_address_location` (expected columns: ADDRESSID, SPATIALLOCATION, LOAD_DATETIME, RECORD_SOURCE)
- `AddressType` → feeds `stg_address_type_details` (expected columns: NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ContactType` → feeds `stg_contact_type_details` (expected columns: NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `PhoneNumberType` → feeds `stg_phone_number_type_details` (expected columns: PHONENUMBERTYPEID, NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `CountryRegion` → feeds `stg_country_region_details` (expected columns: COUNTRYREGIONCODE, NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `StateProvince` → feeds `stg_state_province_details` (expected columns: NAME, STATEPROVINCECODE, ISONLYSTATEPROVINCEFLAG, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `StateProvince` → feeds `stg_state_province_territory` (expected columns: NAME, TERRITORYID, LOAD_DATETIME, RECORD_SOURCE)
- `Department` → feeds `stg_department_details` (expected columns: NAME, DEPARTMENTID, GROUPNAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Shift` → feeds `stg_shift_details` (expected columns: NAME, SHIFTID, STARTTIME, ENDTIME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `JobCandidate` → feeds `stg_job_candidate_details` (expected columns: JOBCANDIDATEID, RESUME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)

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
