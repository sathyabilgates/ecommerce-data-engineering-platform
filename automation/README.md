# Pipeline Automation

## Configuration

- Scheduler: Windows Task Scheduler
- Environment: Ubuntu WSL
- Schedule: Daily at 06:00 IST
- Task: Ecommerce_CDC_Daily_Automation

## Execution Workflow

1. MySQL connectivity check
2. CDC batch processing
3. Curated ADF pipeline execution
4. Pipeline health monitoring

## Verified Execution

December 12, 2026:

- CDC: NO_PENDING_EVENTS
- Curated pipeline: Succeeded
- Health checks: 13 passed
- Final exit code: 0
- Duration: 150 seconds

## Limitations

- Requires Windows and WSL availability.
- Power BI refresh runs independently.
- Latest test verified the idle CDC path.
- Fresh deployment is not validated.

The shell script is provided as a reference.
Review paths and configuration before execution.
