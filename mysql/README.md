# MySQL Source and CDC Layer

## Overview

The MySQL layer provides the transactional source
database and trigger-based Change Data Capture (CDC)
for the E-Commerce Data Engineering Platform.

## Components

- 6 source tables
- 4 CDC control tables
- 18 INSERT, UPDATE and DELETE triggers
- 8 CDC stored procedures
- Batch lifecycle management
- Watermark tracking
- Retry and failure auditing

## Deployment Order

Run the following scripts in order on a fresh,
isolated MySQL 8.4 instance.

1. ddl/00_create_databases.sql
2. ddl/01_source_tables.sql
3. cdc/02_cdc_tables.sql
4. cdc/03_cdc_triggers.sql
5. procedures/04_cdc_procedures.sql
6. cdc/05_initialize_watermarks.sql

## Security

- No database records are included in the SQL dumps.
- Environment-specific DEFINER clauses were removed.
- Stored procedures retain SQL SECURITY INVOKER.
- Trigger definers require appropriate CDC privileges.
- Use a dedicated, least-privilege deployment account.
- Do not commit credentials or customer records.

## Deployment Notes

These scripts are intended for fresh installations.
They are not migration scripts and are not designed
for repeated execution against existing databases.

Do not execute them against the live project database.

## Validation Status

Static object-count and deployment metadata checks
have passed.

Fresh-install runtime testing and downstream CDC
integration verification are pending.
