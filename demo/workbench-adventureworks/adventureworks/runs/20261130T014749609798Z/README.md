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
- `Vendor` → feeds `stg_business_entity_vendor` (expected columns: BUSINESSENTITYID, ACCOUNTNUMBER, NAME, PURCHASINGWEBSERVICEURL, CREDITRATING, PREFERREDVENDORSTATUS, ACTIVEFLAG, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Store` → feeds `stg_business_entity_store` (expected columns: BUSINESSENTITYID, NAME, ROWGUID, MODIFIEDDATE, DEMOGRAPHICS, LOAD_DATETIME, RECORD_SOURCE)
- `SalesPerson` → feeds `stg_business_entity_salesperson` (expected columns: BUSINESSENTITYID, SALESQUOTA, BONUS, COMMISSIONPCT, SALESYTD, SALESLASTYEAR, ROWGUID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesPersonQuotaHistory` → feeds `stg_business_entity_salespersonquotahistory` (expected columns: BUSINESSENTITYID, SALESQUOTA, ROWGUID, MODIFIEDDATE, QUOTADATE, LOAD_DATETIME, RECORD_SOURCE)
- `Address` → feeds `stg_address` (expected columns: ADDRESSID, LOAD_DATETIME, RECORD_SOURCE)
- `AddressType` → feeds `stg_address_type` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `ContactType` → feeds `stg_contact_type` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `PhoneNumberType` → feeds `stg_phone_number_type` (expected columns: PHONENUMBERTYPEID, LOAD_DATETIME, RECORD_SOURCE)
- `CountryRegion` → feeds `stg_country_region` (expected columns: COUNTRYREGIONCODE, LOAD_DATETIME, RECORD_SOURCE)
- `StateProvince` → feeds `stg_state_province` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `Department` → feeds `stg_department` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `Shift` → feeds `stg_shift` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `JobCandidate` → feeds `stg_job_candidate` (expected columns: JOBCANDIDATEID, LOAD_DATETIME, RECORD_SOURCE)
- `Product` → feeds `stg_product` (expected columns: PRODUCTNUMBER, NAME, MAKEFLAG, FINISHEDGOODSFLAG, COLOR, SIZE, WEIGHT, DAYSTOMANUFACTURE, PRODUCTLINE, CLASS, STYLE, MODIFIEDDATE, STANDARDCOST, LISTPRICE, SAFETYSTOCKLEVEL, REORDERPOINT, SELLSTARTDATE, SELLENDDATE, DISCONTINUEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductCategory` → feeds `stg_product_category` (expected columns: NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductSubcategory` → feeds `stg_product_subcategory` (expected columns: NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductModel` → feeds `stg_product_model` (expected columns: NAME, MODIFIEDDATE, CATALOGDESCRIPTION, INSTRUCTIONS, LOAD_DATETIME, RECORD_SOURCE)
- `Culture` → feeds `stg_culture` (expected columns: CULTUREID, NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductDescription` → feeds `stg_product_description` (expected columns: PRODUCTDESCRIPTIONID, DESCRIPTION, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductPhoto` → feeds `stg_product_photo` (expected columns: PRODUCTPHOTOID, THUMBNAILPHOTOFILENAME, LARGEPHOTOFILENAME, MODIFIEDDATE, THUMBNAILPHOTO, LARGEPHOTO, LOAD_DATETIME, RECORD_SOURCE)
- `Illustration` → feeds `stg_illustration` (expected columns: ILLUSTRATIONID, DIAGRAM, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Document` → feeds `stg_document` (expected columns: DOCUMENTNODE, DOCUMENTLEVEL, TITLE, FOLDERFLAG, FILENAME, FILEEXTENSION, REVISION, CHANGENUMBER, STATUS, DOCUMENTSUMMARY, MODIFIEDDATE, DOCUMENT, LOAD_DATETIME, RECORD_SOURCE)
- `UnitMeasure` → feeds `stg_unit_measure` (expected columns: UNITMEASURECODE, NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Location` → feeds `stg_location` (expected columns: NAME, COSTRATE, AVAILABILITY, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ScrapReason` → feeds `stg_scrap_reason` (expected columns: NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `WorkOrder` → feeds `stg_work_order` (expected columns: WORKORDERID, ORDERQTY, STOCKEDQTY, SCRAPPEDQTY, STARTDATE, ENDDATE, DUEDATE, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `TransactionHistory` → feeds `stg_inventory_transaction_transactionhistory` (expected columns: TRANSACTIONID, REFERENCEORDERID, REFERENCEORDERLINEID, TRANSACTIONDATE, TRANSACTIONTYPE, QUANTITY, ACTUALCOST, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `TransactionHistoryArchive` → feeds `stg_inventory_transaction_transactionhistoryarchive` (expected columns: TRANSACTIONID, REFERENCEORDERID, REFERENCEORDERLINEID, TRANSACTIONDATE, TRANSACTIONTYPE, QUANTITY, ACTUALCOST, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductReview` → feeds `stg_product_review` (expected columns: PRODUCTREVIEWID, REVIEWDATE, RATING, COMMENTS, MODIFIEDDATE, REVIEWERNAME, EMAILADDRESS, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderHeader` → feeds `stg_purchase_order` (expected columns: PURCHASEORDERID, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderDetail` → feeds `stg_purchase_order_line` (expected columns: PURCHASEORDERID, PURCHASEORDERDETAILID, LOAD_DATETIME, RECORD_SOURCE)
- `ShipMethod` → feeds `stg_ship_method` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `Customer` → feeds `stg_customer` (expected columns: ACCOUNTNUMBER, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order` (expected columns: SALESORDERNUMBER, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderDetail` → feeds `stg_sales_order_line` (expected columns: SALESORDERID, SALESORDERDETAILID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTerritory` → feeds `stg_sales_territory` (expected columns: NAME, LOAD_DATETIME, RECORD_SOURCE)
- `SalesReason` → feeds `stg_sales_reason` (expected columns: SALESREASONID, LOAD_DATETIME, RECORD_SOURCE)
- `CreditCard` → feeds `stg_credit_card` (expected columns: CARDNUMBER, LOAD_DATETIME, RECORD_SOURCE)
- `SpecialOffer` → feeds `stg_special_offer` (expected columns: SPECIALOFFERID, LOAD_DATETIME, RECORD_SOURCE)
- `Currency` → feeds `stg_currency` (expected columns: CURRENCYCODE, LOAD_DATETIME, RECORD_SOURCE)
- `CurrencyRate` → feeds `stg_currency_rate` (expected columns: FROMCURRENCYCODE, TOCURRENCYCODE, CURRENCYRATEDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTaxRate` → feeds `stg_sales_tax_rate` (expected columns: STATEPROVINCEID, TAXTYPE, LOAD_DATETIME, RECORD_SOURCE)
- `ShoppingCartItem` → feeds `stg_shopping_cart_item` (expected columns: SHOPPINGCARTID, SHOPPINGCARTITEMID, LOAD_DATETIME, RECORD_SOURCE)
- `BusinessEntityAddress` → feeds `stg_business_entity_address` (expected columns: BUSINESSENTITYID, ADDRESSID, ADDRESSTYPEID, LOAD_DATETIME, RECORD_SOURCE)
- `BusinessEntityContact` → feeds `stg_business_entity_contact` (expected columns: BUSINESSENTITYID, PERSONID, CONTACTTYPEID, LOAD_DATETIME, RECORD_SOURCE)
- `PersonPhone` → feeds `stg_business_entity_phone_number_type` (expected columns: BUSINESSENTITYID, PHONENUMBERTYPEID, LOAD_DATETIME, RECORD_SOURCE)
- `Address` → feeds `stg_address_state_province` (expected columns: ADDRESSID, STATEPROVINCEID, LOAD_DATETIME, RECORD_SOURCE)
- `StateProvince` → feeds `stg_state_province_country_region` (expected columns: NAME, COUNTRYREGIONCODE, LOAD_DATETIME, RECORD_SOURCE)
- `EmployeeDepartmentHistory` → feeds `stg_business_entity_department_shift` (expected columns: BUSINESSENTITYID, DEPARTMENTID, SHIFTID, STARTDATE, ENDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `JobCandidate` → feeds `stg_job_candidate_business_entity` (expected columns: JOBCANDIDATEID, BUSINESSENTITYID, LOAD_DATETIME, RECORD_SOURCE)
- `ProductSubcategory` → feeds `stg_product_subcategory_product_category` (expected columns: NAME, PRODUCTCATEGORYID, LOAD_DATETIME, RECORD_SOURCE)
- `Product` → feeds `stg_product_product_subcategory` (expected columns: PRODUCTNUMBER, PRODUCTSUBCATEGORYID, LOAD_DATETIME, RECORD_SOURCE)
- `Product` → feeds `stg_product_product_model` (expected columns: PRODUCTNUMBER, PRODUCTMODELID, LOAD_DATETIME, RECORD_SOURCE)
- `Product` → feeds `stg_product_unit_measure` (expected columns: PRODUCTNUMBER, SIZEUNITMEASURECODE, WEIGHTUNITMEASURECODE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductModelProductDescriptionCulture` → feeds `stg_product_model_product_description_culture` (expected columns: PRODUCTMODELID, PRODUCTDESCRIPTIONID, CULTUREID, LOAD_DATETIME, RECORD_SOURCE)
- `ProductProductPhoto` → feeds `stg_product_product_photo` (expected columns: PRODUCTID, PRODUCTPHOTOID, LOAD_DATETIME, RECORD_SOURCE)
- `ProductModelIllustration` → feeds `stg_product_model_illustration` (expected columns: PRODUCTMODELID, ILLUSTRATIONID, LOAD_DATETIME, RECORD_SOURCE)
- `ProductDocument` → feeds `stg_product_document` (expected columns: PRODUCTID, DOCUMENTNODE, LOAD_DATETIME, RECORD_SOURCE)
- `Document` → feeds `stg_document_business_entity` (expected columns: DOCUMENTNODE, OWNER, LOAD_DATETIME, RECORD_SOURCE)
- `BillOfMaterials` → feeds `stg_product_assembly_component` (expected columns: PRODUCTASSEMBLYID, COMPONENTID, UNITMEASURECODE, STARTDATE, ENDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductInventory` → feeds `stg_product_location` (expected columns: PRODUCTID, LOCATIONID, LOAD_DATETIME, RECORD_SOURCE)
- `WorkOrder` → feeds `stg_work_order_product` (expected columns: WORKORDERID, PRODUCTID, LOAD_DATETIME, RECORD_SOURCE)
- `WorkOrder` → feeds `stg_work_order_scrap_reason` (expected columns: WORKORDERID, SCRAPREASONID, LOAD_DATETIME, RECORD_SOURCE)
- `WorkOrderRouting` → feeds `stg_work_order_product_location` (expected columns: WORKORDERID, PRODUCTID, LOCATIONID, LOAD_DATETIME, RECORD_SOURCE)
- `TransactionHistory` → feeds `stg_inventory_transaction_product` (expected columns: TRANSACTIONID, PRODUCTID, LOAD_DATETIME, RECORD_SOURCE)
- `ProductReview` → feeds `stg_product_review_product` (expected columns: PRODUCTREVIEWID, PRODUCTID, LOAD_DATETIME, RECORD_SOURCE)
- `ProductVendor` → feeds `stg_product_vendor` (expected columns: PRODUCTID, BUSINESSENTITYID, UNITMEASURECODE, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderHeader` → feeds `stg_purchase_order_business_entity_ship_method` (expected columns: PURCHASEORDERID, VENDORID, EMPLOYEEID, SHIPMETHODID, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderDetail` → feeds `stg_purchase_order_line_product` (expected columns: PURCHASEORDERID, PURCHASEORDERDETAILID, PRODUCTID, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderHeader` → feeds `stg_purchase_order_business_entity` (expected columns: PURCHASEORDERID, EMPLOYEEID, LOAD_DATETIME, RECORD_SOURCE)
- `Customer` → feeds `stg_customer_person` (expected columns: ACCOUNTNUMBER, PERSONID, LOAD_DATETIME, RECORD_SOURCE)
- `Customer` → feeds `stg_customer_store` (expected columns: ACCOUNTNUMBER, STOREID, LOAD_DATETIME, RECORD_SOURCE)
- `Customer` → feeds `stg_customer_sales_territory` (expected columns: ACCOUNTNUMBER, TERRITORYID, LOAD_DATETIME, RECORD_SOURCE)
- `Store` → feeds `stg_store_sales_person` (expected columns: BUSINESSENTITYID, SALESPERSONID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_customer` (expected columns: SALESORDERNUMBER, CUSTOMERID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_sales_person` (expected columns: SALESORDERNUMBER, SALESPERSONID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_sales_territory` (expected columns: SALESORDERNUMBER, TERRITORYID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_address` (expected columns: SALESORDERNUMBER, BILLTOADDRESSID, SHIPTOADDRESSID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_ship_method` (expected columns: SALESORDERNUMBER, SHIPMETHODID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_credit_card` (expected columns: SALESORDERNUMBER, CREDITCARDID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_currency_rate` (expected columns: SALESORDERNUMBER, CURRENCYRATEID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderDetail` → feeds `stg_sales_order_line_product_special_offer` (expected columns: SALESORDERID, SALESORDERDETAILID, PRODUCTID, SPECIALOFFERID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeaderSalesReason` → feeds `stg_sales_order_sales_reason` (expected columns: SALESORDERID, SALESREASONID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesPerson` → feeds `stg_sales_person_sales_territory` (expected columns: BUSINESSENTITYID, TERRITORYID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTerritoryHistory` → feeds `stg_sales_territory_assignment` (expected columns: BUSINESSENTITYID, TERRITORYID, STARTDATE, ENDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTerritory` → feeds `stg_sales_territory_country_region` (expected columns: NAME, COUNTRYREGIONCODE, LOAD_DATETIME, RECORD_SOURCE)
- `PersonCreditCard` → feeds `stg_business_entity_credit_card` (expected columns: BUSINESSENTITYID, CREDITCARDID, LOAD_DATETIME, RECORD_SOURCE)
- `SpecialOfferProduct` → feeds `stg_special_offer_product` (expected columns: SPECIALOFFERID, PRODUCTID, LOAD_DATETIME, RECORD_SOURCE)
- `CountryRegionCurrency` → feeds `stg_country_region_currency` (expected columns: COUNTRYREGIONCODE, CURRENCYCODE, LOAD_DATETIME, RECORD_SOURCE)
- `CurrencyRate` → feeds `stg_currency_rate_currency` (expected columns: FROMCURRENCYCODE, TOCURRENCYCODE, CURRENCYRATEDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTaxRate` → feeds `stg_sales_tax_rate_state_province` (expected columns: STATEPROVINCEID, TAXTYPE, LOAD_DATETIME, RECORD_SOURCE)
- `ShoppingCartItem` → feeds `stg_shopping_cart_item_product` (expected columns: SHOPPINGCARTID, SHOPPINGCARTITEMID, PRODUCTID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderDetail` → feeds `stg_sales_order_line_product` (expected columns: SALESORDERID, SALESORDERDETAILID, PRODUCTID, LOAD_DATETIME, RECORD_SOURCE)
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
- `ProductCostHistory` → feeds `stg_product_cost_history` (expected columns: PRODUCTID, ENDDATE, STANDARDCOST, MODIFIEDDATE, STARTDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductListPriceHistory` → feeds `stg_product_list_price_history` (expected columns: PRODUCTID, ENDDATE, LISTPRICE, MODIFIEDDATE, STARTDATE, LOAD_DATETIME, RECORD_SOURCE)
- `WorkOrderRouting` → feeds `stg_work_order_product_location_operation` (expected columns: WORKORDERID, PRODUCTID, LOCATIONID, SCHEDULEDSTARTDATE, SCHEDULEDENDDATE, ACTUALSTARTDATE, ACTUALENDDATE, ACTUALRESOURCEHRS, PLANNEDCOST, ACTUALCOST, MODIFIEDDATE, OPERATIONSEQUENCE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductInventory` → feeds `stg_product_location_inventory` (expected columns: PRODUCTID, LOCATIONID, SHELF, BIN, QUANTITY, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `BillOfMaterials` → feeds `stg_product_assembly_component_details` (expected columns: PRODUCTASSEMBLYID, COMPONENTID, UNITMEASURECODE, PERASSEMBLYQTY, BOMLEVEL, MODIFIEDDATE, STARTDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductProductPhoto` → feeds `stg_product_product_photo_details` (expected columns: PRODUCTID, PRODUCTPHOTOID, PRIMARY, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductVendor` → feeds `stg_product_vendor_terms` (expected columns: PRODUCTID, BUSINESSENTITYID, UNITMEASURECODE, AVERAGELEADTIME, STANDARDPRICE, MINORDERQTY, MAXORDERQTY, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ProductVendor` → feeds `stg_product_vendor_receipt_activity` (expected columns: PRODUCTID, BUSINESSENTITYID, UNITMEASURECODE, LASTRECEIPTCOST, LASTRECEIPTDATE, ONORDERQTY, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderHeader` → feeds `stg_purchase_order_status` (expected columns: PURCHASEORDERID, STATUS, REVISIONNUMBER, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderHeader` → feeds `stg_purchase_order_details` (expected columns: PURCHASEORDERID, ORDERDATE, SHIPDATE, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderHeader` → feeds `stg_purchase_order_amounts` (expected columns: PURCHASEORDERID, SUBTOTAL, TAXAMT, FREIGHT, TOTALDUE, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderDetail` → feeds `stg_purchase_order_line_details` (expected columns: PURCHASEORDERID, PURCHASEORDERDETAILID, DUEDATE, ORDERQTY, UNITPRICE, LINETOTAL, LOAD_DATETIME, RECORD_SOURCE)
- `PurchaseOrderDetail` → feeds `stg_purchase_order_line_receipt` (expected columns: PURCHASEORDERID, PURCHASEORDERDETAILID, RECEIVEDQTY, REJECTEDQTY, STOCKEDQTY, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ShipMethod` → feeds `stg_ship_method_details` (expected columns: NAME, SHIPBASE, SHIPRATE, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Customer` → feeds `stg_customer_details` (expected columns: ACCOUNTNUMBER, CUSTOMERID, ROWGUID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_details` (expected columns: SALESORDERNUMBER, ORDERDATE, DUEDATE, ONLINEORDERFLAG, PURCHASEORDERNUMBER, ACCOUNTNUMBER, COMMENT, ROWGUID, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_status` (expected columns: SALESORDERNUMBER, REVISIONNUMBER, STATUS, SHIPDATE, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_amounts` (expected columns: SALESORDERNUMBER, SUBTOTAL, TAXAMT, FREIGHT, TOTALDUE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeader` → feeds `stg_sales_order_payment` (expected columns: SALESORDERNUMBER, CREDITCARDAPPROVALCODE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderDetail` → feeds `stg_sales_order_line_details` (expected columns: SALESORDERID, SALESORDERDETAILID, CARRIERTRACKINGNUMBER, ORDERQTY, UNITPRICE, UNITPRICEDISCOUNT, LINETOTAL, ROWGUID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTerritory` → feeds `stg_sales_territory_details` (expected columns: NAME, GROUP, ROWGUID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTerritory` → feeds `stg_sales_territory_financials` (expected columns: NAME, SALESYTD, SALESLASTYEAR, COSTYTD, COSTLASTYEAR, LOAD_DATETIME, RECORD_SOURCE)
- `SalesReason` → feeds `stg_sales_reason_details` (expected columns: SALESREASONID, NAME, REASONTYPE, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `CreditCard` → feeds `stg_credit_card_details` (expected columns: CARDNUMBER, CARDTYPE, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `CreditCard` → feeds `stg_credit_card_sensitive` (expected columns: CARDNUMBER, EXPMONTH, EXPYEAR, LOAD_DATETIME, RECORD_SOURCE)
- `SpecialOffer` → feeds `stg_special_offer_details` (expected columns: SPECIALOFFERID, DESCRIPTION, TYPE, CATEGORY, MINQTY, MAXQTY, ROWGUID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SpecialOffer` → feeds `stg_special_offer_discount` (expected columns: SPECIALOFFERID, DISCOUNTPCT, LOAD_DATETIME, RECORD_SOURCE)
- `SpecialOffer` → feeds `stg_special_offer_validity` (expected columns: SPECIALOFFERID, STARTDATE, ENDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `Currency` → feeds `stg_currency_details` (expected columns: CURRENCYCODE, NAME, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `CurrencyRate` → feeds `stg_currency_rate_details` (expected columns: FROMCURRENCYCODE, TOCURRENCYCODE, CURRENCYRATEDATE, AVERAGERATE, ENDOFDAYRATE, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTaxRate` → feeds `stg_sales_tax_rate_details` (expected columns: STATEPROVINCEID, TAXTYPE, NAME, TAXRATE, ROWGUID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `ShoppingCartItem` → feeds `stg_shopping_cart_item_details` (expected columns: SHOPPINGCARTID, SHOPPINGCARTITEMID, QUANTITY, DATECREATED, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesTerritoryHistory` → feeds `stg_sales_territory_assignment_details` (expected columns: BUSINESSENTITYID, TERRITORYID, ROWGUID, MODIFIEDDATE, STARTDATE, LOAD_DATETIME, RECORD_SOURCE)
- `PersonCreditCard` → feeds `stg_business_entity_credit_card_details` (expected columns: BUSINESSENTITYID, CREDITCARDID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SpecialOfferProduct` → feeds `stg_special_offer_product_details` (expected columns: SPECIALOFFERID, PRODUCTID, ROWGUID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `CountryRegionCurrency` → feeds `stg_country_region_currency_details` (expected columns: COUNTRYREGIONCODE, CURRENCYCODE, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)
- `SalesOrderHeaderSalesReason` → feeds `stg_sales_order_sales_reason_details` (expected columns: SALESORDERID, SALESREASONID, MODIFIEDDATE, LOAD_DATETIME, RECORD_SOURCE)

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
