import unittest

from test_metrics_compose import compose_config


class ScalerComposeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.service = compose_config(["metrics"])["services"]["eos-scaler"]

    def test_scaler_starts_only_with_metrics_profile(self) -> None:
        self.assertNotIn("eos-scaler", compose_config([]).get("services", {}))

    def test_scaler_uses_only_internal_networks(self) -> None:
        config = compose_config(["metrics"])
        self.assertEqual(set(self.service["networks"]), {"metrics_net", "redis_internal"})
        for name in ("metrics_net", "redis_internal"):
            self.assertTrue(config["networks"][name]["internal"], name)

    def test_scaler_mounts_no_docker_socket(self) -> None:
        for volume in self.service.get("volumes", []):
            self.assertNotIn("docker.sock", volume.get("source", ""))

    def test_scaler_publishes_no_ports_and_has_memory_limit(self) -> None:
        self.assertFalse(self.service.get("ports"))
        self.assertIn("mem_limit", self.service)

    def test_scaler_mounts_policies_read_only(self) -> None:
        targets = {volume["target"]: volume for volume in self.service["volumes"]}
        policy = targets["/etc/eos/scaling.yaml"]
        self.assertTrue(policy["read_only"])


if __name__ == "__main__":
    unittest.main()
