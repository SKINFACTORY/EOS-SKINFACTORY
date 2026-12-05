from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from eos_deployer.docker_runtime import DockerRuntime, ForeignResourceError


def runtime(client: Any, tmp_path: Path) -> DockerRuntime:
    return DockerRuntime(client, routes_dir=tmp_path, poll_interval_s=0)


def client_with_states(*states: dict[str, Any]) -> MagicMock:
    client = MagicMock()
    client.api.inspect_container.side_effect = [{"State": s} for s in states]
    return client


def test_wait_healthy_returns_true_once_healthy(tmp_path: Path) -> None:
    client = client_with_states(
        {"Running": True, "Health": {"Status": "starting"}},
        {"Running": True, "Health": {"Status": "healthy"}},
    )
    assert runtime(client, tmp_path).wait_healthy("c", 5) is True


@pytest.mark.parametrize(
    "state",
    [
        {"Running": True, "Health": {"Status": "unhealthy"}},
        {"Running": False, "Health": {"Status": "starting"}},
    ],
)
def test_wait_healthy_false_for_unhealthy_or_stopped(
    tmp_path: Path, state: dict[str, Any]
) -> None:
    assert runtime(client_with_states(state), tmp_path).wait_healthy("c", 5) is False


def test_wait_healthy_times_out(tmp_path: Path) -> None:
    client = MagicMock()
    client.api.inspect_container.return_value = {
        "State": {"Running": True, "Health": {"Status": "starting"}}
    }
    assert runtime(client, tmp_path).wait_healthy("c", 0) is False


def test_stop_and_remove_refuses_containers_it_does_not_manage(
    tmp_path: Path,
) -> None:
    client = MagicMock()
    client.containers.get.return_value.labels = {"com.docker.compose.project": "x"}
    with pytest.raises(ForeignResourceError):
        runtime(client, tmp_path).stop_and_remove("postgres")
    client.containers.get.return_value.stop.assert_not_called()
    client.containers.get.return_value.remove.assert_not_called()


def test_stop_and_remove_never_deletes_volumes(tmp_path: Path) -> None:
    client = MagicMock()
    container = client.containers.get.return_value
    container.labels = {"eos.app": "mi-app"}
    runtime(client, tmp_path).stop_and_remove("eos-app-mi-app-v1")
    container.stop.assert_called_once()
    container.remove.assert_called_once_with(v=False)
    client.volumes.get.assert_not_called()


def test_build_requires_an_existing_context(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        runtime(MagicMock(), tmp_path).build_image(tmp_path / "missing", "eos-app/a:1")


def test_ensure_network_creates_an_internal_network_once(tmp_path: Path) -> None:
    client = MagicMock()
    client.networks.list.return_value = []
    runtime(client, tmp_path).ensure_network()
    kwargs = client.networks.create.call_args.kwargs
    assert kwargs["internal"] is True
    client.networks.list.return_value = [object()]
    client.networks.create.reset_mock()
    runtime(client, tmp_path).ensure_network()
    client.networks.create.assert_not_called()
