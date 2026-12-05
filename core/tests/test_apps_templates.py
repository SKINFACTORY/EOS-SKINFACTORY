import re
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from eos_core.apps.templates import (
    load_template,
    manifest_from_template,
    source_hash,
)

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
WEB_LOGIN = TEMPLATES / "web-login"


def make(**params: str):  # type: ignore[no-untyped-def]
    return manifest_from_template(
        load_template(WEB_LOGIN),
        slug="mi-app",
        version=1,
        domain="apps.local",
        source=source_hash(WEB_LOGIN),
        params=params,
    )


def test_template_metadata_matches_its_directory() -> None:
    spec = load_template(WEB_LOGIN)
    assert spec.name == "web-login"
    assert spec.internal_port == 8000
    assert spec.secrets == []


def test_default_manifest_is_valid_and_hardened() -> None:
    manifest = make()
    assert manifest.image == "eos-app/mi-app:1"
    assert manifest.host == "mi-app.apps.local"
    assert manifest.env["APP_TITLE"] == "Mi app"
    assert manifest.env["APP_COOKIE_SECURE"] == "true"
    assert manifest.volumes[0].name == "eos-app-mi-app-data"
    assert manifest.source_hash == source_hash(WEB_LOGIN)


def test_parameters_become_env_and_change_the_hash() -> None:
    base = make()
    titled = make(app_title="Clínica Norte")
    insecure = make(cookie_secure="false")
    assert titled.env["APP_TITLE"] == "Clínica Norte"
    assert insecure.env["APP_COOKIE_SECURE"] == "false"
    assert (
        len({base.manifest_hash(), titled.manifest_hash(), insecure.manifest_hash()})
        == 3
    )


@pytest.mark.parametrize(
    "params",
    [
        {"unknown": "x"},
        {"app_title": ""},
        {"app_title": "   "},
        {"app_title": "x" * 61},
        {"app_title": "<script>"},
        {"app_title": "a\nb"},
        {"app_title": 'say "hi"'},
        {"cookie_secure": "yes"},
        {"cookie_secure": "TRUE"},
    ],
)
def test_invalid_parameters_are_rejected(params: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        make(**params)


def test_parameters_cannot_inject_secret_named_env() -> None:
    spec = load_template(WEB_LOGIN)
    assert all(
        "SECRET" not in p.env and "PASSWORD" not in p.env
        for p in spec.parameters.values()
    )
    assert set(spec.env).isdisjoint({p.env for p in spec.parameters.values()})


def test_bad_slug_or_domain_fails_manifest_validation() -> None:
    spec = load_template(WEB_LOGIN)
    source = source_hash(WEB_LOGIN)
    with pytest.raises(ValidationError):
        manifest_from_template(
            spec, slug="Bad_Slug", version=1, domain="apps.local", source=source
        )
    with pytest.raises(ValidationError):
        manifest_from_template(
            spec, slug="mi-app", version=1, domain="bad_domain", source=source
        )


def test_source_hash_is_stable_and_detects_changes(tmp_path: Path) -> None:
    root = tmp_path / "t"
    (root / "app").mkdir(parents=True)
    (root / "app" / "main.py").write_text("print('a')\n")
    first = source_hash(root)
    assert source_hash(root) == first
    (root / "app" / "__pycache__").mkdir()
    (root / "app" / "__pycache__" / "main.cpython-312.pyc").write_bytes(b"junk")
    assert source_hash(root) == first
    (root / "app" / "main.py").write_text("print('b')\n")
    assert source_hash(root) != first
    (root / "app" / "extra.py").write_text("")
    assert source_hash(root) != first


def test_source_hash_depends_on_file_names(tmp_path: Path) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    for root, name in ((one, "a.py"), (two, "b.py")):
        root.mkdir()
        (root / name).write_text("x = 1\n")
    assert source_hash(one) != source_hash(two)


def test_source_hash_rejects_symlinks(tmp_path: Path) -> None:
    (tmp_path / "real.txt").write_text("x")
    (tmp_path / "link.txt").symlink_to(tmp_path / "real.txt")
    with pytest.raises(ValueError, match="symlinks"):
        source_hash(tmp_path)


def test_load_template_requires_matching_directory_name(tmp_path: Path) -> None:
    other = tmp_path / "otro-nombre"
    other.mkdir()
    (other / "template.json").write_text((WEB_LOGIN / "template.json").read_text())
    with pytest.raises(ValueError, match="directory name"):
        load_template(other)


def test_dockerfile_is_hardened_and_reproducible() -> None:
    dockerfile = (WEB_LOGIN / "Dockerfile").read_text()
    assert re.search(r"^FROM python:3\.12-slim$", dockerfile, re.MULTILINE)
    assert ":latest" not in dockerfile
    assert "USER 10001" in dockerfile
    assert "mkdir /data && chown 10001:10001 /data" in dockerfile
    assert "--require-hashes" in dockerfile
    assert not re.search(r"curl|wget|sudo|chmod 777", dockerfile)
    spec = load_template(WEB_LOGIN)
    assert f"EXPOSE {spec.internal_port}" in dockerfile


def test_requirements_are_fully_pinned_with_hashes() -> None:
    text = (WEB_LOGIN / "requirements.txt").read_text()
    requirements = re.findall(r"^([A-Za-z0-9_.-]+)(.*?)\s*\\$", text, re.MULTILINE)
    assert requirements
    assert all(rest.startswith("==") for _, rest in requirements)
    blocks = [b for b in re.split(r"\n(?=[A-Za-z0-9_.-]+==)", text) if "==" in b]
    assert all("--hash=sha256:" in block for block in blocks)
    names = {name.lower() for name, _ in requirements}
    assert {"fastapi", "uvicorn", "argon2-cffi"} <= names


def test_dockerignore_keeps_tests_and_metadata_out_of_the_image() -> None:
    ignored = (WEB_LOGIN / ".dockerignore").read_text().split()
    assert {"tests", "template.json"} <= set(ignored)


def test_template_has_no_symlinks_or_secrets_files() -> None:
    files = [p for p in WEB_LOGIN.rglob("*") if "__pycache__" not in p.parts]
    assert not [p for p in files if p.is_symlink()]
    assert not [p for p in files if p.name in {".env", "id_rsa"} or p.suffix == ".pem"]


def test_template_own_test_suite_passes() -> None:
    pytest.importorskip("argon2")
    pytest.importorskip("fastapi")
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=WEB_LOGIN,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
