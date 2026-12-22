import json
import os
import subprocess
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
METRICS_SERVICES = {"cadvisor", "prometheus"}


def compose_config(profiles: list[str]) -> dict:
    env = {
        **os.environ,
        "REDIS_PASSWORD": "verify",
        "POSTGRES_PASSWORD": "verify",
        "EOS_APP_PASSWORD": "verify",
        "EOS_APPROVAL_TOKEN": "verify",
    }
    args = ["docker", "compose"]
    for profile in profiles:
        args += ["--profile", profile]
    args += ["config", "--format", "json"]
    result = subprocess.run(
        args, cwd=REPOSITORY_ROOT, env=env, capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


class MetricsComposeTests(unittest.TestCase):
    def test_metrics_services_do_not_start_by_default(self) -> None:
        services = compose_config([]).get("services", {})
        self.assertTrue(METRICS_SERVICES.isdisjoint(services))

    def test_metrics_services_start_only_with_metrics_profile(self) -> None:
        services = compose_config(["metrics"]).get("services", {})
        self.assertTrue(METRICS_SERVICES.issubset(services))

    def test_metrics_services_publish_no_ports(self) -> None:
        services = compose_config(["metrics"])["services"]
        for name in METRICS_SERVICES:
            self.assertFalse(services[name].get("ports"), f"{name} publica puertos")

    def test_metrics_services_do_not_mount_docker_socket(self) -> None:
        services = compose_config(["metrics"])["services"]
        for name in METRICS_SERVICES:
            for volume in services[name].get("volumes", []):
                source = volume.get("source", "")
                self.assertNotIn("docker.sock", source, f"{name} monta el socket")

    def test_metrics_services_have_memory_limits(self) -> None:
        services = compose_config(["metrics"])["services"]
        for name in METRICS_SERVICES:
            self.assertIn("mem_limit", services[name], f"{name} sin límite de memoria")

    def test_metrics_docker_proxy_is_read_only(self) -> None:
        services = compose_config(["metrics"])["services"]
        proxy = services["metrics-docker-proxy"]
        env = proxy["environment"]
        self.assertEqual(env["CONTAINERS"], "1")
        self.assertEqual(env["POST"], "0", "el proxy de métricas no debe permitir POST")
        self.assertEqual(env["DELETE"], "0", "el proxy de métricas no debe permitir DELETE")
        sources = [volume["source"] for volume in proxy["volumes"]]
        self.assertEqual(sources, ["/var/run/docker.sock"])
        self.assertTrue(proxy["volumes"][0].get("read_only"))

    def test_cadvisor_reads_docker_only_through_the_proxy(self) -> None:
        services = compose_config(["metrics"])["services"]
        self.assertEqual(
            services["cadvisor"]["environment"]["DOCKER_HOST"],
            "tcp://metrics-docker-proxy:2375",
        )

    def test_metrics_services_stay_on_internal_network(self) -> None:
        config = compose_config(["metrics"])
        self.assertTrue(config["networks"]["metrics_net"]["internal"])
        for name in METRICS_SERVICES:
            self.assertEqual(set(config["services"][name]["networks"]), {"metrics_net"})


if __name__ == "__main__":
    unittest.main()
