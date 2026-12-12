#!/usr/bin/env bash

set -Eeuo pipefail
umask 077

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
BASE_DIR="$PROJECT_DIR/incremental"

PYTHON="$PROJECT_DIR/venv_stable/bin/python"

CDC_SCRIPT="$BASE_DIR/run_cdc_pipeline.py"
CURATED_SCRIPT="$BASE_DIR/run_curated_pipeline.py"
HEALTH_SCRIPT="$BASE_DIR/monitoring/check_pipeline_health.py"

LOG_DIR="$BASE_DIR/logs/automation"
HEALTH_LOG_DIR="$BASE_DIR/logs/health"

mkdir -p "$LOG_DIR" "$HEALTH_LOG_DIR"

TIMESTAMP=$(date '+%Y%m%d_%H%M%S')

CDC_LOG="$LOG_DIR/cdc_${TIMESTAMP}_$$.log"
CURATED_LOG="$LOG_DIR/curated_${TIMESTAMP}_$$.log"
HEALTH_LOG="$HEALTH_LOG_DIR/monitor_${TIMESTAMP}_$$.log"
SUMMARY_LOG="$HEALTH_LOG_DIR/summary_${TIMESTAMP}_$$.log"

cd "$PROJECT_DIR"

# Prevent overlapping scheduled executions.

exec 9>"$BASE_DIR/automation/.daily_cdc.lock"

if ! flock -n 9; then

    echo "ERROR: Automation already running"
    exit 20

fi

# Remove inherited CDC test controls.

for variable in ${!CDC_TEST_@}; do

    unset "$variable"

done

export PYTHONUNBUFFERED=1

# ====================================
# Phase 1: CDC execution
# ====================================

run_cdc() {

    echo "===================================="
    echo "ECOMMERCE CDC AUTOMATION"
    echo "Started: $(date -Is)"
    echo "===================================="

    if [ ! -x "$PYTHON" ]; then

        echo "ERROR: Python unavailable"
        return 10

    fi

    if [ ! -f "$CDC_SCRIPT" ]; then

        echo "ERROR: CDC script unavailable"
        return 11

    fi

    if ! systemctl is-active --quiet mysql; then

        echo "ERROR: MySQL service is not running"
        return 12

    fi

    echo "MySQL service: ACTIVE"

    "$PYTHON" -u "$CDC_SCRIPT" < /dev/null
}

CDC_RC=0

if run_cdc > "$CDC_LOG" 2>&1; then

    echo "CDC AUTOMATION: SUCCESS" >> "$CDC_LOG"

else

    CDC_RC=$?

    echo "CDC AUTOMATION: FAILED" >> "$CDC_LOG"

fi

echo "Completed: $(date -Is)" >> "$CDC_LOG"
echo "Exit code: $CDC_RC" >> "$CDC_LOG"

# ====================================
# Phase 2: Curated execution
# ====================================

CURATED_RC=0
CURATED_STATUS="NOT_STARTED"

if [ "$CDC_RC" -ne 0 ]; then

    CURATED_RC=99
    CURATED_STATUS="SKIPPED"

    echo "CURATED SKIPPED: CDC execution failed" \
        > "$CURATED_LOG"

elif [ ! -f "$CURATED_SCRIPT" ]; then

    CURATED_RC=11
    CURATED_STATUS="FAILED"

    echo "ERROR: Curated script unavailable" \
        > "$CURATED_LOG"

else

    if "$PYTHON" -u "$CURATED_SCRIPT" \
        < /dev/null > "$CURATED_LOG" 2>&1; then

        CURATED_RC=0
        CURATED_STATUS="SUCCESS"

    else

        CURATED_RC=$?
        CURATED_STATUS="FAILED"

    fi

fi

echo "Curated status: $CURATED_STATUS" >> "$CURATED_LOG"
echo "Completed: $(date -Is)" >> "$CURATED_LOG"
echo "Exit code: $CURATED_RC" >> "$CURATED_LOG"

# ====================================
# Phase 3: Health monitoring
# ====================================

HEALTH_RC=0

if [ ! -f "$HEALTH_SCRIPT" ]; then

    echo "ERROR: Health script unavailable" \
        > "$HEALTH_LOG"

    HEALTH_RC=2

elif [ ! -x "$PYTHON" ]; then

    echo "ERROR: Python unavailable" \
        > "$HEALTH_LOG"

    HEALTH_RC=2

else

    if "$PYTHON" -u "$HEALTH_SCRIPT" \
        < /dev/null > "$HEALTH_LOG" 2>&1; then

        HEALTH_RC=0

    else

        HEALTH_RC=$?

    fi

fi

# ====================================
# Phase 4: Final execution summary
# ====================================

if [ "$CDC_RC" -ne 0 ] || \
   [ "$CURATED_RC" -ne 0 ]; then

    OVERALL_STATUS="CRITICAL"
    FINAL_RC=2

elif [ "$HEALTH_RC" -eq 0 ]; then

    OVERALL_STATUS="HEALTHY"
    FINAL_RC=0

elif [ "$HEALTH_RC" -eq 1 ]; then

    OVERALL_STATUS="WARNING"
    FINAL_RC=1

else

    OVERALL_STATUS="CRITICAL"
    FINAL_RC=2

fi

{
    echo "===================================="
    echo "ECOMMERCE DAILY EXECUTION SUMMARY"
    echo "===================================="
    echo "Completed: $(date -Is)"
    echo "CDC Exit Code: $CDC_RC"
    echo "Curated Exit Code: $CURATED_RC"
    echo "Curated Status: $CURATED_STATUS"
    echo "Health Exit Code: $HEALTH_RC"
    echo "Overall Status: $OVERALL_STATUS"
    echo "CDC Log: $CDC_LOG"
    echo "Curated Log: $CURATED_LOG"
    echo "Health Log: $HEALTH_LOG"
    echo "Final Exit Code: $FINAL_RC"
    echo "===================================="

} > "$SUMMARY_LOG"

cat "$SUMMARY_LOG"

exit "$FINAL_RC"
