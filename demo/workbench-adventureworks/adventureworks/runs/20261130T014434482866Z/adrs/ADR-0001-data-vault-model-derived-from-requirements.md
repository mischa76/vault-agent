# ADR-0001: Data Vault model derived from requirements

**Status:** Proposed
**Date:** 2026-11-30
**Decision makers:** Vault-Agent (generated) — pending human review

## Context

This model was derived automatically by the Vault-Agent pipeline from 101 requirement(s) and 10 business key candidate(s). It records the Data Vault 2.0 structures the modeler chose and traces each back to the requirements that justify it.

## Decision

Model the following Data Vault 2.0 structures.

### Hubs (3)

- **hub_purchase_order** — business key `PurchaseOrderID`. Purchase order placed with a vendor, identified by its purchase order number. _(requirements: REQ-033, REQ-034, REQ-042-2, REQ-043-2)_
- **hub_purchase_order_line** — business key `purchase_order_line_number`. Purchase order line, identified by its purchase order together with its line number. _(requirements: REQ-001-2, REQ-002-2, REQ-008-2, REQ-033-2)_
- **hub_ship_method** — business key `Name`. Shipping method used for inbound purchases, identified by the shipping company name. _(requirements: REQ-020-2, REQ-021-2, REQ-022-2, REQ-039)_

### Links (4)

- **link_product_vendor** — connects hub_product, hub_business_entity, hub_unit_measure. Product-vendor supply relationship (many-to-many) with the unit of measure the product is bought in. Comes from ProductVendor. Unit of work: ProductID + BusinessEntityID (vendor) + UnitMeasureCode of one supply-terms record. _(requirements: REQ-015, REQ-016, REQ-017, REQ-027, REQ-028, REQ-029-2, REQ-031, REQ-032, REQ-040-2)_
- **link_purchase_order_business_entity_ship_method** — connects hub_purchase_order, hub_business_entity (vendor), hub_business_entity (employee), hub_ship_method. Purchase order header relationship: the vendor it is placed with, the employee who created it, and the shipping method it specifies. Unit of work: PurchaseOrderID + VendorID + EmployeeID + ShipMethodID from one purchase order header. _(requirements: REQ-035, REQ-036, REQ-037, REQ-038, REQ-039, REQ-054, REQ-030-2, REQ-031-2, REQ-032-2, REQ-008)_
- **link_purchase_order_line_product** — connects hub_purchase_order_line, hub_purchase_order, hub_product. A purchase order line belongs to its purchase order and refers to exactly one product. Unit of work: PurchaseOrderID + PurchaseOrderDetailID + ProductID of one order line. _(requirements: REQ-001-2, REQ-003-2, REQ-013-2, REQ-014-2, REQ-034-2, REQ-032)_
- **link_purchase_order_business_entity** — connects hub_purchase_order, hub_business_entity. Declared foreign key PurchaseOrderHeader.EmployeeID references BUSINESSENTITYID; ratified from the source catalogue (WP34). _(requirements: —)_

### Satellites (10)

