# E-Commerce End-to-End Data Engineering Platform

## Project Overview

An end-to-end data engineering portfolio project
implementing batch ingestion, incremental change
data capture, cloud integration, data warehousing,
automated monitoring and business intelligence.

The platform integrates MySQL, Python, Azure,
Snowflake and Power BI.

## Technology Stack

| Technology | Purpose |
|---|---|
| MySQL | Transactional source database |
| Python | Data generation, validation and orchestration |
| Azure ADLS Gen2 | Cloud data storage |
| Azure Data Factory | Data integration pipelines |
| Azure Key Vault | Secure configuration management |
| Snowflake | Cloud data warehouse |
| SQL | Data transformation and validation |
| Power BI | Business intelligence and analytics |
| Windows Task Scheduler | Daily automation |
| Ubuntu WSL | Execution environment |
| Git and GitHub | Version control |

## System Architecture

MySQL → Python → Azure ADLS Gen2 → Azure Data Factory
→ Snowflake → Power BI

[View Architecture Documentation](architecture/README.md)

## Key Features

- Initial batch data ingestion
- Trigger-based change data capture
- Incremental batch processing
- Insert, update and delete event capture
- Batch acknowledgement and receipt verification
- Retry and recovery mechanisms
- Data quality validation
- Cross-system reconciliation
- Slowly changing dimension processing
- Dimensional data modeling
- Role-based access control
- Key-pair authentication
- Azure Key Vault integration
- Automated pipeline execution
- Pipeline health monitoring
- Interactive business intelligence dashboards

## Source Database

The MySQL source contains six business tables:

- Customers
- Products
- Orders
- Order Items
- Payments
- Delivery

The CDC implementation includes four control and
tracking tables, 18 triggers and eight procedures.

## Initial Dataset

| Entity | Initial Records |
|---|---:|
| Customers | 2,000 |
| Products | 500 |
| Orders | 10,000 |
| Order Items | 19,843 |
| Payments | 10,000 |
| Delivery | 10,000 |
| Total | 52,343 |

These counts represent the initial generated dataset,
not the current live database.

## Azure Data Integration

- 4 Azure Data Factory pipelines
- 32 datasets
- 6 linked services
- 6 ADLS storage containers
- Managed identity and Key Vault integration

The repository contains sanitized configuration
references rather than directly deployable templates.

## Snowflake Data Warehouse

The documented warehouse scope includes:

- 11 schemas
- 58 tables
- 65 views
- 32 stored procedures
- 7 sequences
- Dedicated ETL and BI warehouses
- Dedicated service roles

The warehouse supports CDC processing, curated
dimensions, fact tables and reporting views.

## Power BI Analytics

The semantic model uses a fact constellation schema.

- 8 dimension tables
- 4 fact tables
- 86 exported DAX measures
- 29 exported relationships
- 5 interactive report pages

### Executive Overview

![Executive Overview](powerbi/screenshots/01_executive_overview.png)

### Sales and Products Analytics

![Sales Analytics](powerbi/screenshots/02_sales_products_analytics.png)

### Customer Analytics

![Customer Analytics](powerbi/screenshots/03_customer_analytics.png)

### Payment Analytics

![Payment Analytics](powerbi/screenshots/04_payment_analytics.png)

### Delivery Analytics

![Delivery Analytics](powerbi/screenshots/05_delivery_analytics.png)

### Semantic Data Model

![Data Model](powerbi/screenshots/06_data_model.png)

## Automation Strategy

| Process | Schedule |
|---|---|
| CDC and curated processing | Daily 06:00 IST |
| Power BI refresh | Reported daily 07:00 IST |

The existing upstream automation uses Windows Task
Scheduler, Ubuntu WSL and Python orchestration.

## Verified Operational Results

Verification date: December 12, 2026.

| Metric | Result |
|---|---|
| Automation exit code | 0 |
| Curated ADF pipeline | Succeeded |
| Health checks passed | 13 |
| Warnings | 0 |
| Critical findings | 0 |
| Reconciled MySQL batches | 34 |
| Reconciled Snowflake batches | 34 |
| Missing batches | 0 |
| Extra batches | 0 |
| Mismatched batches | 0 |
| Duplicate events | 0 |
| Overall health | HEALTHY |
| Power BI manual refresh | Succeeded |

These results represent a historical operational
snapshot. The latest run had no pending CDC events.

## Repository Structure

| Directory | Description |
|---|---|
| mysql | Source database and CDC SQL |
| python | Data engineering and orchestration |
| azure | Sanitized Azure configuration |
| snowflake | Warehouse SQL and security references |
| powerbi | DAX, semantic model and dashboards |
| automation | Scheduler and automation references |
| monitoring | Pipeline health documentation |
| architecture | End-to-end architecture |

## Project Documentation

- [MySQL](mysql/README.md)
- [Azure](azure/README.md)
- [Snowflake](snowflake/README.md)
- [Power BI](powerbi/README.md)
- [Automation](automation/README.md)
- [Monitoring](monitoring/README.md)
- [Architecture](architecture/README.md)

## Security Considerations

The public repository is intended to exclude:

- Passwords and access tokens
- Private keys and certificates
- Production environment configuration
- Raw database records
- Runtime logs and backups
- Original Power BI PBIX files

Environment-specific configuration must be supplied
securely before adapting the project for execution.

## Known Limitations

- Fresh environment deployment is not yet validated.
- SQL and cloud configuration exports are references.
- Some legacy Azure linked services remain.
- Snowflake test procedures have external schema dependencies.
- Latest automation verification covered the idle CDC path.
- Local automation depends on Windows and WSL availability.
- Power BI refresh and upstream processing are independent.

## Future Enhancements

- Cloud-native orchestration
- Event-driven Power BI refresh
- Infrastructure as code
- Automated deployment testing
- CI/CD integration

## Author

Sathya

Data Engineering Portfolio Project
