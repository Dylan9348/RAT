import json
import re
from pathlib import Path

import pytest
import requests
from colorama import Fore

from rat.core.method import Method
from rat.core.query_param import QueryParam
from rat.core.request_body import BodyFieldType
from rat.core.requests import Request
from rat.sdk.request import RequestManager, format_request, format_response

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


class FakeResponse(requests.Response):
    """Stand-in for requests.Response so tests never touch the network."""

    def __init__(self, status_code: int = 200, reason: str = "OK", text: str = ""):
        super().__init__()
        self.status_code = status_code
        self.reason = reason
        self._content = text.encode("utf-8")


class TestRequestManager:
    def test_save_writes_request_file(self, rat_project: Path, make_request):
        req = make_request(name="get-user")

        RequestManager.save(req)

        assert (rat_project / "requests" / "get-user.rat.yaml").is_file()

    def test_save_existing_without_replace_exits(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))
        duplicate = make_request(name="get-user", base_url="https://other.example.com", endpoint="/")

        with pytest.raises(SystemExit) as exc_info:
            RequestManager.save(duplicate)

        assert exc_info.value.code == 1
        # The original file is untouched.
        original = RequestManager.get("get-user")
        assert original.endpoint == "/users/1"

    def test_save_with_replace_overwrites(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))
        replacement = make_request(name="get-user", method=Method.DELETE)

        RequestManager.save(replacement, replace=True)

        assert RequestManager.get("get-user").method == Method.DELETE

    def test_get_returns_saved_request(self, rat_project: Path, make_request):
        saved = make_request(name="get-user", method=Method.PUT)
        RequestManager.save(saved)

        assert RequestManager.get("get-user").method == Method.PUT

    def test_get_missing_request_exits(self, rat_project: Path):
        with pytest.raises(SystemExit) as exc_info:
            RequestManager.get("ghost")

        assert exc_info.value.code == 1

    def test_remove_deletes_request_file(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))

        RequestManager.remove("get-user")

        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_exists_true_when_file_present(self, rat_project: Path):
        (rat_project / "requests" / "get-user.rat.yaml").touch()

        assert RequestManager.exists("get-user") is True

    def test_exists_false_when_file_absent(self, rat_project: Path):
        assert RequestManager.exists("get-user") is False

    def test_get_list_returns_saved_names(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))
        RequestManager.save(make_request(name="create-user"))
        # Files without the .rat.yaml suffix must be ignored.
        (rat_project / "requests" / "README.md").touch()

        names = RequestManager.get_list()

        assert names == ["create-user", "get-user"]

    def test_get_list_fails_when_requests_directory_is_missing(self, rat_project: Path):
        (rat_project / "requests").rmdir()

        with pytest.raises(SystemExit) as exc_info:
            RequestManager.get_list()

        assert exc_info.value.code == 1

    def test_get_list_empty_project(self, rat_project: Path):
        assert RequestManager.get_list() == []


class TestRequestManagerEdit:
    def test_rename_moves_the_request_file(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="old-name"))

        RequestManager.edit("old-name", make_request(name="new-name"))

        assert not (rat_project / "requests" / "old-name.rat.yaml").exists()
        assert RequestManager.get("new-name").name == "new-name"

    def test_same_name_edit_overwrites_in_place(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="get-user"))

        RequestManager.edit("get-user", make_request(name="get-user", method=Method.POST))

        assert RequestManager.get("get-user").method == Method.POST

    def test_edit_requires_existing_request(self, rat_project: Path, make_request):
        with pytest.raises(SystemExit) as exc_info:
            RequestManager.edit("ghost", make_request(name="ghost"))

        assert exc_info.value.code == 1
        assert not (rat_project / "requests" / "ghost.rat.yaml").exists()

    def test_rename_collision_exits(self, rat_project: Path, make_request):
        RequestManager.save(make_request(name="first"))
        RequestManager.save(make_request(name="second"))

        with pytest.raises(SystemExit) as exc_info:
            RequestManager.edit("first", make_request(name="second"))

        assert exc_info.value.code == 1
        assert RequestManager.get("first").name == "first"
        assert RequestManager.get("second").name == "second"


