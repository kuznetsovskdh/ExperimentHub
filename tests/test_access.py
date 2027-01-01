import httpx
import pytest
from fastapi import HTTPException
from conftest import EH_BASE
from access import require_token


def test_unconfigured_is_read_only(monkeypatch):
    monkeypatch.delenv("EH_SERVICE_TOKEN", raising=False)
    with pytest.raises(HTTPException) as exc:
        require_token(None)
    assert exc.value.status_code == 503


@pytest.mark.live
@pytest.mark.parametrize("method,path", [
    ("POST", "/experiments/"),
    ("POST", "/experiments/0/stop"),
    ("POST", "/experiments/0/resume"),
    ("DELETE", "/experiments/0?force=true"),
    ("GET", "/experiments/0/assignment?entity_id=x"),
    ("POST", "/experiments/0/events"),
    ("GET", "/experiments/0/results?metric_name=x&persist=yes"),
])
def test_writes_require_token(method, path):
    with httpx.Client(base_url=EH_BASE) as client:
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            response = client.request(method, path, headers=headers)
            assert response.status_code == 401
            assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.live
def test_public_read():
    assert httpx.get(EH_BASE + "/experiments/").status_code == 200
    assert httpx.get(EH_BASE + "/experiments/0/results?metric_name=x").status_code == 404
