import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock, call

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1])
)

import run_cdc_pipeline as pipeline


class NetworkRetryTests(unittest.TestCase):

    @patch.object(pipeline, "azure_headers")
    @patch.object(pipeline.time, "sleep")
    @patch.object(pipeline.requests, "get")
    def test_connection_recovery(
        self, mock_get, mock_sleep, mock_headers
    ):
        response = Mock()
        response.json.return_value = {
            "status": "Succeeded"
        }

        mock_get.side_effect = [
            pipeline.requests.ConnectionError(
                "Simulated network failure"
            ),
            response
        ]

        result = pipeline.read_run(
            "https://mock.invalid",
            "TEST_RUN"
        )

        self.assertEqual(result["status"], "Succeeded")
        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once_with(30)

    @patch.object(pipeline, "azure_headers")
    @patch.object(pipeline.time, "sleep")
    @patch.object(pipeline.requests, "get")
    def test_timeout_recovery(
        self, mock_get, mock_sleep, mock_headers
    ):
        response = Mock()
        response.json.return_value = {
            "status": "InProgress"
        }

        mock_get.side_effect = [
            pipeline.requests.Timeout("Timeout 1"),
            pipeline.requests.Timeout("Timeout 2"),
            response
        ]

        result = pipeline.read_run(
            "https://mock.invalid",
            "TEST_RUN"
        )

        self.assertEqual(result["status"], "InProgress")
        self.assertEqual(mock_get.call_count, 3)
        self.assertEqual(
            mock_sleep.call_args_list,
            [call(30), call(60)]
        )

    @patch.object(pipeline, "azure_headers")
    @patch.object(pipeline.time, "sleep")
    @patch.object(pipeline.requests, "get")
    def test_retry_exhaustion(
        self, mock_get, mock_sleep, mock_headers
    ):
        mock_get.side_effect = (
            pipeline.requests.ConnectionError(
                "Persistent network failure"
            )
        )

        with self.assertRaises(
            pipeline.requests.ConnectionError
        ):
            pipeline.read_run(
                "https://mock.invalid",
                "TEST_RUN"
            )

        self.assertEqual(mock_get.call_count, 4)

        self.assertEqual(
            mock_sleep.call_args_list,
            [call(30), call(60), call(120)]
        )

    @patch.object(pipeline, "azure_headers")
    @patch.object(pipeline.time, "sleep")
    @patch.object(pipeline.requests, "get")
    def test_non_retryable_http_error(
        self, mock_get, mock_sleep, mock_headers
    ):
        response = Mock()
        response.status_code = 403

        response.raise_for_status.side_effect = (
            pipeline.requests.HTTPError(
                "Forbidden",
                response=response
            )
        )

        mock_get.return_value = response

        with self.assertRaises(
            pipeline.requests.HTTPError
        ):
            pipeline.read_run(
                "https://mock.invalid",
                "TEST_RUN"
            )

        self.assertEqual(mock_get.call_count, 1)
        mock_sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
