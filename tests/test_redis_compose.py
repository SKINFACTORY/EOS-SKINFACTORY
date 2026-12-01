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


def memory_limit_bytes(service: dict) -> int:
    limit = str(service["mem_limit"]).lower()
    if limit.endswith("m"):
        return int(limit[:-1]) * 1024**2
    return int(limit)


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

        self.assertEqual(network_names(self.compose["services"]["api"]), {"backend"})

        redis_members = {
            name
            for name, service in self.compose["services"].items()
            if "redis_internal" in network_names(service)
        }
        self.assertEqual(redis_members, {"redis", "eos-core", "eos-worker"})

        backend_members = {
            name
            for name, service in self.compose["services"].items()
            if "backend" in network_names(service)
        }
        self.assertEqual(
            backend_members,
            {
                "traefik",
                "postgres",
                "ollama",
                "ollama-init",
                "api",
                "eos-core",
                "eos-worker",
                "ui",
            },
        )

        excluded = {"traefik", "ollama", "ollama-init", "ui", "postgres", "api"}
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
        self.assertIn(
            "EOS_REDIS_PASSWORD",
            json.dumps(self.compose["services"]["eos-core"]["environment"]),
        )

        worker = self.compose["services"]["eos-worker"]
        sandbox = self.compose["services"]["eos-sandbox"]
        self.assertEqual(
            network_names(worker),
            {"backend", "redis_internal", "sandbox_internal"},
        )
        self.assertEqual(network_names(sandbox), {"sandbox_internal"})
        self.assertNotIn("/var/run/docker.sock", json.dumps(worker))
        self.assertIn("/var/run/docker.sock", json.dumps(sandbox))
        self.assertEqual(sandbox["user"], "10001:10001")
        self.assertEqual(sandbox["restart"], "unless-stopped")
        self.assertEqual(worker["restart"], "unless-stopped")
        self.assertEqual(memory_limit_bytes(worker), 384 * 1024**2)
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

        core = self.compose["services"]["eos-core"]
        self.assertEqual(core["restart"], "unless-stopped")
        self.assertIn("healthcheck", core)
        self.assertIn("no-new-privileges:true", core["security_opt"])
        self.assertEqual(memory_limit_bytes(core), 384 * 1024**2)
        self.assertNotIn("/var/run/docker.sock", json.dumps(core))

        control_plane_limits_bytes = sum(
            memory_limit_bytes(self.compose["services"][name])
            for name in ("postgres", "redis", "api", "eos-core", "eos-worker", "ui")
        )
        self.assertLess(control_plane_limits_bytes, 3_000_000_000)
        complete_limits_bytes = control_plane_limits_bytes + sum(
            memory_limit_bytes(self.compose["services"][name])
            for name in ("traefik", "eos-sandbox")
        )
        self.assertLess(complete_limits_bytes, 3_000_000_000)
        self.assertEqual(
            self.compose["services"]["postgres"]["build"]["dockerfile"],
            "deploy/compose/postgres/Dockerfile",
        )


if __name__ == "__main__":
    unittest.main()
