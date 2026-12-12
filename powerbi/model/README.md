# Power BI Semantic Model

## Architecture

The model uses a fact constellation schema.
Multiple fact tables share conformed dimensions.

## Dimension Tables

- DIM_COURIER
- DIM_CUSTOMER
- DIM_DATE
- DIM_DELIVERY_STATUS
- DIM_ORDER_STATUS
- DIM_PAYMENT_METHOD
- DIM_PAYMENT_STATUS
- DIM_PRODUCT

## Fact Tables

- FACT_DELIVERY
- FACT_ORDERS
- FACT_PAYMENTS
- FACT_SALES

## Business Relationships

| Fact | Foreign Key | Dimension | Key | Active |
|---|---|---|---|---|
| FACT_DELIVERY | COURIER_KEY | DIM_COURIER | COURIER_KEY | true |
| FACT_DELIVERY | CUSTOMER_KEY | DIM_CUSTOMER | CUSTOMER_KEY | true |
| FACT_DELIVERY | DELIVERY_DATE_KEY | DIM_DATE | DATE_KEY | false |
| FACT_DELIVERY | ORDER_DATE_KEY | DIM_DATE | DATE_KEY | true |
| FACT_DELIVERY | DELIVERY_STATUS_KEY | DIM_DELIVERY_STATUS | DELIVERY_STATUS_KEY | true |
| FACT_ORDERS | CUSTOMER_KEY | DIM_CUSTOMER | CUSTOMER_KEY | true |
| FACT_ORDERS | ORDER_DATE_KEY | DIM_DATE | DATE_KEY | true |
| FACT_ORDERS | ORDER_STATUS_KEY | DIM_ORDER_STATUS | ORDER_STATUS_KEY | true |
| FACT_PAYMENTS | CUSTOMER_KEY | DIM_CUSTOMER | CUSTOMER_KEY | true |
| FACT_PAYMENTS | PAYMENT_DATE_KEY | DIM_DATE | DATE_KEY | false |
| FACT_PAYMENTS | ORDER_DATE_KEY | DIM_DATE | DATE_KEY | true |
| FACT_PAYMENTS | PAYMENT_METHOD_KEY | DIM_PAYMENT_METHOD | PAYMENT_METHOD_KEY | true |
| FACT_PAYMENTS | PAYMENT_STATUS_KEY | DIM_PAYMENT_STATUS | PAYMENT_STATUS_KEY | true |
| FACT_SALES | CUSTOMER_KEY | DIM_CUSTOMER | CUSTOMER_KEY | true |
| FACT_SALES | ORDER_DATE_KEY | DIM_DATE | DATE_KEY | true |
| FACT_SALES | ORDER_STATUS_KEY | DIM_ORDER_STATUS | ORDER_STATUS_KEY | true |
| FACT_SALES | PRODUCT_KEY | DIM_PRODUCT | PRODUCT_KEY | true |

## Relationship Design

- All 29 exported relationships are many-to-one.
- All use single-direction cross-filtering.
- 17 business relationships.
- 12 automatic date relationships.
- 27 active and 2 inactive relationships.
- Order date is the active date path for facts.
- Payment and delivery date paths are inactive.
- USERELATIONSHIP can support alternate date analysis.

Automatic date table identifiers are omitted
from the public relationship reference.

## DAX Measures

86 exported measures are documented in the dax folder.
The measure export is a reference, not a deployment script.

## Future Improvement

Evaluate disabling Auto Date/Time in an isolated
development copy after checking visual dependencies.
The existing working model remains unchanged.
