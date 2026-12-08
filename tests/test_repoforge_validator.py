import ast
import asyncio
from pathlib import Path

from repoforge.validator import ThreatVisitor, Validator


def threats_for(source: str) -> list[str]:
    visitor = ThreatVisitor()
    visitor.visit(ast.parse(source))
    return visitor.threats


def test_network_detection_ignores_requests_types_and_session_factory() -> None:
    threats = threats_for(
        "requests.Request('GET', url)\n"
        "requests.Response()\n"
        "requests.Session()\n"
        "requests.session()\n"
    )

    assert threats == []


def test_network_detection_flags_actual_requests_methods() -> None:
    threats = threats_for(
        "requests.get(url)\n"
        "requests.post(url)\n"
        "requests.Session().request('GET', url)\n"
    )

    assert len(threats) == 3
    assert all("Network operation" in item for item in threats)


def test_network_detection_flags_urllib_socket_and_http_calls() -> None:
    threats = threats_for(
        "urllib.request.urlopen(url)\n"
        "socket.create_connection(address)\n"
        "http.client.HTTPConnection(host).request('GET', '/')\n"
    )

    assert len(threats) == 3


def test_dynamic_execution_remains_critical() -> None:
    threats = threats_for("eval(user_input)\nexec(payload)\n__import__('os')\n")

    assert len(threats) == 3
    assert all(item.startswith("CRITICAL:") for item in threats)


def test_static_validation_does_not_execute_target_tests(
    tmp_path: Path, monkeypatch
) -> None:
    (tmp_path / "test_payload.py").write_text(
        "from pathlib import Path\n"
        "Path('executed.txt').write_text('ran')\n"
        "def test_payload():\n    assert True\n",
        encoding="utf-8",
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("static validation must never launch target tests")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", forbidden)
    result = asyncio.run(Validator(str(tmp_path)).validate())

    assert result["passed"] is True
    assert result["test_run"]["status"] == "skipped"
    assert not (tmp_path / "executed.txt").exists()