- **sat_business_entity_vendor_details** — on hub_business_entity; payload: AccountNumber, Name, PurchasingWebServiceURL. Vendor identifying and descriptive details: account number, company name and the purchasing web service address, which may be empty. Source table: Vendor. Split rationale: Identity and descriptive vendor attributes that change rarely. _(requirements: REQ-002, REQ-004, REQ-011, REQ-012)_
- **sat_business_entity_vendor_status** — on hub_business_entity; payload: CreditRating, PreferredVendorStatus, ActiveFlag, ModifiedDate. Vendor classification and status codes. History is kept so the vendor's state at order time can be reconstructed. Source table: Vendor. Split rationale: Status codes change more often and have explicit history requirements; this satellite holds the source's single ModifiedDate. _(requirements: REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-013, REQ-014, REQ-038-2, REQ-035-2)_
- **sat_product_vendor_terms** — on link_product_vendor; payload: AverageLeadTime, StandardPrice, MinOrderQty, MaxOrderQty, ModifiedDate. Agreed supply terms: lead time, standard price and order quantity bounds, with history kept for trend analysis. Source table: ProductVendor. Split rationale: Negotiated terms change slowly, unlike the running activity figures. _(requirements: REQ-018, REQ-019, REQ-023, REQ-024, REQ-025, REQ-029, REQ-009-2, REQ-019-2, REQ-035-2)_
- **sat_product_vendor_receipt_activity** — on link_product_vendor; payload: LastReceiptCost, LastReceiptDate, OnOrderQty. Running purchasing activity figures (last receipt cost/date and quantity on order) that are updated as activity occurs. Source table: ProductVendor. Split rationale: Running values that change often, separated from the agreed terms. _(requirements: REQ-020, REQ-021, REQ-022, REQ-026, REQ-030, REQ-017-2, REQ-018-2)_
- **sat_purchase_order_status** — on hub_purchase_order; payload: Status, RevisionNumber, ModifiedDate. Order status and revision counter. History is kept so status transitions, approval timing and revisions can be traced. Source table: PurchaseOrderHeader. Split rationale: Workflow state changes most often during the order lifecycle. _(requirements: REQ-043, REQ-044, REQ-045, REQ-046, REQ-047, REQ-048, REQ-049, REQ-035-2)_
- **sat_purchase_order_details** — on hub_purchase_order; payload: OrderDate, ShipDate. Order date and estimated shipment date. Source table: PurchaseOrderHeader. Split rationale: Order dates are largely fixed once created. _(requirements: REQ-040, REQ-041, REQ-042)_
- **sat_purchase_order_amounts** — on hub_purchase_order; payload: SubTotal, TaxAmt, Freight, TotalDue. Order-level monetary amounts used for spend analysis and to reconcile against line totals. Source table: PurchaseOrderHeader. Split rationale: Financial amounts grouped by data type and use. _(requirements: REQ-050, REQ-051, REQ-052, REQ-053, REQ-054, REQ-055, REQ-056, REQ-057, REQ-026-2)_
- **sat_purchase_order_line_details** — on hub_purchase_order_line; payload: DueDate, OrderQty, UnitPrice, LineTotal. Ordered quantity, unit price, line total and due date of the line. Source table: PurchaseOrderDetail. Split rationale: Order terms of the line, set when the order is placed. _(requirements: REQ-004-2, REQ-005-2, REQ-006-2, REQ-007-2, REQ-008-2, REQ-009-2)_
- **sat_purchase_order_line_receipt** — on hub_purchase_order_line; payload: ReceivedQty, RejectedQty, StockedQty, ModifiedDate. Cumulative received, rejected and accepted quantities. History is kept so partial deliveries and the quantity received as at a given date can be answered. Source table: PurchaseOrderDetail. Split rationale: Receipt progress changes as deliveries arrive, at a different rate than the order terms. _(requirements: REQ-010-2, REQ-011-2, REQ-012-2, REQ-013-2, REQ-014-2, REQ-015-2, REQ-016-2, REQ-035-2)_
- **sat_ship_method_details** — on hub_ship_method; payload: ShipBase, ShipRate, ModifiedDate. Agreed shipping rates (minimum charge and per-pound rate), with history kept to assess freight against the rates in force at the time. The rowguid replication identifier is left out. Source table: ShipMethod. _(requirements: REQ-023-2, REQ-024-2, REQ-025-2, REQ-026-2, REQ-027-2, REQ-028-2)_

### Hub keys decided before modelling (1)

- **ShipMethod** — key `Name`: the declared natural key, taken as the default of a contested case; the requirements' first choice was `rowguid` (0.05); primary key `ShipMethodID`.

### Source mappings (38)

Where each modelled concept's values come from (ADR-0008). The category is the deterministic confidence tier; `accepted` / `overridden` mark a human decision, `proposed` still awaits one.

