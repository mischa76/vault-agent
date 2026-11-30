# Human-in-the-loop checkpoint

**Status:** advisory only — 8 decision(s), 48 disclosure(s).

## Decisions

### Review flags (advisory)

- **4× translation-key** — e.g. hub_product=Product.PRODUCTNUMBER, hub_product_model=ProductModel.NAME, … — review before agreeing _(link_proposer)_
- **data_contract: field Document.'DocumentLevel' has an undetermined type; review required before the contract is agreed** _(data_contract)_
- **source_mapper: concept 'EndDate' could not be resolved to a single source column — a human ratifies it (a multi-source key is deferred to WP10)** _(source_mapper)_
- **link_proposer: link link_product_location is offered by ProductInventory and by WorkOrderRouting; bound to ProductInventory because it declares every attribute of the link's satellites; confirm the binding or map another relation** _(link_proposer)_
- **link_proposer: link link_work_order_product is offered by WorkOrder and by WorkOrderRouting; bound to WorkOrder because its primary key is covered by the link's participations; confirm the binding or map another relation** _(link_proposer)_

## Disclosures (no answer needed)

### Validation warnings (advisory)

- **W_EFFSAT_DATE_ORDER_UNVERIFIED on sat_business_entity_department_shift_effectivity** — cannot verify that the effectivity date attributes ('StartDate', 'EndDate') are in (start, end) order; confirm 'StartDate' is the start and 'EndDate' the end of the active period _(validator)_
- **W_EFFSAT_DATE_ORDER_UNVERIFIED on sat_product_assembly_component_effectivity** — cannot verify that the effectivity date attributes ('StartDate', 'EndDate') are in (start, end) order; confirm 'StartDate' is the start and 'EndDate' the end of the active period _(validator)_
- **12× W_SAT_ATTR_OVERLAP_CROSS_SOURCE** — e.g. hub_business_entity, hub_inventory_transaction, … — review before agreeing _(validator)_
- **W_BK_COLLISION_RISK on hub_address_type, hub_contact_type, hub_department, hub_location, hub_product_category, hub_product_model, hub_product_subcategory, hub_scrap_reason, hub_shift, hub_state_province** — hubs hub_address_type, hub_contact_type, hub_department, hub_location, hub_product_category, hub_product_model, hub_product_subcategory, hub_scrap_reason, hub_shift, hub_state_province share business key 'Name' across different source entities ['AddressType', 'ContactType', 'Department', 'Location', 'ProductCategory', 'ProductModel', 'ProductSubcategory', 'ScrapReason', 'Shift', 'StateProvince']; confirm whether a collision code is needed _(validator)_
- **6× W_HUB_ON_TECHNICAL_KEY** — e.g. hub_product_description, hub_product_photo, … — review before agreeing _(validator)_

### Review flags (advisory)

- **requirements_parser: document 'demo/workbench-adventureworks/adventureworks/inputs/production_requirements.md' did not fit one model response and was extracted over 4 segment(s) split on section boundaries; requirement ids are per-segment and were de-collided — review the extracted set for completeness** _(requirements_parser)_
- **16× construct(s) translating to hub_product's key PRODUCTNUMBER through Product** — e.g. BillOfMaterials.ComponentID, BillOfMaterials.ProductAssemblyID, … — review before agreeing _(link_proposer)_
- **link_proposer: link link_product_product_model, built by the modeler from Product, requires surrogate→natural-key translation through ProductModel for hub_product_model (ProductModelID → NAME); repaired under a ratified key; review the translation model; Product.Name has the hub key's name but is not declared as its key — not read (a copy or a homonym; the declared key decides)** _(link_proposer)_
- **link_proposer: link link_product_model_illustration, built by the modeler from ProductModelIllustration, requires surrogate→natural-key translation through ProductModel for hub_product_model (ProductModelID → NAME); repaired under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: link link_product_model_product_description_culture, built by the modeler from ProductModelProductDescriptionCulture, requires surrogate→natural-key translation through ProductModel for hub_product_model (ProductModelID → NAME); repaired under a ratified key; review the translation model** _(link_proposer)_
- **link_proposer: link link_product_product_subcategory, built by the modeler from Product, requires surrogate→natural-key translation through ProductSubcategory for hub_product_subcategory (ProductSubcategoryID → NAME); repaired under a ratified key; review the translation model; Product.Name has the hub key's name but is not declared as its key — not read (a copy or a homonym; the declared key decides)** _(link_proposer)_
- **4× construct(s) translating to hub_location's key NAME through Location** — e.g. ProductInventory.LocationID, sat_product_location_inventory, … — review before agreeing _(link_proposer)_
- **link_proposer: link link_product_subcategory_product_category, built by the modeler from ProductSubcategory, requires surrogate→natural-key translation through ProductCategory for hub_product_category (ProductCategoryID → NAME); repaired under a ratified key; review the translation model; ProductSubcategory.Name has the hub key's name but is not declared as its key — not read (a copy or a homonym; the declared key decides)** _(link_proposer)_
- **link_proposer: link link_work_order_scrap_reason, built by the modeler from WorkOrder, requires surrogate→natural-key translation through ScrapReason for hub_scrap_reason (ScrapReasonID → NAME); repaired under a ratified key; review the translation model** _(link_proposer)_
