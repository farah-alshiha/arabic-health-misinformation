import os
import sys
import unittest
from unittest.mock import Mock, patch

from src import collector


def page(ids, cursor=None):
    data = {"tweets": [{"id": i} for i in ids], "next_cursor": cursor, "has_next_page": bool(cursor)}
    response = Mock(status_code=200)
    response.json.return_value = data
    return response


@patch.dict(os.environ, {"BLIPBIRD_API_KEY": "separate", "TWITTERAPI_KEY": "legacy"}, clear=True)
@patch.object(collector.requests, "get")
class CollectorTests(unittest.TestCase):
    def test_dedup_and_limit(self, get):
        get.side_effect = [page(["1"], "a"), page(["1", "2", "3"])]
        rows = collector.fetch_all_tweets("صحة", target_n=2, blipbird=True)
        self.assertEqual(rows, [{"id": "1"}, {"id": "2"}])
        self.assertEqual(get.call_args.args[0], collector.BLIPBIRD_URL)
        self.assertEqual(get.call_args.kwargs["params"], {"query": "صحة", "cursor": "a", "queryType": "Top"})
        self.assertEqual(get.call_args.kwargs["headers"], {"x-api-key": "separate"})
        self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_missing_key(self, get):
        del os.environ["BLIPBIRD_API_KEY"]
        with self.assertRaisesRegex(RuntimeError, "BLIPBIRD_API_KEY"):
            collector.fetch_all_tweets("q", blipbird=True)
        get.assert_not_called()

    def test_first_page_is_the_default(self, get):
        get.return_value = page(["1"], "a")
        with patch.object(sys, "argv", ["collector", "--blipbird"]), patch("builtins.open", unittest.mock.mock_open()):
            collector.main()
        self.assertEqual(get.call_count, 1)

    def test_repeated_cursor_cannot_replace_a_previous_file(self, get):
        get.side_effect = [page(["1"], "a"), page(["2"], "a")]
        with patch.object(sys, "argv", ["collector", "--blipbird", "--max-pages", "3"]), patch("builtins.open") as output:
            with self.assertRaisesRegex(RuntimeError, "cursor"):
                collector.main()
            output.assert_not_called()
