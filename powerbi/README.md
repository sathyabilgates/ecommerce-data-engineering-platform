# Power BI Analytics Layer

## Overview

The reporting layer provides business analytics
using Snowflake reporting views and Power BI.

## Report Pages

1. Executive Overview
2. Sales and Products Analytics
3. Customer Analytics
4. Payment Analytics
5. Delivery Analytics

## Semantic Model

- Fact constellation schema
- 8 business dimension tables
- 4 fact tables
- 86 exported DAX measures
- 17 business relationships
- 12 automatic date relationships

## Repository Structure

| Folder | Description |
|---|---|
| dax | DAX measure references and metadata |
| model | Semantic model and relationships |
| screenshots | Dashboard and model screenshots |
| service | Refresh configuration reference |

## Data Source

Power BI consumes Snowflake REPORTING views
through a dedicated BI warehouse and BI role.

## Refresh Strategy

- Upstream CDC automation: 06:00 IST
- Power BI scheduled refresh: reported 07:00 IST
- Refresh frequency: Daily
- Manual refresh verified on December 12, 2026

The schedules are independent. Successful upstream
completion is not currently a mandatory prerequisite
for Power BI scheduled refresh.

## Security

- Dedicated Snowflake BI role
- Dedicated BI warehouse
- No credentials included in this documentation
- Original PBIX file excluded from the public repository
- Raw metadata exports excluded

## Validation

Dashboard availability and manual refresh were verified.
The exported measures passed structural validation.
Business relationships were exported from the existing model.

Fresh deployment and independent measure-count verification
remain outside the completed validation scope.

Public screenshot and sensitive-content review are required
before publishing the repository.
