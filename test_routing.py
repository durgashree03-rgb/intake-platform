import unittest
from unittest.mock import patch
from io import BytesIO
import json
from routing_trial import score, classify


class RoutingTests(unittest.TestCase):
    def test_no_credit_for_outage(self):
        def offline(query):
            raise TimeoutError()
        self.assertEqual(score(offline), {"errors": 12})

    def test_all_abstain(self):
        self.assertEqual(score(lambda q: None), {"correct_abstain": 3, "miss": 9})

    def test_protocol(self):
        for key in ["DATA", "NONE", "OTHER"]:
            response = BytesIO(json.dumps({"response": json.dumps({"route": key})}).encode())
            with patch("urllib.request.urlopen", return_value=response):
                if key == "OTHER":
                    with self.assertRaises(ValueError):
                        classify("sample")
                else:
                    self.assertEqual(classify("sample"), None if key == "NONE" else key)
