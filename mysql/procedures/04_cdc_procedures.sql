-- Fresh installation only.
-- Deploy using an authorized MySQL account.
USE `ecommerce_cdc`;

-- MySQL dump 10.13  Distrib 8.4.13, for Linux (x86_64)
--

-- ------------------------------------------------------


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Dumping routines for database 'ecommerce_cdc'
--

/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
CREATE PROCEDURE `sp_acknowledge_cdc_batch`(
    IN p_batch_id VARCHAR(100)
)
    SQL SECURITY INVOKER
main: BEGIN

    DECLARE v_status VARCHAR(30) DEFAULT NULL;
    DECLARE v_expected BIGINT DEFAULT 0;
    DECLARE v_actual BIGINT DEFAULT 0;
    DECLARE v_processing BIGINT DEFAULT 0;
    DECLARE v_missing BIGINT DEFAULT 0;
    DECLARE v_updated BIGINT DEFAULT 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT batch_status, total_events
    INTO v_status, v_expected
    FROM cdc_batch_control
    WHERE batch_id = p_batch_id
    FOR UPDATE;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch not found';
    END IF;

    IF v_status = 'SUCCESS' THEN

        COMMIT;

        SELECT p_batch_id AS BATCH_ID,
               'ALREADY_PROCESSED' AS STATUS;

        LEAVE main;

    END IF;

    IF v_status <> 'LOADING' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch must be in LOADING status';
    END IF;

    SELECT
        COUNT(*),
        COALESCE(SUM(processing_status = 'PROCESSING'), 0)
    INTO v_actual, v_processing
    FROM cdc_change_log
    WHERE batch_id = p_batch_id;

    IF v_expected = 0
       OR v_actual <> v_expected
       OR v_processing <> v_expected THEN

        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch event count mismatch';

    END IF;

    SELECT COUNT(*)
    INTO v_missing
    FROM cdc_change_log c
    LEFT JOIN cdc_watermark_control w
        ON c.table_name = w.table_name
    WHERE c.batch_id = p_batch_id
    AND w.table_name IS NULL;

    IF v_missing > 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Watermark configuration missing';
    END IF;

    UPDATE cdc_watermark_control w
    JOIN (
        SELECT
            table_name,
            MAX(event_id) AS max_event_id,
            MAX(event_timestamp) AS max_event_time,
            COUNT(*) AS event_count
        FROM cdc_change_log
        WHERE batch_id = p_batch_id
        GROUP BY table_name
    ) c
    ON w.table_name = c.table_name
    SET
        w.last_successful_batch_id = p_batch_id,

        w.last_processed_event_id =
            GREATEST(
                w.last_processed_event_id,
                c.max_event_id
            ),

        w.last_processed_timestamp =
            GREATEST(
                COALESCE(
                    w.last_processed_timestamp,
                    c.max_event_time
                ),
                c.max_event_time
            ),

        w.total_processed_events =
            w.total_processed_events + c.event_count,

        w.last_successful_load_at =
            CURRENT_TIMESTAMP(6);

    UPDATE cdc_change_log
    SET
        processing_status = 'PROCESSED',
        processed_at = CURRENT_TIMESTAMP(6),
        error_message = NULL
    WHERE batch_id = p_batch_id
    AND processing_status = 'PROCESSING';

    SET v_updated = ROW_COUNT();

    IF v_updated <> v_expected THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Acknowledgement count mismatch';
    END IF;

    UPDATE cdc_batch_control
    SET
        batch_status = 'SUCCESS',
        completed_at = CURRENT_TIMESTAMP(6),
        error_message = NULL
    WHERE batch_id = p_batch_id;

    COMMIT;

    SELECT
        p_batch_id AS BATCH_ID,
        v_updated AS PROCESSED_EVENTS,
        'SUCCESS' AS STATUS;

END ;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
CREATE PROCEDURE `sp_create_cdc_batch`()
    SQL SECURITY INVOKER
