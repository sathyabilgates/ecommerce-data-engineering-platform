# Snowflake Data Warehouse

## Overview

Snowflake is the analytical warehouse for the
E-Commerce Data Engineering Platform.

The implementation supports initial ingestion,
incremental CDC processing, data quality validation,
curated transformations and Power BI reporting.

## Exported inventory

- 11 schemas
- 58 tables
- 65 views
- 32 stored procedures
- 7 sequences
- 2 virtual warehouses
- 3 project-specific security roles

## Schema responsibilities

| Schema | Responsibility |
|---|---|
| STAGING | Initial staging tables |
| PROCESSED | Processed source data |
| KEY_MAPPING | Source key mapping |
| CDC | Change data capture processing |
| CURATED | Analytical dimensions and facts |
| ETL | Data transformation procedures |
| AUDIT | Pipeline audit and logging |
| DATA_QUALITY | Data validation |
| ORCHESTRATION | Processing coordination |
| REPORTING | Power BI reporting views |
| PUBLIC | Default schema |

## Security architecture

- ECOMMERCE_ETL_ROLE: ADF processing access.
- ECOMMERCE_PYTHON_ROLE: CDC verification access.
- ECOMMERCE_BI_ROLE: Reporting access.
- Dedicated ETL and BI virtual warehouses.
- Service identities use key-pair authentication.
- Azure storage integration uses environment placeholders.

Grant reference files exclude out-of-scope objects,
including backup schemas. They are not executable
grant scripts or a certified least-privilege policy.

## Deployment safety

SQL exports are reference-only files with .sql.txt
extensions. They contain CREATE OR REPLACE statements
and must not be executed against an existing database.

No source table records or raw security metadata
are included.

Deployment requires dependency ordering, environment
configuration, security review and isolated testing.

## Known limitations

CDC_TEST_TARGET is referenced by:

- CDC.VW_CDC_COLUMN_MAPPING
- CDC.SP_PROCESS_CDC_TEST_BATCH
- CDC.SP_PROCESS_CDC_TEST_BATCH_V2

The testing schema is not included in this export.
Production dependency resolution is pending.

Database-level future grants, named stages and named
file formats returned zero rows during inventory.

The original schema exports passed object count and
checksum verification. Sanitization is pattern-based
and does not guarantee that all sensitive information
has been removed.

Fresh installation and end-to-end validation are
pending.
