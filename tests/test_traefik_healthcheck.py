import unittest
from pathlib import Path

COMPOSE = Path(__file__).resolve().parents[1] / "deploy" / "compose" / "docker-compose.yml"


class TraefikHealthcheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = COMPOSE.read_text(encoding="utf-8")

    def test_healthcheck_reads_embedded_static_config_for_ping_entrypoint(self) -> None:
        # El ping está en el entrypoint :8081 de traefik_static; sin el fichero de
        # configuración, traefik healthcheck usa el puerto 8080 por defecto y falla.
        self.assertIn(
            '["CMD", "traefik", "healthcheck", "--ping", "--configfile=/etc/traefik/traefik.yml"]',
            self.text,
        )

    def test_static_config_ping_entrypoint_is_8081(self) -> None:
        self.assertIn('address: ":8081"', self.text)
        self.assertIn("entryPoint: ping", self.text)


if __name__ == "__main__":
    unittest.main()
