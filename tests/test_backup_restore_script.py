import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPOSITORY_ROOT / "scripts" / "verify_backup_restore.sh"


def run_script(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["sh", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=180,
    )


def run_script_with_env(*args: str) -> subprocess.CompletedProcess:
    # Este dump de prueba no crea base de datos: se comprueba en la base temporal.
    env = {**os.environ, "EOS_RESTORE_CHECK_DB": "restore_check"}
    return subprocess.run(["sh", str(SCRIPT), *args], capture_output=True, text=True, timeout=180, env=env)


def docker_usable() -> bool:
    if shutil.which("docker") is None:
        return False
    result = subprocess.run(["docker", "info"], capture_output=True, text=True)
    return result.returncode == 0


class BackupRestoreScriptStaticTests(unittest.TestCase):
    def test_script_has_valid_shell_syntax(self) -> None:
        result = subprocess.run(["sh", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_without_arguments_prints_usage_and_exits_2(self) -> None:
        result = run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("uso:", result.stderr)

    def test_missing_dump_exits_2_before_touching_docker(self) -> None:
        result = run_script("/nonexistent/backup.dump")
        self.assertEqual(result.returncode, 2)
        self.assertIn("no existe el dump", result.stderr)

    def test_script_never_references_production_hosts(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("192.168.", text)
        self.assertNotIn("eos-skinfactory-postgres-1", text)
        self.assertNotIn("-p 5432", text)
        self.assertIn("--rm", text)
        self.assertIn("trap cleanup", text)


@unittest.skipUnless(
    docker_usable() and os.environ.get("EOS_LIVE_RESTORE") == "1",
    "requiere Docker en marcha y EOS_LIVE_RESTORE=1",
)
class BackupRestoreScriptLiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dump = Path(self.tmp.name) / "test.sql"
        self.dump.write_text(
            "CREATE TABLE app_releases (id int PRIMARY KEY, name text);\n"
            "INSERT INTO app_releases VALUES (1, 'a'), (2, 'b');\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_restores_sql_dump_and_checks_rows(self) -> None:
        result = run_script_with_env(str(self.dump), "app_releases:2")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("VERIFICACIÓN CORRECTA", result.stdout)

    def test_fails_when_expected_rows_are_missing(self) -> None:
        result = run_script_with_env(str(self.dump), "app_releases:5")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("se esperaban al menos 5", result.stderr)

    def test_fails_when_table_is_missing(self) -> None:
        result = run_script_with_env(str(self.dump), "tabla_inexistente")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("falta la tabla tabla_inexistente", result.stderr)


if __name__ == "__main__":
    unittest.main()
