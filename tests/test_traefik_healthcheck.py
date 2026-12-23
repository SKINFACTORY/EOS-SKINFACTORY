import unittest
from pathlib import Path

COMPOSE = Path(__file__).resolve().parents[1] / "deploy" / "compose" / "docker-compose.yml"


class TraefikHealthcheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = COMPOSE.read_text(encoding="utf-8")

    def test_healthcheck_pings_entrypoint_8081_with_wget(self) -> None:
        # `traefik healthcheck` se queda colgado al ejecutarse con docker exec en el NAS;
        # wget contra el entrypoint ping (:8081) responde en milisegundos.
        self.assertIn(
            '["CMD", "wget", "-qO-", "http://127.0.0.1:8081/ping"]',
            self.text,
        )

    def test_static_config_ping_entrypoint_is_8081(self) -> None:
        self.assertIn('address: ":8081"', self.text)
        self.assertIn("entryPoint: ping", self.text)


if __name__ == "__main__":
    unittest.main()