class TestSaveNameValidation:
    @pytest.mark.parametrize("name", ["", "sub/evil", "../escape", ".hidden"])
    def test_save_invalid_name_exits_without_writing(self, rat_project: Path, make_request, name):
        req = make_request(name=name)

        with pytest.raises(SystemExit) as exc_info:
            RequestManager.save(req)

        assert exc_info.value.code == 1
        assert not (rat_project / "requests" / f"{name}.rat.yaml").exists()


@pytest.fixture
def fake_request(monkeypatch) -> list[dict]:
    """Replace the real HTTP call, record every call and answer a fake 201."""
    class RequestCalls(list):
        timeouts: list[float | None]

    calls = RequestCalls()
    calls.timeouts = []

    def _fake_request(method, endpoint, json=None, headers=None, timeout=None):
        calls.append({"method": method, "endpoint": endpoint, "json": json, "headers": headers})
        calls.timeouts.append(timeout)
        return FakeResponse(status_code=201, reason="Created", text="{\"id\": 1}")

    monkeypatch.setattr("rat.sdk.request.requests.request", _fake_request)
    return calls


class TestRequestManagerSend:
    def test_send_passes_method_endpoint_body_and_headers(self, make_request, fake_request):
        req = make_request(name="create-user", method=Method.POST, endpoint="/users")

        resp = RequestManager.send(req, body={"name": "naly"}, headers={"Accept": "application/json"})

        assert resp.status_code == 201
        assert fake_request == [
            {
                "method": Method.POST,
                "endpoint": "https://api.example.com/users",
                "json": {"name": "naly"},
                "headers": {"Accept": "application/json"},
            },
        ]
        assert fake_request.timeouts == [20]

    def test_send_uses_the_complete_url(self, make_request, fake_request):
        req = make_request(name="get-user", base_url="http://localhost:8080/", endpoint="users")

        RequestManager.send(req)

        assert fake_request[0]["endpoint"] == "http://localhost:8080/users"

    def test_send_without_body_and_headers(self, make_request, fake_request):
        req = make_request(name="get-user")

        RequestManager.send(req)

        assert fake_request[0]["json"] is None
        assert fake_request[0]["headers"] is None

    def test_send_base_url_overrides_the_saved_base_url(self, make_request, fake_request):
        req = make_request(name="get-user", base_url="http://localhost:8080", endpoint="/users")

        RequestManager.send(req, base_url="http://localhost:9090/")

        assert fake_request[0]["endpoint"] == "http://localhost:9090/users"

    def test_send_appends_query_params(self, make_request, fake_request):
        req = make_request(
            name="search",
            endpoint="/search",
            query_params=[
                QueryParam(name="a", value="b", required=True),
                QueryParam(name="c", value="d", required=True),
            ],
        )

        RequestManager.send(req)

        assert fake_request[0]["endpoint"] == "https://api.example.com/search?a=b&c=d"

    def test_send_base_url_override_appends_query_params(self, make_request, fake_request):
        req = make_request(
            name="search",
            base_url="http://localhost:8080",
            endpoint="/search",
            query_params=[QueryParam(name="a", value="b", required=True)],
        )

        RequestManager.send(req, base_url="http://localhost:9090/")

        assert fake_request[0]["endpoint"] == "http://localhost:9090/search?a=b"

    def test_send_base_url_override_drops_query_and_fragment(self, make_request, fake_request):
        req = make_request(name="search", endpoint="/search")

        RequestManager.send(req, base_url="https://api.example.com/v2/?x=1#frag")

        assert fake_request[0]["endpoint"] == "https://api.example.com/v2/search"

    def test_send_network_error_exits(self, monkeypatch, make_request):
        def broken_request(*args, **kwargs):
            raise requests.ConnectionError("boom")

        monkeypatch.setattr("rat.sdk.request.requests.request", broken_request)
        req = make_request(name="get-user")

        with pytest.raises(SystemExit) as exc_info:
            RequestManager.send(req)

        assert exc_info.value.code == 1


