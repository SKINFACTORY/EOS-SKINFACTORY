import json
import subprocess
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def compose_config(*extra: str) -> dict:
    result = subprocess.run(
        ["docker", "compose", *extra, "config", "--format", "json"],
        cwd=REPOSITORY_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


class AppsComposeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.default = compose_config()
        cls.apps = compose_config("--profile", "apps")

    def test_deployer_is_opt_in_and_never_mounts_the_docker_socket(self) -> None:
        self.assertNotIn("eos-deployer", self.default["services"])
        deployer = self.apps["services"]["eos-deployer"]
        self.assertNotIn("docker.sock", json.dumps(deployer))
        self.assertIn("no-new-privileges:true", deployer["security_opt"])
        self.assertEqual(deployer["cap_drop"], ["ALL"])
        self.assertNotIn("ports", deployer)
        self.assertEqual(set(deployer["networks"]), {"backend", "docker_proxy", "apps_db_admin"})
        self.assertTrue(deployer["environment"]["DOCKER_HOST"].startswith("tcp://"))

    def test_only_the_proxy_mounts_the_socket_read_only_with_a_narrow_api(self) -> None:
        services = self.apps["services"]
        holders = {
            n for n, v in services.items() if "docker.sock" in json.dumps(v)
        }
        self.assertEqual(holders, {"docker-socket-proxy", "eos-sandbox"})
        proxy = services["docker-socket-proxy"]
        self.assertTrue(all(v["read_only"] for v in proxy["volumes"]))
        self.assertNotIn("ports", proxy)
        self.assertEqual(set(proxy["networks"]), {"docker_proxy"})
        for denied in ("EXEC", "SWARM", "SECRETS", "PLUGINS", "SYSTEM", "COMMIT"):
            self.assertEqual(proxy["environment"][denied], "0", denied)
        for allowed in ("CONTAINERS", "IMAGES", "BUILD", "VOLUMES", "NETWORKS"):
            self.assertEqual(proxy["environment"][allowed], "1", allowed)
        self.assertTrue(self.apps["networks"]["docker_proxy"]["internal"])
        deployer = services["eos-deployer"]
        self.assertIn("docker_proxy", deployer["networks"])
        members = [n for n, v in services.items() if "docker_proxy" in v.get("networks", {})]
        self.assertEqual(sorted(members), ["docker-socket-proxy", "eos-deployer"])

    def test_apps_postgres_is_isolated_and_admin_only_reachable_by_deployer(self) -> None:
        services = self.apps["services"]
        self.assertNotIn("apps-postgres", self.default["services"])
        db = services["apps-postgres"]
        self.assertNotIn("ports", db)
        self.assertEqual(set(db["networks"]), {"apps_net", "apps_db_admin"})
        self.assertTrue(self.apps["networks"]["apps_db_admin"]["internal"])
        members = [n for n, v in services.items() if "apps_db_admin" in v.get("networks", {})]
        self.assertEqual(sorted(members), ["apps-postgres", "eos-deployer"])
        self.assertEqual([v["source"] for v in db["volumes"]], ["apps_postgres_data"])

    def test_pypi_mirror_is_the_only_service_on_the_internal_build_network(self) -> None:
        services = self.apps["services"]
        self.assertNotIn("pypi-mirror", self.default["services"])
        self.assertTrue(self.apps["networks"]["build_net"]["internal"])
        self.assertEqual(self.apps["networks"]["build_net"]["name"], "eos_build_net")
        members = [n for n, v in services.items() if "build_net" in v.get("networks", {})]
        self.assertEqual(members, ["pypi-mirror"])
        self.assertNotIn("ports", services["pypi-mirror"])
        env = services["eos-deployer"]["environment"]
        self.assertEqual(env["EOS_DEPLOYER_BUILD_NETWORK"], "")

    def test_only_deployer_init_writes_route_permissions(self) -> None:
        init = self.apps["services"]["eos-deployer-init"]
        self.assertEqual(init["cap_add"], ["CHOWN"])
        self.assertEqual(init["cap_drop"], ["ALL"])
        self.assertEqual(init["network_mode"], "none")

    def test_traefik_reads_app_routes_read_only_and_joins_apps_net(self) -> None:
        traefik = self.default["services"]["traefik"]
        self.assertIn("apps_net", traefik["networks"])
        mounts = {v["target"]: v for v in traefik["volumes"]}
        routes = mounts["/etc/traefik/dynamic"]
        self.assertEqual(routes["source"], "app_routes")
        self.assertTrue(routes["read_only"])
        static = self.default["configs"]["traefik_static"]["content"]
        self.assertIn("directory: /etc/traefik/dynamic", static)
        self.assertNotIn("filename:", static)

    def test_apps_api_is_routed_to_eos_core_before_the_generic_api(self) -> None:
        dynamic = self.default["configs"]["traefik_dynamic"]["content"]
        self.assertIn("PathPrefix(`/api/apps`) || PathPrefix(`/api/cluster`)", dynamic)
        environment = self.default["services"]["eos-core"]["environment"]
        self.assertIn("EOS_DEPLOYER_URL", environment)
        self.assertNotIn("docker.sock", json.dumps(self.default["services"]["eos-core"]))

    def test_apps_net_is_internal_and_backend_services_do_not_join_it(self) -> None:
        self.assertTrue(self.default["networks"]["apps_net"]["internal"])
        members = {
            name
            for name, service in self.apps["services"].items()
            if "apps_net" in service.get("networks", {})
        }
        self.assertEqual(members, {"traefik", "apps-postgres"})


if __name__ == "__main__":
    unittest.main()
