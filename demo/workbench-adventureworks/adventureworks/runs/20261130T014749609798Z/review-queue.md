# Human-in-the-loop checkpoint

**Status:** advisory only — 13 decision(s), 50 disclosure(s).

## Decisions

### Review flags (advisory)

- **link_proposer: 1 construct(s) translate to hub_customer's key ACCOUNTNUMBER by joining through Customer — confirm the translation model once** — key hub_customer=Customer.ACCOUNTNUMBER; constructs: SalesOrderHeader.CustomerID _(link_proposer)_
- **link_proposer: 1 construct(s) translate to hub_state_province's key NAME by joining through StateProvince — confirm the translation model once** — key hub_state_province=StateProvince.NAME; constructs: SalesTaxRate.StateProvinceID _(link_proposer)_
- **data_contract: field Customer.'AccountNumber' has an undetermined type; review required before the contract is agreed** _(data_contract)_
- **entity_resolver: concept 'ProductID' is asserted equivalent to 'hub_product' but is keyed differently — two constructs are modelled and a human decides what relates them; never merged** _(entity_resolver)_
- **source_mapper: concept 'rowguid' could not be resolved to a single source column — a human ratifies it (a multi-source key is deferred to WP10)** _(source_mapper)_
- **source_mapper: concept 'ModifiedDate' could not be resolved to a single source column — a human ratifies it (a multi-source key is deferred to WP10)** _(source_mapper)_
- **7× link-binding-evidence** — e.g. link_customer_person, link_customer_store, … — review before agreeing _(link_proposer)_

## Disclosures (no answer needed)

### Validation warnings (advisory)

- **W_EFFSAT_DATE_ORDER_UNVERIFIED on sat_business_entity_department_shift_effectivity** — cannot verify that the effectivity date attributes ('StartDate', 'EndDate') are in (start, end) order; confirm 'StartDate' is the start and 'EndDate' the end of the active period _(validator)_
- **W_EFFSAT_DATE_ORDER_UNVERIFIED on sat_product_assembly_component_effectivity** — cannot verify that the effectivity date attributes ('StartDate', 'EndDate') are in (start, end) order; confirm 'StartDate' is the start and 'EndDate' the end of the active period _(validator)_
- **W_EFFSAT_DATE_ORDER_UNVERIFIED on sat_sales_territory_assignment_effectivity** — cannot verify that the effectivity date attributes ('StartDate', 'EndDate') are in (start, end) order; confirm 'StartDate' is the start and 'EndDate' the end of the active period _(validator)_
- **W_LINK_REDUNDANT_GRAIN on link_sales_person_sales_territory, link_sales_territory_assignment** — links link_sales_person_sales_territory, link_sales_territory_assignment connect the same hubs with the same link_type; likely the same unit of work modeled twice or a grain error _(validator)_
- **16× W_SAT_ATTR_OVERLAP_CROSS_SOURCE** — e.g. hub_business_entity, hub_business_entity, … — review before agreeing _(validator)_
- **W_BK_COLLISION_RISK on hub_address_type, hub_contact_type, hub_department, hub_location, hub_product_category, hub_product_model, hub_product_subcategory, hub_sales_territory, hub_scrap_reason, hub_shift, hub_ship_method, hub_state_province** — hubs hub_address_type, hub_contact_type, hub_department, hub_location, hub_product_category, hub_product_model, hub_product_subcategory, hub_sales_territory, hub_scrap_reason, hub_shift, hub_ship_method, hub_state_province share business key 'Name' across different source entities ['AddressType', 'ContactType', 'Department', 'Location', 'ProductCategory', 'ProductModel', 'ProductSubcategory', 'SalesTerritory', 'ScrapReason', 'Shift', 'ShipMethod', 'StateProvince']; confirm whether a collision code is needed _(validator)_
- **W_ROLE_BK_NOT_IN_SOURCE on link_store_sales_person** — role-qualified participation hub_business_entity (role 'sales_person') expects a source column 'SALES_PERSON_BUSINESSENTITYID', which matches no column in the declared source schema; verify the source or complete the schema _(validator)_
- **W_HUB_ON_TECHNICAL_KEY on hub_sales_reason** — hub 'hub_sales_reason' is keyed on SalesReasonID, SalesReason's technical primary key — SalesReason declares no natural key; it identifies a row in this source system only, so a second source of the same concept cannot be integrated by key _(validator)_
- **W_HUB_ON_TECHNICAL_KEY on hub_special_offer** — hub 'hub_special_offer' is keyed on SpecialOfferID, SpecialOffer's technical primary key — SpecialOffer declares no natural key; it identifies a row in this source system only, so a second source of the same concept cannot be integrated by key _(validator)_

