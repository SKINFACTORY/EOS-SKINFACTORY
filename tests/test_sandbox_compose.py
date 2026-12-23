from pathlib import Path
import unittest

COMPOSE = Path(__file__).resolve().parents[1] / "deploy" / "compose" / "docker-compose.yml"


class SandboxDockerGroupTest(unittest.TestCase):
    def test_sandbox_docker_group_defaults_to_docker_gid(self) -> None:
        text = COMPOSE.read_text(encoding="utf-8")
        self.assertIn('"${EOS_DOCKER_GID:-1000}"', text)
        self.assertNotIn('"${EOS_DOCKER_GID:-0}"', text)


if __name__ == "__main__":
    unittest.main()
