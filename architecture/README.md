# End-to-End Data Engineering Architecture

## Data Flow

MySQL Source Database
    |
    v
Python Extraction and Validation
    |
    v
Azure ADLS Gen2
    |
    v
Azure Data Factory
    |
    v
Snowflake Staging and CDC
    |
    v
Processed Layer
    |
    v
Curated Dimensions and Facts
    |
    v
Reporting Views
    |
    v
Power BI Analytics

## Architecture Features

- Initial batch ingestion
- Trigger-based CDC
- Incremental processing
- Retry and recovery
- Data quality validation
- Cross-system reconciliation
- Azure Key Vault integration
- Role-based access control
- Scheduled automation
- Health monitoring

This is a logical architecture reference.
