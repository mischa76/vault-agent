# ADR-0001: Data Vault model derived from requirements

**Status:** Proposed
**Date:** 2026-11-30
**Decision makers:** Vault-Agent (generated) — pending human review

## Context

This model was derived automatically by the Vault-Agent pipeline from 118 requirement(s) and 16 business key candidate(s). It records the Data Vault 2.0 structures the modeler chose and traces each back to the requirements that justify it.

## Decision

Model the following Data Vault 2.0 structures.

### Hubs (7)

- **hub_business_entity** — business key `BusinessEntityID`. Company-wide party (business entity) register; persons share the same business entity number, so person details hang off this hub rather than a separate person hub. Integrated from 4 source(s): BusinessEntity.BusinessEntityID, Person.BusinessEntityID, EmailAddress.BusinessEntityID, Password.BusinessEntityID; canonical staging key column `BUSINESSENTITYID`. _(requirements: REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-008, REQ-069)_
- **hub_address** — business key `AddressID`. Postal address identified by its own address number; shareable across parties. _(requirements: REQ-001-2, REQ-007-2)_
- **hub_address_type** — business key `Name`. Address type reference (Billing, Home, Shipping), keyed on name per decided key. _(requirements: REQ-011-2, REQ-015-2, REQ-060)_
- **hub_contact_type** — business key `Name`. Contact type reference describing a person's role for an organisation, keyed on name per decided key. _(requirements: REQ-037-2, REQ-038-2, REQ-060)_
- **hub_phone_number_type** — business key `PhoneNumberTypeID`. Phone number type reference (home, work, mobile). _(requirements: REQ-039, REQ-043, REQ-060)_
- **hub_country_region** — business key `CountryRegionCode`. Country or region identified by ISO code. _(requirements: REQ-021-2, REQ-060)_
- **hub_state_province** — business key `Name`. State or province reference, keyed on name per decided key. _(requirements: REQ-022-2, REQ-060)_

### Links (5)

- **link_business_entity_address** — connects hub_business_entity, hub_address, hub_address_type. Party-address relationship in a given capacity (address type); unique on party, address and address type. Unit of work: BusinessEntityID + AddressID + AddressType Name (BusinessEntityAddress). _(requirements: REQ-009-2, REQ-010-2, REQ-011-2, REQ-012-2, REQ-013-2, REQ-014-2, REQ-016-2, REQ-017-2, REQ-019-2)_
- **link_business_entity_contact** — connects hub_business_entity, hub_business_entity (person), hub_contact_type. Organisational contact: the organisation (business entity), the person acting as its contact (role-qualified business entity held in PersonID) and the contact type. Unit of work: BusinessEntityID (organisation) + PersonID + ContactType Name (BusinessEntityContact). _(requirements: REQ-035-2, REQ-036-2, REQ-037-2, REQ-039-2, REQ-040-2, REQ-041-2, REQ-042-2, REQ-043-2, REQ-044-2, REQ-045-2, REQ-046-2, REQ-047-2)_
- **link_business_entity_phone_number_type** — connects hub_business_entity, hub_phone_number_type. Person's telephone numbers qualified by phone number type. Unit of work: BusinessEntityID + PhoneNumberTypeID (PersonPhone). _(requirements: REQ-037, REQ-038, REQ-040, REQ-041)_
- **link_address_state_province** — connects hub_address, hub_state_province. State or province in which an address sits; country is derived through the state. Unit of work: AddressID + StateProvince (Address). _(requirements: REQ-002-2, REQ-003-2, REQ-005-2)_
- **link_state_province_country_region** — connects hub_state_province, hub_country_region. Each state or province belongs to exactly one country or region. Unit of work: StateProvince + CountryRegionCode (StateProvince). _(requirements: REQ-023-2, REQ-024-2, REQ-003-2)_

### Satellites (17)