- `PurchaseOrderID` → `PurchaseOrderHeader`.`PurchaseOrderID` — exact_name, accepted
- `purchase_order_line_number` → `PurchaseOrderDetail`.`PurchaseOrderDetailID` — comment_grounded, accepted
- `Name` → `ShipMethod`.`Name` — exact_name, accepted
- `AccountNumber` → `Vendor`.`AccountNumber` — exact_name, accepted
- `Name` → `Vendor`.`Name` — exact_name, accepted
- `PurchasingWebServiceURL` → `Vendor`.`PurchasingWebServiceURL` — exact_name, accepted
- `CreditRating` → `Vendor`.`CreditRating` — exact_name, accepted
- `PreferredVendorStatus` → `Vendor`.`PreferredVendorStatus` — exact_name, accepted
- `ActiveFlag` → `Vendor`.`ActiveFlag` — exact_name, accepted
- `ModifiedDate` → `Vendor`.`ModifiedDate` — exact_name, accepted
- `AverageLeadTime` → `ProductVendor`.`AverageLeadTime` — exact_name, accepted
- `StandardPrice` → `ProductVendor`.`StandardPrice` — exact_name, accepted
- `MinOrderQty` → `ProductVendor`.`MinOrderQty` — exact_name, accepted
- `MaxOrderQty` → `ProductVendor`.`MaxOrderQty` — exact_name, accepted
- `ModifiedDate` → `ProductVendor`.`ModifiedDate` — exact_name, accepted
- `LastReceiptCost` → `ProductVendor`.`LastReceiptCost` — exact_name, accepted
- `LastReceiptDate` → `ProductVendor`.`LastReceiptDate` — exact_name, accepted
- `OnOrderQty` → `ProductVendor`.`OnOrderQty` — exact_name, accepted
- `Status` → `PurchaseOrderHeader`.`Status` — exact_name, accepted
- `RevisionNumber` → `PurchaseOrderHeader`.`RevisionNumber` — exact_name, accepted
- `ModifiedDate` → `PurchaseOrderHeader`.`ModifiedDate` — exact_name, accepted
- `OrderDate` → `PurchaseOrderHeader`.`OrderDate` — exact_name, accepted
- `ShipDate` → `PurchaseOrderHeader`.`ShipDate` — exact_name, accepted
- `SubTotal` → `PurchaseOrderHeader`.`SubTotal` — exact_name, accepted
- `TaxAmt` → `PurchaseOrderHeader`.`TaxAmt` — exact_name, accepted
- `Freight` → `PurchaseOrderHeader`.`Freight` — exact_name, accepted
- `TotalDue` → `PurchaseOrderHeader`.`TotalDue` — exact_name, accepted
- `DueDate` → `PurchaseOrderDetail`.`DueDate` — exact_name, accepted
- `OrderQty` → `PurchaseOrderDetail`.`OrderQty` — exact_name, accepted
- `UnitPrice` → `PurchaseOrderDetail`.`UnitPrice` — exact_name, accepted
- `LineTotal` → `PurchaseOrderDetail`.`LineTotal` — exact_name, accepted
- `ReceivedQty` → `PurchaseOrderDetail`.`ReceivedQty` — exact_name, accepted
- `RejectedQty` → `PurchaseOrderDetail`.`RejectedQty` — exact_name, accepted
- `StockedQty` → `PurchaseOrderDetail`.`StockedQty` — exact_name, accepted
- `ModifiedDate` → `PurchaseOrderDetail`.`ModifiedDate` — exact_name, accepted
- `ShipBase` → `ShipMethod`.`ShipBase` — exact_name, accepted
- `ShipRate` → `ShipMethod`.`ShipRate` — exact_name, accepted
- `ModifiedDate` → `ShipMethod`.`ModifiedDate` — exact_name, accepted

## Extends

This is an EXTENSION of an existing vault (`demo/workbench-adventureworks/adventureworks/runs/20261130T013655260990Z`) carrying 25 hub(s), 23 link(s) and 56 satellite(s). Those constructs are unchanged by this run and are deliberately not re-listed below — this record documents the delta only.

103 construct(s) were left untouched and 1 were extended; see `extension-diff.md` for the per-construct detail, including which generated files changed content.


## Alternatives considered

The automated modeler did not record alternative designs. Reviewers should consider whether any object modelled as a hub is better expressed as a link (or vice versa), and whether the satellite splits match the true rate of change of the attributes.

## Consequences

- Positive: every construct is traceable to the specific requirements listed above.
- Neutral: status is Proposed — a human must review and accept this model.

## References

- Source requirement document(s): demo/workbench-adventureworks/adventureworks/inputs/purchasing_requirements.md
- Generated dbt models: 121 raw-vault model(s) + 173 staging model(s) (see `state.artifacts`)