class TestFormatRequest:
    def test_full_request(self):
        req = Request(
            name="create-user",
            base_url="https://api.example.com",
            endpoint="/users",
            method=Method.POST,
            description="Creates a user",
            body_base={"name": "string", "age": BodyFieldType.INT},
            headers_required=["Authorization", "Accept"],
        )

        out = strip_ansi(format_request(req))

        assert "POST https://api.example.com/users" in out
        assert "Creates a user" in out
        assert "BODY" in out
        assert "name: string" in out
        assert "age: INT" in out
        assert "HEADERS" in out
        assert "- Authorization" in out
        assert "- Accept" in out

    def test_shows_the_complete_url(self):
        req = Request(name="get-user", base_url="http://localhost:8080/", endpoint="auth", method=Method.GET)

        out = strip_ansi(format_request(req))

        assert "GET http://localhost:8080/auth" in out

    def test_highlights_path_parameters(self):
        req = Request(
            name="get-user",
            base_url="http://localhost:8080",
            endpoint="/users/{id}",
            method=Method.GET,
        )

        out = format_request(req)

        assert f"{Fore.CYAN}{{id}}{Fore.RESET}" in out
        assert "http://localhost:8080/users/" in strip_ansi(out)

    def test_shows_query_params(self):
        req = Request(
            name="search",
            base_url="https://api.example.com",
            endpoint="/search",
            method=Method.GET,
            query_params=[
                QueryParam(name="a", value="b", required=True),
                QueryParam(name="c", value="", required=True),
            ],
        )

        out = strip_ansi(format_request(req))

        assert "GET https://api.example.com/search?a=b&c=" in out

    def test_shows_required_query_params_without_a_value(self):
        req = Request(
            name="search",
            base_url="https://api.example.com",
            endpoint="/search",
            method=Method.GET,
            query_params=[QueryParam(name="q", value=None, required=True)],
        )

        out = strip_ansi(format_request(req))

        assert "GET https://api.example.com/search?q" in out

    def test_omits_unselected_optional_query_params(self):
        req = Request(
            name="search",
            base_url="https://api.example.com",
            endpoint="/search",
            method=Method.GET,
            query_params=[QueryParam(name="c", value=None, required=False)],
        )

        out = strip_ansi(format_request(req))

        assert "GET https://api.example.com/search" in out
        assert "?c=" not in out

    def test_minimal_request(self):
        req = Request(name="get-user", base_url="https://api.example.com", endpoint="/", method=Method.GET)

        out = strip_ansi(format_request(req))

        assert "GET https://api.example.com/" in out
        assert "BODY" not in out
        assert "HEADERS" not in out
        assert "AUTHORIZATION" not in out

    def test_nested_body_values(self):
        req = Request(
            name="create-user",
            base_url="https://api.example.com",
            endpoint="/",
            method=Method.POST,
            body_base={"user": {"name": "string"}, "tags": [BodyFieldType.INT]},
        )

        out = format_request(req)

        assert "user: {name: string}" in out
        assert "tags: [INT]" in out

class TestFormatResponse:
    def test_default_shows_status_line_and_body(self):
        resp = FakeResponse(status_code=200, reason="OK", text="{\"id\": 1}")
        resp.headers = {"Content-Type": "application/json"}

        out = format_response(resp, elapsed=0.125)

        assert out == '200 OK (0.125s)\n\nHEADERS\n  Content-Type: application/json\n\n{\n  "id": 1\n}'

    def test_default_leaves_non_json_bodies_untouched(self):
        resp = FakeResponse(status_code=200, reason="OK", text="plain text")

        out = format_response(resp, elapsed=0.5)

        assert out == "200 OK (0.500s)\n\nHEADERS\n\n\nplain text"

    def test_body_only_pretty_prints_json(self):
        resp = FakeResponse(status_code=200, text="{\"id\": 1}")

        assert format_response(resp, body_only=True) == '{\n  "id": 1\n}'

    def test_code_only(self):
        resp = FakeResponse(status_code=404, reason="Not Found", text="")

        assert format_response(resp, code_only=True) == "404"

    def test_body_only(self):
        resp = FakeResponse(status_code=200, text="plain text")

        assert format_response(resp, body_only=True) == "plain text"

    def test_as_json_parses_the_body(self):
        resp = FakeResponse(status_code=201, text="{\"id\": 1}")
        resp.headers = {"Content-Type": "application/json"}

        out = format_response(resp, as_json=True, elapsed=0.25)

        assert json.loads(out) == {
            "code": 201,
            "headers": {"Content-Type": "application/json"},
            "time": 0.25,
            "body": {"id": 1},
        }

    def test_as_json_with_a_body_that_is_not_json(self):
        resp = FakeResponse(status_code=200, text="plain text")

        out = format_response(resp, as_json=True, elapsed=0.25)

        assert json.loads(out) == {
            "code": 200,
            "headers": {},
            "time": 0.25,
            "body": "plain text",
        }