- **sat_business_entity_details** — on hub_business_entity; payload: ModifiedDate. Business entity register currency (last-changed timestamp); rowguid excluded as technical metadata. Source table: BusinessEntity. _(requirements: REQ-006, REQ-007)_
- **sat_business_entity_person_name** — on hub_business_entity; payload: Title, FirstName, MiddleName, LastName, Suffix, NameStyle, ModifiedDate. Person name and presentation style with history. Source table: Person. Split rationale: Ordinary PII name attributes; carries the Person last-modified timestamp once.. _(requirements: REQ-008, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019, REQ-029, REQ-053)_
- **sat_business_entity_person_type** — on hub_business_entity; payload: PersonType. Primary person type classification. Source table: Person. Split rationale: Classification attribute, non-sensitive, used widely in aggregates.. _(requirements: REQ-009, REQ-010, REQ-011, REQ-012, REQ-013)_
- **sat_business_entity_consent** — on hub_business_entity; payload: EmailPromotion. Email promotion (marketing consent) preference with full audit history. Source table: Person. Split rationale: Compliance-sensitive consent tracked separately for audit trail.. _(requirements: REQ-020, REQ-021, REQ-022, REQ-023, REQ-024, REQ-066, REQ-067)_
- **sat_business_entity_person_sensitive** — on hub_business_entity; payload: AdditionalContactInfo, Demographics. Sensitive XML additional contact info and demographics, access-restricted. Source table: Person. Split rationale: Sensitive data classification and XML data type, restricted separately.. _(requirements: REQ-025, REQ-026, REQ-027, REQ-028, REQ-062)_
- **sat_business_entity_email** — on hub_business_entity; payload: EmailAddress, ModifiedDate. All email addresses of a person, numbered within the person, with history. Multi-active satellite, child dependent key: EmailAddressID. Source table: EmailAddress. _(requirements: REQ-030, REQ-031, REQ-032, REQ-033, REQ-034, REQ-035, REQ-036)_
- **sat_business_entity_credential** — on hub_business_entity; payload: ModifiedDate. Existence and last-change of a sign-in credential only; hash and salt deliberately excluded. Source table: Password. Split rationale: Separate source; credential values excluded from the warehouse.. _(requirements: REQ-044, REQ-045, REQ-046, REQ-047, REQ-049, REQ-065)_
- **sat_business_entity_phone** — on link_business_entity_phone_number_type; payload: ModifiedDate. Telephone numbers of a person per phone type, with history. Multi-active satellite, child dependent key: PhoneNumber. Source table: PersonPhone. _(requirements: REQ-037, REQ-038, REQ-040, REQ-042, REQ-053)_
- **sat_business_entity_address_details** — on link_business_entity_address; payload: ModifiedDate. Last-changed timestamp of the party-address relationship. Source table: BusinessEntityAddress. _(requirements: REQ-018-2, REQ-019-2)_
- **sat_address_details** — on hub_address; payload: AddressLine1, AddressLine2, City, PostalCode, ModifiedDate. Street, city and postal details with history. Source table: Address. Split rationale: Textual address details.. _(requirements: REQ-002-2, REQ-005-2, REQ-006-2, REQ-008-2, REQ-053)_
- **sat_address_location** — on hub_address; payload: SpatialLocation. Geographic location of the address. Source table: Address. Split rationale: Spatial data type and sensitive coordinates.. _(requirements: REQ-004-2, REQ-058, REQ-062)_
- **sat_address_type_details** — on hub_address_type; payload: ModifiedDate. Address type reference metadata. Source table: AddressType. _(requirements: REQ-015-2)_
- **sat_contact_type_details** — on hub_contact_type; payload: ModifiedDate. Contact type reference metadata. Source table: ContactType. _(requirements: REQ-038-2)_
- **sat_phone_number_type_details** — on hub_phone_number_type; payload: Name, ModifiedDate. Phone number type name with rename history. Source table: PhoneNumberType. _(requirements: REQ-039, REQ-043)_
- **sat_country_region_details** — on hub_country_region; payload: Name, ModifiedDate. Country or region name with visible renames. Source table: CountryRegion. _(requirements: REQ-021-2, REQ-032-2, REQ-033-2, REQ-034-2)_
- **sat_state_province_details** — on hub_state_province; payload: StateProvinceCode, IsOnlyStateProvinceFlag, ModifiedDate. State or province code and no-genuine-code flag. Source table: StateProvince. Split rationale: Descriptive reference attributes.. _(requirements: REQ-022-2, REQ-025-2, REQ-026-2, REQ-032-2, REQ-059)_
- **sat_state_province_territory** — on hub_state_province; payload: TerritoryID. Sales territory assignment of a state or province, historised; territory descriptions come from the sales area. Source table: StateProvince. Split rationale: Territory assignment changes independently and must be tracked over time.. _(requirements: REQ-027-2, REQ-028-2, REQ-029-2, REQ-030-2, REQ-031-2, REQ-053)_

### Hub keys decided before modelling (4)