BEGIN

    DECLARE v_batch_id VARCHAR(100);
    DECLARE v_total BIGINT DEFAULT 0;
    DECLARE v_insert BIGINT DEFAULT 0;
    DECLARE v_update BIGINT DEFAULT 0;
    DECLARE v_delete BIGINT DEFAULT 0;
    DECLARE v_min BIGINT;
    DECLARE v_max BIGINT;
    DECLARE v_lock INT DEFAULT 0;
    DECLARE v_active BIGINT DEFAULT 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;

        IF v_lock = 1 THEN
            DO RELEASE_LOCK('ecommerce_cdc_batch_lock');
        END IF;

        RESIGNAL;
    END;

    SELECT GET_LOCK(
        'ecommerce_cdc_batch_lock', 10
    ) INTO v_lock;

    IF COALESCE(v_lock, 0) <> 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Unable to acquire CDC batch lock';
    END IF;

    START TRANSACTION;

    SELECT COUNT(*)
    INTO v_active
    FROM cdc_batch_control
    WHERE batch_status <> 'SUCCESS';

    IF v_active > 0 THEN

        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Existing batch requires completion or recovery';

    END IF;

    SET v_batch_id = CONCAT('BATCH_', UUID());

    INSERT INTO cdc_batch_control (
        batch_id,
        batch_status
    )
    VALUES (
        v_batch_id,
        'CREATED'
    );

    UPDATE cdc_change_log
    SET
        batch_id = v_batch_id,
        processing_status = 'PROCESSING'
    WHERE processing_status = 'PENDING'
    AND batch_id IS NULL;

    SET v_total = ROW_COUNT();

    IF v_total = 0 THEN

        ROLLBACK;

        SELECT 'NO_PENDING_EVENTS' AS STATUS;

    ELSE

        SELECT
            COALESCE(SUM(operation_type = 'INSERT'), 0),
            COALESCE(SUM(operation_type = 'UPDATE'), 0),
            COALESCE(SUM(operation_type = 'DELETE'), 0),
            MIN(event_id),
            MAX(event_id)
        INTO
            v_insert,
            v_update,
            v_delete,
            v_min,
            v_max
        FROM cdc_change_log
        WHERE batch_id = v_batch_id;

        UPDATE cdc_batch_control
        SET
            total_events = v_total,
            insert_events = v_insert,
            update_events = v_update,
            delete_events = v_delete,
            min_event_id = v_min,
            max_event_id = v_max
        WHERE batch_id = v_batch_id;

        COMMIT;

        SELECT
            v_batch_id AS BATCH_ID,
            v_total AS TOTAL_EVENTS,
            v_insert AS INSERT_EVENTS,
            v_update AS UPDATE_EVENTS,
            v_delete AS DELETE_EVENTS,
            'CREATED' AS STATUS;

    END IF;

    DO RELEASE_LOCK('ecommerce_cdc_batch_lock');

END ;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
CREATE PROCEDURE `sp_fail_cdc_batch`(
    IN p_batch_id VARCHAR(100),
    IN p_error_message TEXT
)
    SQL SECURITY INVOKER
BEGIN

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    UPDATE cdc_batch_control
    SET
        batch_status = 'FAILED',
        error_message = p_error_message,
        completed_at = CURRENT_TIMESTAMP(6)
    WHERE batch_id = p_batch_id
    AND batch_status IN (
        'CREATED', 'EXTRACTED',
        'UPLOADED', 'LOADING'
    );

    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid batch or batch status';
    END IF;

    UPDATE cdc_change_log
    SET
        processing_status = 'FAILED',
        error_message = p_error_message
    WHERE batch_id = p_batch_id
    AND processing_status = 'PROCESSING';

    COMMIT;

    SELECT p_batch_id AS BATCH_ID,
           'FAILED' AS STATUS;

END ;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
CREATE PROCEDURE `sp_finalize_adf_retry`(
    IN p_batch_id VARCHAR(100),
    IN p_attempt_number INT,
    IN p_adf_run_id VARCHAR(100),
    IN p_final_status VARCHAR(30),
    IN p_error_message TEXT
)
    SQL SECURITY INVOKER
