from pathlib import Path

import pytest

from rat.core.method import Method
from rat.core.request_body import BodyFieldType
from rat.core.requests import RequestStorage, is_valid_name


class TestRequest:
    def test_route_points_to_requests_dir(self, rat_project: Path, make_request):
        req = make_request(name="get-user")

        assert req.route == rat_project / "requests" / "get-user.rat.yaml"

    def test_list_fields_default_to_empty(self, make_request):
        req = make_request()

        assert req.body_base == {}
        assert req.headers_required == []

    def test_url_combines_base_url_and_endpoint(self, make_request):
        req = make_request(name="get-user", base_url="https://api.example.com", endpoint="/users/1")

        assert req.url == "https://api.example.com/users/1"

    @pytest.mark.parametrize(
        "base_url, endpoint, expected",
        [
            ("http://localhost:8080/", "/auth", "http://localhost:8080/auth"),
            ("http://localhost:6767", "auth", "http://localhost:6767/auth"),
            ("http://localhost:8080/", "auth", "http://localhost:8080/auth"),
            ("http://localhost:6767", "/auth", "http://localhost:6767/auth"),
            ("http://localhost:8080/api/", "/v1/users", "http://localhost:8080/api/v1/users"),
        ],
    )
    def test_url_normalizes_base_url_and_endpoint(self, make_request, base_url, endpoint, expected):
        req = make_request(name="get-user", base_url=base_url, endpoint=endpoint)

        assert req.base_url == base_url.rstrip("/")
        assert req.endpoint.startswith("/")
        assert req.url == expected

    def test_complete_endpoint_without_base_url_is_left_untouched(self, make_request):
        req = make_request(name="get-user", endpoint="https://api.example.com/users/1")

        assert req.base_url == ""
        assert req.url == "https://api.example.com/users/1"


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

    def test_save_converts_body_type_markers_to_plain_values(self, rat_project: Path, make_request):
        req = make_request(
            name="create-user",
            body_base={"user": BodyFieldType.STRING, "tags": [BodyFieldType.INT]},
        )

        RequestStorage.save(req)

        loaded = RequestStorage.load("create-user")
        assert loaded is not None
        assert loaded.body_base == {"user": "STRING", "tags": ["INT"]}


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
