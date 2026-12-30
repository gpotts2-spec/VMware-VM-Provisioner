import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inventory import Inventory


class InventoryTests(unittest.TestCase):
    def test_crud(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Inventory(Path(directory) / "inventory.json")
            record = {"hostname": "vm1", "ip": "192.168.221.10", "mac": "00:0c:29:12:34:56"}
            self.assertEqual(store.list(), [])
            store.create(record)
            self.assertEqual(store.read("VM1"), record)
            with self.assertRaises(ValueError):
                store.create(record)
            updated = {**record, "ip": "192.168.221.11"}
            store.update("vm1", updated)
            self.assertEqual(store.list(), [updated])
            store.delete("vm1")
            self.assertEqual(store.list(), [])