BEGIN

    DECLARE v_valid_batch INT DEFAULT 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    IF p_final_status IS NULL
       OR p_final_status NOT IN (
           'SUCCESS',
           'FAILED',
           'RECOVERY_REQUIRED'
       ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid retry final status';
    END IF;

    IF p_adf_run_id IS NULL
       OR TRIM(p_adf_run_id) = '' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid ADF Run ID';
    END IF;

    START TRANSACTION;

    SELECT COUNT(*)
    INTO v_valid_batch
    FROM cdc_batch_control
    WHERE batch_id = p_batch_id
      AND retry_count = p_attempt_number
      AND adf_run_id = p_adf_run_id
      AND (
          (p_final_status = 'SUCCESS'
           AND batch_status = 'SUCCESS')
          OR
          (p_final_status IN (
              'FAILED',
              'RECOVERY_REQUIRED'
           )
           AND batch_status IN (
               'LOADING',
               'FAILED'
           ))
      )
    FOR UPDATE;

    IF v_valid_batch <> 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch finalization state mismatch';
    END IF;

    UPDATE cdc_retry_audit
    SET retry_status = p_final_status,
        failure_reason = CASE
            WHEN p_error_message IS NULL
                 OR TRIM(p_error_message) = ''
            THEN failure_reason
            ELSE CONCAT_WS(
                ' | ',
                failure_reason,
                p_error_message
            )
        END,
        completed_at = CASE
            WHEN p_final_status = 'RECOVERY_REQUIRED'
            THEN NULL
            ELSE CURRENT_TIMESTAMP(6)
        END
    WHERE batch_id = p_batch_id
      AND attempt_number = p_attempt_number
      AND new_adf_run_id = p_adf_run_id
      AND retry_status IN (
          'SUBMITTED',
          'RECOVERY_REQUIRED'
      )
      AND retry_status <> p_final_status;

    IF ROW_COUNT() <> 1 THEN

        IF NOT EXISTS (
            SELECT 1
            FROM cdc_retry_audit
            WHERE batch_id = p_batch_id
              AND attempt_number = p_attempt_number
              AND new_adf_run_id = p_adf_run_id
              AND retry_status = p_final_status
        ) THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Retry finalization failed';
        END IF;

    END IF;

    COMMIT;

    SELECT p_batch_id AS BATCH_ID,
           p_attempt_number AS ATTEMPT_NUMBER,
           p_final_status AS STATUS;

END ;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
CREATE PROCEDURE `sp_log_retry_submission`(
    IN p_batch_id VARCHAR(100),
    IN p_attempt_number INT,
    IN p_new_adf_run_id VARCHAR(100)
)
    SQL SECURITY INVOKER
BEGIN

    DECLARE v_valid_batch INT DEFAULT 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    IF p_new_adf_run_id IS NULL
       OR TRIM(p_new_adf_run_id) = '' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid new ADF Run ID';
    END IF;

    START TRANSACTION;

    SELECT COUNT(*)
    INTO v_valid_batch
    FROM cdc_batch_control
    WHERE batch_id = p_batch_id
      AND batch_status = 'LOADING'
      AND retry_count = p_attempt_number
      AND adf_run_id = p_new_adf_run_id
    FOR UPDATE;

    IF v_valid_batch <> 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch or retry Run ID mismatch';
    END IF;

    UPDATE cdc_retry_audit
    SET new_adf_run_id = p_new_adf_run_id,
        retry_status = 'SUBMITTED'
    WHERE batch_id = p_batch_id
      AND attempt_number = p_attempt_number
      AND retry_status = 'PREPARED'
      AND previous_adf_run_id <> p_new_adf_run_id
      AND new_adf_run_id IS NULL;

    IF ROW_COUNT() <> 1 THEN

        IF NOT EXISTS (
            SELECT 1
            FROM cdc_retry_audit
            WHERE batch_id = p_batch_id
              AND attempt_number = p_attempt_number
              AND new_adf_run_id = p_new_adf_run_id
              AND retry_status = 'SUBMITTED'
        ) THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Retry submission logging failed';
        END IF;

    END IF;

    COMMIT;

    SELECT p_batch_id AS BATCH_ID,
           p_attempt_number AS ATTEMPT_NUMBER,
           p_new_adf_run_id AS ADF_RUN_ID,
           'SUBMITTED' AS STATUS;

END ;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
CREATE PROCEDURE `sp_prepare_adf_retry`(
    IN p_batch_id VARCHAR(100),
    IN p_previous_run_id VARCHAR(100),
    IN p_file_sha256 CHAR(64),
    IN p_failure_reason TEXT,
    IN p_receipt_check_status VARCHAR(30)
)
    SQL SECURITY INVOKER
BEGIN

    DECLARE v_status VARCHAR(20);
    DECLARE v_run_id VARCHAR(100);
    DECLARE v_retry_count INT;
    DECLARE v_total_events BIGINT;
    DECLARE v_actual_events BIGINT;
    DECLARE v_processing_events BIGINT;
    DECLARE v_attempt INT;
    DECLARE v_delay INT;
    DECLARE v_file_path VARCHAR(500);
    DECLARE v_adls_path VARCHAR(500);
    DECLARE v_found INT DEFAULT 1;

    DECLARE CONTINUE HANDLER FOR NOT FOUND
        SET v_found = 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT batch_status,
           adf_run_id,
           retry_count,
           total_events,
           extracted_file_path,
           adls_file_path
    INTO v_status,
         v_run_id,
         v_retry_count,
         v_total_events,
         v_file_path,
         v_adls_path
    FROM cdc_batch_control
    WHERE batch_id = p_batch_id
    FOR UPDATE;

    IF v_found = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch not found';
    END IF;

    IF v_status <> 'LOADING' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only LOADING batches are eligible';
    END IF;

    IF p_previous_run_id IS NULL
       OR TRIM(p_previous_run_id) = ''
       OR v_run_id IS NULL
       OR v_run_id <> p_previous_run_id THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Previous ADF Run ID mismatch';
    END IF;

    IF v_retry_count >= 3 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Maximum retry limit exceeded';
    END IF;

    IF p_receipt_check_status IS NULL
       OR p_receipt_check_status <> 'ABSENT' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Receipt reconciliation required';
    END IF;

    IF p_file_sha256 IS NULL
       OR p_file_sha256 NOT REGEXP '^[0-9a-fA-F]{64}$' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid SHA-256 checksum';
    END IF;

    IF v_file_path IS NULL
       OR TRIM(v_file_path) = ''
       OR v_adls_path IS NULL
       OR TRIM(v_adls_path) = '' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch file paths missing';
    END IF;

    SELECT COUNT(*),
           COALESCE(SUM(
               processing_status = 'PROCESSING'
           ), 0)
    INTO v_actual_events,
         v_processing_events
    FROM cdc_change_log
    WHERE batch_id = p_batch_id;

    IF v_total_events = 0
       OR v_actual_events <> v_total_events
       OR v_processing_events <> v_total_events THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'CDC event count mismatch';
    END IF;

    SET v_attempt = v_retry_count + 1;

    SET v_delay = CASE v_attempt
        WHEN 1 THEN 30
        WHEN 2 THEN 60
        WHEN 3 THEN 120
    END;

    INSERT INTO cdc_retry_audit (
        batch_id,
        attempt_number,
        previous_adf_run_id,
        file_sha256,
        failure_reason,
        receipt_check_status,
        retry_status,
        retry_delay_seconds
    )
    VALUES (
        p_batch_id,
        v_attempt,
        p_previous_run_id,
        LOWER(p_file_sha256),
        p_failure_reason,
        p_receipt_check_status,
        'PREPARED',
        v_delay
    );

    UPDATE cdc_batch_control
    SET batch_status = 'UPLOADED',
        adf_run_id = NULL,
        retry_count = v_attempt,
        error_message = NULL,
        completed_at = NULL
    WHERE batch_id = p_batch_id
      AND batch_status = 'LOADING'
      AND adf_run_id = p_previous_run_id;

    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch retry preparation failed';
    END IF;

    UPDATE cdc_change_log
    SET retry_count = retry_count + 1,
        error_message = NULL
    WHERE batch_id = p_batch_id
      AND processing_status = 'PROCESSING';

    IF ROW_COUNT() <> v_total_events THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Event retry preparation failed';
    END IF;

    COMMIT;

    SELECT p_batch_id AS BATCH_ID,
           v_attempt AS ATTEMPT_NUMBER,
           v_delay AS RETRY_DELAY_SECONDS,
           'READY_FOR_ADF_RETRY' AS STATUS;

END ;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
CREATE PROCEDURE `sp_retry_cdc_batch`(
    IN p_batch_id VARCHAR(100)
)
    SQL SECURITY INVOKER
BEGIN

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    UPDATE cdc_batch_control
    SET
        batch_status = 'CREATED',
        retry_count = retry_count + 1,
        error_message = NULL,
        completed_at = NULL
    WHERE batch_id = p_batch_id
    AND batch_status = 'FAILED';

    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only failed batches can be retried';
    END IF;

    UPDATE cdc_change_log
    SET
        processing_status = 'PROCESSING',
        retry_count = retry_count + 1,
        error_message = NULL
    WHERE batch_id = p_batch_id
    AND processing_status = 'FAILED';

    COMMIT;

    SELECT p_batch_id AS BATCH_ID,
           'READY_FOR_RETRY' AS STATUS;

END ;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
CREATE PROCEDURE `sp_update_batch_status`(
    IN p_batch_id VARCHAR(100),
    IN p_new_status VARCHAR(30),
    IN p_file_path VARCHAR(500),
    IN p_adf_run_id VARCHAR(100)
)
    SQL SECURITY INVOKER
BEGIN

    DECLARE v_current_status VARCHAR(30) DEFAULT NULL;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT batch_status
    INTO v_current_status
    FROM cdc_batch_control
    WHERE batch_id = p_batch_id
    FOR UPDATE;

    IF v_current_status IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Batch not found';
    END IF;

    IF p_new_status IS NULL OR NOT (
        (v_current_status = 'CREATED'
            AND p_new_status = 'EXTRACTED')
        OR
        (v_current_status = 'EXTRACTED'
            AND p_new_status = 'UPLOADED')
        OR
        (v_current_status = 'UPLOADED'
            AND p_new_status = 'LOADING')
    ) THEN

        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid batch status transition';

    END IF;

    IF p_new_status IN ('EXTRACTED', 'UPLOADED')
       AND (
           p_file_path IS NULL
           OR TRIM(p_file_path) = ''
       ) THEN

        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'File path is required';

    END IF;

    IF p_new_status = 'LOADING'
       AND (
           p_adf_run_id IS NULL
           OR TRIM(p_adf_run_id) = ''
       ) THEN

        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'ADF run ID is required';

    END IF;

    UPDATE cdc_batch_control
    SET
        batch_status = p_new_status,

        extracted_file_path =
            CASE
                WHEN p_new_status = 'EXTRACTED'
                THEN p_file_path
                ELSE extracted_file_path
            END,

        adls_file_path =
            CASE
                WHEN p_new_status = 'UPLOADED'
                THEN p_file_path
                ELSE adls_file_path
            END,

        adf_run_id =
            CASE
                WHEN p_new_status = 'LOADING'
                THEN p_adf_run_id
                ELSE adf_run_id
            END

    WHERE batch_id = p_batch_id;

    COMMIT;

    SELECT
        p_batch_id AS BATCH_ID,
        v_current_status AS OLD_STATUS,
        p_new_status AS NEW_STATUS;

END ;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;
