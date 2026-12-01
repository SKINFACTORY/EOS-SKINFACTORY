import json
import subprocess
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class RedisComposeConfigurationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        result = subprocess.run(
            ["docker", "compose", "config", "--format", "json"],
            cwd=REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        cls.compose = json.loads(result.stdout)

    def test_redis_is_persistent_bounded_and_not_host_published(self) -> None:
        redis = self.compose["services"]["redis"]

        self.assertEqual(redis["image"], "redis:7-alpine")
        self.assertEqual(redis["restart"], "unless-stopped")
        self.assertIn(
            str(redis["mem_limit"]).lower(),
            {"768m", "768mb", str(768 * 1024 * 1024)},
        )
        self.assertNotIn("ports", redis)
        self.assertIn("redis_internal", redis["networks"])
        self.assertTrue(self.compose["networks"]["redis_internal"]["internal"])
        self.assertTrue(
            all(
                "redis_internal" not in service.get("networks", {})
                for name, service in self.compose["services"].items()
                if name != "redis"
            )
        )

        command = redis["command"]
        self.assertIn("--appendonly", command)
        self.assertIn("yes", command)
        self.assertIn("--appendfsync", command)
        self.assertIn("everysec", command)
        self.assertIn("--maxmemory", command)
        self.assertIn("640mb", command)
        self.assertIn("--maxmemory-policy", command)
        self.assertIn("noeviction", command)

        self.assertTrue(
            any(
                volume.get("type") == "volume"
                and volume.get("source") == "redis_data"
                and volume.get("target") == "/data"
                for volume in redis["volumes"]
            )
        )
        self.assertIn("redis_data", self.compose["volumes"])
        self.assertEqual(
            redis["healthcheck"]["test"],
            ["CMD", "redis-cli", "ping"],
        )
        self.assertNotIn("/var/run/docker.sock", json.dumps(redis))


if __name__ == "__main__":
    unittest.main()
