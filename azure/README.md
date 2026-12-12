# Azure Data Engineering Layer

## Overview

Azure provides cloud storage, data ingestion,
pipeline orchestration and secret management
for the E-Commerce Data Engineering Platform.

## Azure Services

- Azure Data Lake Storage Gen2
- Azure Data Factory
- Azure Key Vault
- Azure Monitor Action Group

## ADLS Containers

| Container | Intended purpose |
|---|---|
| raw | Source data |
| processed | Validated data |
| incremental | CDC batch files |
| rejected | Invalid records |
| stage | Snowflake ingestion staging |
| logs | Operational logs |

## ADF Pipelines

- PL_ECOMMERCE_TO_SNOWFLAKE
- PL_ECOMMERCE_KEY_MAPPING
- PL_ECOMMERCE_CDC_INCREMENTAL
- PL_ECOMMERCE_CURATED_INCREMENTAL

## Exported Components

- 4 pipelines
- 32 datasets
- 6 linked services
- No named ADF triggers exported
- No custom integration runtimes exported

## Security

- HTTPS-only storage configuration
- Minimum TLS version 1.2
- Public blob access disabled
- Secure linked services available
- Azure Key Vault secret references
- Credential values must not be committed

Both original and secure linked services exist.
Some datasets still reference original services.

## Repository Structure

- adf/pipelines/
- adf/datasets/
- adf/linked_services/
- adls/storage_configuration.json

## Deployment Notes

These files are sanitized portfolio references,
not directly deployable ARM templates.

Configure environment-specific values and
authentication before deployment.

Do not deploy redacted configurations directly
to an existing production Data Factory.

## Validation Status

JSON parsing and object counts verified.
Automated credential redaction applied.

Manual secret review and end-to-end runtime
verification are pending.