### Review flags (advisory)

- **requirements_parser: document 'demo/workbench-adventureworks/adventureworks/inputs/sales_requirements.md' did not fit one model response and was extracted over 2 segment(s) split on section boundaries; requirement ids are per-segment and were de-collided — review the extracted set for completeness** _(requirements_parser)_
- **5× declined foreign key(s) — no hub for the referenced table** — e.g. CountryRegionCurrency.CountryRegionCode, PersonCreditCard.BusinessEntityID, … — review before agreeing _(link_proposer)_
- **5× construct(s) translating to hub_product's key PRODUCTNUMBER through Product** — e.g. SalesOrderDetail.ProductID, SalesOrderDetail.ProductID, … — review before agreeing _(link_proposer)_
- **5× construct(s) translating to hub_sales_territory's key NAME through SalesTerritory** — e.g. Customer.TerritoryID, SalesOrderHeader.TerritoryID, … — review before agreeing _(link_proposer)_
- **link_proposer: link link_business_entity_credit_card, built by the modeler from PersonCreditCard, requires surrogate→natural-key translation through CreditCard for hub_credit_card (CreditCardID → CARDNUMBER); repaired under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: satellite sat_business_entity_credit_card_details reads PersonCreditCard, which carries CreditCardID but not hub_credit_card's key CARDNUMBER: joined in through CreditCard under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: link link_sales_order_credit_card, built by the modeler from SalesOrderHeader, requires surrogate→natural-key translation through CreditCard for hub_credit_card (CreditCardID → CARDNUMBER); repaired under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: link link_sales_order_line_product_special_offer, built by the modeler from SalesOrderDetail, requires surrogate→natural-key translation through SalesOrderHeader for hub_sales_order (SalesOrderID → SALESORDERNUMBER); repaired under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: link link_sales_order_sales_reason, built by the modeler from SalesOrderHeaderSalesReason, requires surrogate→natural-key translation through SalesOrderHeader for hub_sales_order (SalesOrderID → SALESORDERNUMBER); repaired under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: satellite sat_sales_order_sales_reason_details reads SalesOrderHeaderSalesReason, which carries SalesOrderID but not hub_sales_order's key SALESORDERNUMBER: joined in through SalesOrderHeader under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: link link_sales_order_currency_rate, built by the modeler from SalesOrderHeader, requires surrogate→natural-key translation through CurrencyRate for hub_currency_rate (CurrencyRateID → FROMCURRENCYCODE, TOCURRENCYCODE, CURRENCYRATEDATE); repaired under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: link link_sales_order_customer, built by the modeler from SalesOrderHeader, requires surrogate→natural-key translation through Customer for hub_customer (CustomerID → ACCOUNTNUMBER); repaired under a ratified key; review the translation model; SalesOrderHeader.AccountNumber has the hub key's name but is not declared as its key — not read (a copy or a homonym; the declared key decides)** _(link_proposer)_
- **link_proposer: link link_sales_order_ship_method, built by the modeler from SalesOrderHeader, requires surrogate→natural-key translation through ShipMethod for hub_ship_method (ShipMethodID → NAME); repaired under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: link link_sales_tax_rate_state_province, built by the modeler from SalesTaxRate, requires surrogate→natural-key translation through StateProvince for hub_state_province (StateProvinceID → NAME); repaired under a ratified key; review the translation model; SalesTaxRate.Name has the hub key's name but is not declared as its key — not read (a copy or a homonym; the declared key decides)** _(link_proposer)_
