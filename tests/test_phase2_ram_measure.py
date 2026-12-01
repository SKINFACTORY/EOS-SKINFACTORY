import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.verify_phase2_ram import MEMORY_LIMIT_BYTES, memory_bytes, parse_stats


class PhaseTwoRamParserTests(unittest.TestCase):
    def test_parses_docker_stats_memory_units(self) -> None:
        self.assertEqual(memory_bytes("1.5GiB"), int(1.5 * 1024**3))
        self.assertEqual(memory_bytes("250MB"), 250_000_000)

    def test_sums_only_docker_stats_service_memory(self) -> None:
        readings = parse_stats(
            "id1\tpostgres\t512MiB / 1GiB\nid2\tapi\t125.5MiB / 1GiB\n"
        )
        self.assertEqual(readings["postgres"], 512 * 1024**2)
        self.assertEqual(readings["api"], round(125.5 * 1024**2))
        self.assertLess(sum(readings.values()), MEMORY_LIMIT_BYTES)

    def test_rejects_unknown_units_and_duplicate_services(self) -> None:
        with self.assertRaises(ValueError):
            memory_bytes("12widgets")
        with self.assertRaises(ValueError):
            parse_stats("id1\tapi\t10MiB / 1GiB\nid2\tapi\t11MiB / 1GiB")


if __name__ == "__main__":
    unittest.main()
