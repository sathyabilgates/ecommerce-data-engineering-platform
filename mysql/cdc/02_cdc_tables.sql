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
-- Table structure for table `cdc_batch_control`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cdc_batch_control` (
  `batch_id` varchar(100) NOT NULL,
  `batch_status` enum('CREATED','EXTRACTED','UPLOADED','LOADING','SUCCESS','FAILED') NOT NULL DEFAULT 'CREATED',
  `total_events` bigint unsigned NOT NULL DEFAULT '0',
  `insert_events` bigint unsigned NOT NULL DEFAULT '0',
  `update_events` bigint unsigned NOT NULL DEFAULT '0',
  `delete_events` bigint unsigned NOT NULL DEFAULT '0',
  `min_event_id` bigint unsigned DEFAULT NULL,
  `max_event_id` bigint unsigned DEFAULT NULL,
  `extracted_file_path` varchar(500) DEFAULT NULL,
  `adls_file_path` varchar(500) DEFAULT NULL,
  `adf_run_id` varchar(100) DEFAULT NULL,
  `retry_count` int unsigned NOT NULL DEFAULT '0',
  `started_at` timestamp(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  `completed_at` timestamp(6) NULL DEFAULT NULL,
  `error_message` text,
  PRIMARY KEY (`batch_id`),
  KEY `idx_batch_status` (`batch_status`),
  KEY `idx_batch_started` (`started_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `cdc_change_log`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cdc_change_log` (
  `event_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `table_name` varchar(100) NOT NULL,
  `record_id` bigint NOT NULL,
  `operation_type` enum('INSERT','UPDATE','DELETE') NOT NULL,
  `old_data` json DEFAULT NULL,
  `new_data` json DEFAULT NULL,
  `event_timestamp` timestamp(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  `processing_status` enum('PENDING','PROCESSING','PROCESSED','FAILED') NOT NULL DEFAULT 'PENDING',
  `batch_id` varchar(100) DEFAULT NULL,
  `retry_count` int unsigned NOT NULL DEFAULT '0',
  `processed_at` timestamp(6) NULL DEFAULT NULL,
  `error_message` text,
  PRIMARY KEY (`event_id`),
  KEY `idx_cdc_status_event` (`processing_status`,`event_id`),
  KEY `idx_cdc_table_record` (`table_name`,`record_id`),
  KEY `idx_cdc_batch` (`batch_id`),
  KEY `idx_cdc_timestamp` (`event_timestamp`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `cdc_retry_audit`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cdc_retry_audit` (
  `retry_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `batch_id` varchar(100) NOT NULL,
  `attempt_number` int unsigned NOT NULL,
  `previous_adf_run_id` varchar(100) NOT NULL,
  `new_adf_run_id` varchar(100) DEFAULT NULL,
  `file_sha256` char(64) NOT NULL,
  `failure_reason` text,
  `receipt_check_status` varchar(30) NOT NULL,
  `retry_status` enum('PREPARED','SUBMITTED','SUCCESS','FAILED','RECOVERY_REQUIRED') NOT NULL DEFAULT 'PREPARED',
  `retry_delay_seconds` int unsigned NOT NULL,
  `created_at` timestamp(6) NULL DEFAULT CURRENT_TIMESTAMP(6),
  `completed_at` timestamp(6) NULL DEFAULT NULL,
  PRIMARY KEY (`retry_id`),
  UNIQUE KEY `uk_batch_attempt` (`batch_id`,`attempt_number`),
  KEY `idx_retry_status` (`retry_status`),
  CONSTRAINT `cdc_retry_audit_ibfk_1` FOREIGN KEY (`batch_id`) REFERENCES `cdc_batch_control` (`batch_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Table structure for table `cdc_watermark_control`
--

/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cdc_watermark_control` (
  `table_name` varchar(100) NOT NULL,
  `last_successful_batch_id` varchar(100) DEFAULT NULL,
  `last_processed_event_id` bigint unsigned NOT NULL DEFAULT '0',
  `last_processed_timestamp` timestamp(6) NULL DEFAULT NULL,
  `total_processed_events` bigint unsigned NOT NULL DEFAULT '0',
  `last_successful_load_at` timestamp(6) NULL DEFAULT NULL,
  `updated_at` timestamp(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (`table_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;