- **AddressType** — key `Name`: the declared natural key, taken as the default of a contested case; the requirements' first choice was `AddressTypeID` (0.45); primary key `AddressTypeID`.
- **ContactType** — key `Name`: the declared natural key, taken as the default of a contested case; the requirements' first choice was `ContactTypeID` (0.45); primary key `ContactTypeID`.
- **CountryRegion** — key `CountryRegionCode`: the primary key is itself a natural key; primary key `CountryRegionCode`.
- **StateProvince** — key `Name`: the declared natural key, taken as the default of a contested case; the requirements' first choice was `StateProvinceCode` (0.40); primary key `StateProvinceID`.

### Source mappings (37)

Where each modelled concept's values come from (ADR-0008). The category is the deterministic confidence tier; `accepted` / `overridden` mark a human decision, `proposed` still awaits one.

- `BusinessEntityID` → `BusinessEntity`.`BusinessEntityID` — exact_name, accepted
- `AddressID` → `Address`.`AddressID` — exact_name, accepted
- `Name` → `AddressType`.`Name` — exact_name, accepted
- `Name` → `ContactType`.`Name` — exact_name, accepted
- `PhoneNumberTypeID` → `PhoneNumberType`.`PhoneNumberTypeID` — exact_name, accepted
- `CountryRegionCode` → `CountryRegion`.`CountryRegionCode` — exact_name, accepted
- `Name` → `StateProvince`.`Name` — exact_name, accepted
- `ModifiedDate` → `BusinessEntity`.`ModifiedDate` — exact_name, accepted
- `Title` → `Person`.`Title` — exact_name, accepted
- `FirstName` → `Person`.`FirstName` — exact_name, accepted
- `MiddleName` → `Person`.`MiddleName` — exact_name, accepted
- `LastName` → `Person`.`LastName` — exact_name, accepted
- `Suffix` → `Person`.`Suffix` — exact_name, accepted
- `NameStyle` → `Person`.`NameStyle` — exact_name, accepted
- `PersonType` → `Person`.`PersonType` — exact_name, accepted
- `EmailPromotion` → `Person`.`EmailPromotion` — exact_name, accepted
- `AdditionalContactInfo` → `Person`.`AdditionalContactInfo` — exact_name, accepted
- `Demographics` → `Person`.`Demographics` — exact_name, accepted
- `EmailAddress` → `EmailAddress`.`EmailAddress` — exact_name, accepted
- `ModifiedDate` → `PersonPhone`.`ModifiedDate` — exact_name, accepted
- `ModifiedDate` → `BusinessEntityAddress`.`ModifiedDate` — exact_name, accepted
- `AddressLine1` → `Address`.`AddressLine1` — exact_name, accepted
- `AddressLine2` → `Address`.`AddressLine2` — exact_name, accepted
- `City` → `Address`.`City` — exact_name, accepted
- `PostalCode` → `Address`.`PostalCode` — exact_name, accepted
- `ModifiedDate` → `Address`.`ModifiedDate` — exact_name, accepted
- `SpatialLocation` → `Address`.`SpatialLocation` — exact_name, accepted
- `ModifiedDate` → `AddressType`.`ModifiedDate` — exact_name, accepted
- `ModifiedDate` → `ContactType`.`ModifiedDate` — exact_name, accepted
- `Name` → `PhoneNumberType`.`Name` — exact_name, accepted
- `ModifiedDate` → `PhoneNumberType`.`ModifiedDate` — exact_name, accepted
- `Name` → `CountryRegion`.`Name` — exact_name, accepted
- `ModifiedDate` → `CountryRegion`.`ModifiedDate` — exact_name, accepted
- `StateProvinceCode` → `StateProvince`.`StateProvinceCode` — exact_name, accepted
- `IsOnlyStateProvinceFlag` → `StateProvince`.`IsOnlyStateProvinceFlag` — exact_name, accepted
- `ModifiedDate` → `StateProvince`.`ModifiedDate` — exact_name, accepted
- `TerritoryID` → `StateProvince`.`TerritoryID` — exact_name, accepted

## Alternatives considered

The automated modeler did not record alternative designs. Reviewers should consider whether any object modelled as a hub is better expressed as a link (or vice versa), and whether the satellite splits match the true rate of change of the attributes.

## Consequences

- Positive: every construct is traceable to the specific requirements listed above.
- Neutral: status is Proposed — a human must review and accept this model.

## References

- Source requirement document(s): demo/workbench-adventureworks/adventureworks/inputs/person_requirements.md
- Generated dbt models: 29 raw-vault model(s) + 43 staging model(s) (see `state.artifacts`)
