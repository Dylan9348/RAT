from pathlib import Path

import pytest

from rat.core.method import Method
from rat.core.requests import Request, RequestStorage, is_valid_name


class TestRequest:
    def test_route_points_to_requests_dir(self, rat_project: Path, make_request):
        req = make_request(name="get-user")

        assert req.route == rat_project / "requests" / "get-user.rat.yaml"

    def test_list_fields_default_to_empty(self, make_request):
        req = make_request()

        assert req.body_base == {}
        assert req.headers_required == []

    def test_send_passes_method_endpoint_body_and_headers(self, monkeypatch, make_request):
        captured = {}

        def fake_request(method, endpoint, data=None, headers=None):
            captured.update(method=method, endpoint=endpoint, data=data, headers=headers)
            return "sentinel-response"

        monkeypatch.setattr("rat.core.requests.requests.request", fake_request)

        req = make_request(
            name="create-user",
            endpoint="https://api.example.com/users",
            method=Method.POST,
        )
        result = req.send({"name": "naly"}, {"Accept": "application/json"})

        assert result == "sentinel-response"
        assert captured["method"] is Method.POST
        assert captured["endpoint"] == "https://api.example.com/users"
        assert captured["data"] == {"name": "naly"}
        assert captured["headers"] == {"Accept": "application/json"}


class TestRequestStorage:
    def test_save_and_load_roundtrip(self, rat_project: Path, make_request):
        req = make_request(
            name="create-user",
            method=Method.POST,
            description="Creates a user",
            body_base={"name": "string", "age": "int"},
            headers_required=["Authorization"],
            authorization_type="Bearer",
            authorization_value="token-123",
        )

        RequestStorage.save(req)

        assert req.route.is_file()

        loaded = RequestStorage.load("create-user")
        assert loaded is not None

        assert loaded == req
        assert loaded.name == "create-user"
        assert loaded.method == Method.POST
        assert loaded.body_base == {"name": "string", "age": "int"}
        assert loaded.headers_required == ["Authorization"]

    def test_load_missing_request_returns_none(self, rat_project: Path):
        assert RequestStorage.load("does-not-exist") is None


class TestIsValidName:
    @pytest.mark.parametrize("name", ["get-user", "req", "a", "user_1", "v1.2-beta"])
    def test_accepts_normal_names(self, name):
        assert is_valid_name(name) is True

    @pytest.mark.parametrize(
        "name",
        ["", "sub/evil", "../escape", ".hidden", "..", "with space", "a\\b"],
    )
    def test_rejects_unsafe_names(self, name):
        assert is_valid_name(name) is False
