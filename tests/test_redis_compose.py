import json
import subprocess
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def network_names(service: dict) -> set[str]:
    networks = service.get("networks", {})
    if isinstance(networks, dict):
        return set(networks)
    return set(networks)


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
            {"192m", "192mb", str(192 * 1024 * 1024)},
        )
        self.assertNotIn("ports", redis)
        self.assertNotEqual(redis.get("privileged", False), True)
        self.assertIn("no-new-privileges:true", redis["security_opt"])
        self.assertEqual(network_names(redis), {"redis_internal"})
        self.assertTrue(self.compose["networks"]["redis_internal"]["internal"])
        self.assertIn("backend", self.compose["networks"])

        api = self.compose["services"]["api"]
        self.assertEqual(
            network_names(api),
            {"backend", "redis_internal"},
        )

        redis_members = {
            name
            for name, service in self.compose["services"].items()
            if "redis_internal" in network_names(service)
        }
        self.assertEqual(redis_members, {"redis", "api", "eos-worker"})

        backend_members = {
            name
            for name, service in self.compose["services"].items()
            if "backend" in network_names(service)
        }
        self.assertEqual(
            backend_members,
            {"traefik", "postgres", "ollama", "ollama-init", "api", "ui"},
        )

        excluded = {"traefik", "ollama", "ollama-init", "ui", "postgres"}
        for name in excluded:
            self.assertNotIn(
                "redis_internal",
                network_names(self.compose["services"][name]),
            )

        command = redis["command"]
        command_text = " ".join(command) if isinstance(command, list) else command
        self.assertIn("--appendonly yes", command_text)
        self.assertIn("--appendfsync everysec", command_text)
        self.assertIn("--maxmemory 128mb", command_text)
        self.assertIn("--maxmemory-policy noeviction", command_text)
        self.assertIn("--requirepass", command_text)
        self.assertIn("REDIS_PASSWORD", json.dumps(redis["environment"]))
        self.assertIn("EOS_REDIS_PASSWORD", json.dumps(api["environment"]))

        worker = self.compose["services"]["eos-worker"]
        sandbox = self.compose["services"]["eos-sandbox"]
        self.assertEqual(network_names(worker), {"redis_internal", "sandbox_internal"})
        self.assertEqual(network_names(sandbox), {"sandbox_internal"})
        self.assertNotIn("/var/run/docker.sock", json.dumps(worker))
        self.assertIn("/var/run/docker.sock", json.dumps(sandbox))
        self.assertEqual(sandbox["user"], "10001:10001")
        self.assertEqual(sandbox["restart"], "unless-stopped")
        self.assertEqual(worker["restart"], "unless-stopped")
        self.assertIn("no-new-privileges:true", sandbox["security_opt"])
        self.assertIn("no-new-privileges:true", worker["security_opt"])
        self.assertIn("healthcheck", sandbox)
        self.assertIn("healthcheck", worker)
        self.assertTrue(
            any(
                volume.get("type") == "volume"
                and volume.get("source") == "worker_audit_data"
                for volume in sandbox["volumes"]
            )
        )
        self.assertIn("worker_audit_data", self.compose["volumes"])
        self.assertIn("workspace_data", self.compose["volumes"])

        self.assertTrue(
            any(
                volume.get("type") == "volume"
                and volume.get("source") == "redis_data"
                and volume.get("target") == "/data"
                for volume in redis["volumes"]
            )
        )
        self.assertIn("redis_data", self.compose["volumes"])
        healthcheck = redis["healthcheck"]["test"]
        self.assertEqual(healthcheck[0], "CMD-SHELL")
        self.assertIn("redis-cli", healthcheck[1])
        self.assertIn("REDIS_PASSWORD", healthcheck[1])
        self.assertIn("PONG", healthcheck[1])
        self.assertNotIn("/var/run/docker.sock", json.dumps(redis))


if __name__ == "__main__":
    unittest.main()
