import unittest
from unittest.mock import call, patch

import requests

from scripts import daily_digest as digest


def response(status, retry_after=None):
    result = requests.Response()
    result.status_code = status
    result._content = b"<feed/>"
    if retry_after is not None:
        result.headers["Retry-After"] = retry_after
    return result


@patch.object(digest.time, "sleep")
@patch.object(digest.requests, "get")
class DigestRetryTests(unittest.TestCase):
    def test_retry_after_seconds(self, get, sleep):
        get.side_effect = [response(429, "90"), response(200)]
        self.assertEqual(digest.fetch_papers(), [])
        sleep.assert_called_once_with(90)

    def test_retry_after_date(self, get, sleep):
        get.side_effect = [response(429, "Thu, 01 Jan 1970 00:02:00 GMT"), response(200)]
        with patch.object(digest.time, "time", return_value=20):
            digest.fetch_papers()
        sleep.assert_called_once_with(100)

    def test_limit_exhausted(self, get, sleep):
        get.return_value = response(429)
        with self.assertRaises(SystemExit):
            digest.fetch_papers()
        self.assertEqual(get.call_count, 5)
        self.assertEqual(sleep.call_args_list, [call(n) for n in (60, 120, 240, 480)])

    def test_invalid_header_and_timeout(self, get, sleep):
        get.side_effect = [response(429, "bad"), requests.Timeout(), response(200)]
        digest.fetch_papers()
        self.assertEqual(sleep.call_args_list, [call(60), call(30)])

    def test_excessive_delay_stops_job(self, get, sleep):
        get.return_value = response(429, "1801")
        with self.assertRaises(SystemExit):
            digest.fetch_papers()
        sleep.assert_not_called()
        self.assertEqual(get.call_count, 1)
