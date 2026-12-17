import os
import unittest
import httpx
from release_lab import instance, probe, rollout


@unittest.skipUnless(os.name == "posix", "Uses POSIX file descriptors")
class ReleaseTest(unittest.TestCase):
    def test_switch_and_rollback(self):
        with instance("blue") as blue, instance("green") as green:
            self.assertNotEqual(blue[1].base_url, green[1].base_url)
            self.assertEqual(rollout(blue, green), (green, "promote"))
            def timeout(slot):
                raise httpx.ReadTimeout("injected")
            for check in (lambda slot: False, timeout):
                active, action = rollout(blue, green, check)
                self.assertEqual((active, action), (blue, "rollback"))
                self.assertTrue(probe(active))
