"""Tests for the click commands in rat.commands.request."""
import json
import re

import pytest
import requests
from click.testing import CliRunner

from rat.cli import cli
from rat.core.method import Method
from rat.core.query_param import QueryParam
from rat.core.request_body import BodyFieldType
from rat.sdk.request import RequestManager

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


class FakeResponse:
    """Stand-in for requests.Response so tests never touch the network."""

    def __init__(self, status_code: int = 200, reason: str = "OK", text: str = ""):
        self.status_code = status_code
        self.reason = reason
        self.text = text
        self.headers = {"Content-Type": "application/json"}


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


class TestEditCommand:
    def test_edits_endpoint(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["edit", "get-user", "-e", "/users/2"])

        assert result.exit_code == 0, result.output
        assert RequestManager.get("get-user").endpoint == "/users/2"

    def test_edits_method_and_description(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["edit", "get-user", "-m", "POST", "-d", "Creates a user"])

        assert result.exit_code == 0, result.output
        req = RequestManager.get("get-user")
        assert req.method == Method.POST
        assert req.description == "Creates a user"

    def test_renames_the_request(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="old-name"))

        result = runner.invoke(cli, ["edit", "old-name", "-n", "new-name"])

        assert result.exit_code == 0, result.output
        assert (rat_project / "requests" / "new-name.rat.yaml").is_file()
        assert not (rat_project / "requests" / "old-name.rat.yaml").is_file()

    def test_missing_request_fails(self, rat_project, runner):
        result = runner.invoke(cli, ["edit", "ghost", "-e", "https://api.example.com"])

        assert result.exit_code == 1
        assert "doesn't exist" in result.output

    def test_invalid_method_fails(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["edit", "get-user", "-m", "BANANA"])

        assert result.exit_code == 1
        assert "BANANA" in result.output

    def test_rename_collision_fails(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="first"))
        RequestManager.save(make_request(name="second"))

        result = runner.invoke(cli, ["edit", "first", "-n", "second"])

        assert result.exit_code == 1
        assert RequestManager.get("first").name == "first"
        assert RequestManager.get("second").name == "second"

    def test_rejects_repeated_slashes(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user", endpoint="/users/{id}"))

        result = runner.invoke(cli, ["edit", "get-user", "-e", "/users//{id}"])

        assert result.exit_code == 1
        assert "consecutive slashes" in result.output
        assert RequestManager.get("get-user").endpoint == "/users/{id}"

    def test_rejects_query_parameters(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user", endpoint="/users/{id}"))

        result = runner.invoke(cli, ["edit", "get-user", "-e", "/users/{id}?expand=posts"])

        assert result.exit_code == 1
        assert "query parameters" in result.output
        assert RequestManager.get("get-user").endpoint == "/users/{id}"

    def test_rejects_complete_urls(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user", endpoint="/users/{id}"))

        result = runner.invoke(cli, ["edit", "get-user", "-e", "https://api.example.com/users/{id}"])

        assert result.exit_code == 1
        assert "must be a path" in result.output
        assert RequestManager.get("get-user").endpoint == "/users/{id}"

    def test_replaces_query_params(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="search"))

        result = runner.invoke(
            cli,
            ["edit", "search", "--query-param", "a=b", "--optional-query-param", "c"],
        )

        assert result.exit_code == 0, result.output
        req = RequestManager.get("search")
        assert [(param.name, param.value, param.required) for param in req.query_params] == [
            ("a", "b", True),
            ("c", None, False),
        ]

    def test_replaces_query_params_with_short_flags(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="search"))

        result = runner.invoke(cli, ["edit", "search", "-Q", "a", "-O", "c"])

        assert result.exit_code == 0, result.output
        assert RequestManager.get("search").query_params == [
            QueryParam(name="a", value=None, required=True),
            QueryParam(name="c", value=None, required=False),
        ]

    def test_without_query_options_keeps_existing_query_params(self, rat_project, runner, make_request):
        RequestManager.save(
            make_request(name="search", query_params=[QueryParam(name="a", value="b", required=True)])
        )

        result = runner.invoke(cli, ["edit", "search", "-d", "Search things"])

        assert result.exit_code == 0, result.output
        assert RequestManager.get("search").query_params == [QueryParam(name="a", value="b", required=True)]

    def test_replaces_headers(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user", headers_required=["Authorization"]))

        result = runner.invoke(cli, ["edit", "get-user", "-H", "Accept=application/json"])

        assert result.exit_code == 0, result.output
        assert RequestManager.get("get-user").headers_required == ["Accept=application/json"]

    def test_edits_body_example(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="create-user", body_base={"name": "STRING"}))

        result = runner.invoke(cli, ["edit", "create-user", "--body", '{"name": "naly", "age": 25}'])

        assert result.exit_code == 0, result.output
        assert RequestManager.get("create-user").body_base == {"name": "STRING", "age": "INT"}

    def test_without_header_option_keeps_existing_headers(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user", headers_required=["Authorization"]))

        result = runner.invoke(cli, ["edit", "get-user", "-d", "Get a user"])

        assert result.exit_code == 0, result.output
        assert RequestManager.get("get-user").headers_required == ["Authorization"]


class TestRemoveCommand:
    def test_rm_prompts_before_deleting(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["rm", "get-user"], input="y\n")

        assert result.exit_code == 0, result.output
        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_rm_declines_deletion(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["rm", "get-user"], input="n\n")

        assert result.exit_code == 0, result.output
        assert (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_rm_force_skips_confirmation(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["rm", "get-user", "--force"])

        assert result.exit_code == 0, result.output
        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()


class TestNewCommand:
    def test_rejects_invalid_method(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "get-user", "-u", "https://api.example.com", "-m", "FOO"])

        assert result.exit_code == 1
        assert "FOO" in result.output
        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_creates_the_request_file(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "get-user", "-u", "https://api.example.com", "-e", "/users/1", "-m", "GET"])

        assert result.exit_code == 0, result.output
        assert (rat_project / "requests" / "get-user.rat.yaml").is_file()

    def test_rejects_empty_name(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "", "-u", "https://api.example.com", "-m", "GET"])

        assert result.exit_code == 1
        assert "invalid request name" in result.output
        assert not (rat_project / "requests" / ".rat.yaml").exists()

    def test_rejects_names_with_path_separators(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "sub/evil", "-u", "https://api.example.com", "-m", "GET"])

        assert result.exit_code == 1
        assert "invalid request name" in result.output
        assert not (rat_project / "requests" / "sub").exists()

    def test_rejects_repeated_slashes(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "get-user", "-u", "https://api.example.com", "-e", "/users//{id}", "-m", "GET"],
        )

        assert result.exit_code == 1
        assert "consecutive slashes" in result.output
        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_rejects_query_parameters(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "get-user", "-u", "https://api.example.com", "-e", "/users/{id}?expand=posts", "-m", "GET"],
        )

        assert result.exit_code == 1
        assert "query parameters" in result.output
        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_rejects_complete_urls(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "get-user", "-u", "https://api.example.com", "-e", "https://api.example.com/users/{id}", "-m", "GET"],
        )

        assert result.exit_code == 1
        assert "must be a path" in result.output
        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_saves_the_type_of_every_body_field(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "login", "-u", "https://api.example.com", "-e", "/login", "-m", "POST", "-b", "{\"user\": \"dylan67\", \"age\": 25}"],
        )

        assert result.exit_code == 0, result.output
        req = RequestManager.get("login")
        # BodyFieldType markers are stored as plain strings by RequestStorage.
        assert req.body_base == {"user": "STRING", "age": "INT"}

    def test_without_body_saves_an_empty_body_base(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "get-user", "-u", "https://api.example.com", "-m", "GET"])

        assert result.exit_code == 0, result.output
        req = RequestManager.get("get-user")
        assert req.body_base == {}
        # Without -e the endpoint defaults to the API root.
        assert req.endpoint == "/"
        assert req.url == "https://api.example.com/"

    def test_base_url_option_sets_the_base_url(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "login", "-e", "login", "-u", "https://api.example.com/", "-m", "POST"],
        )

        assert result.exit_code == 0, result.output
        req = RequestManager.get("login")
        assert req.base_url == "https://api.example.com"
        assert req.endpoint == "/login"
        assert req.url == "https://api.example.com/login"

    def test_old_url_option_is_gone(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "login", "-u", "https://api.example.com", "-e", "/login", "--url", "https://api.example.com", "-m", "POST"],
        )

        assert result.exit_code != 0

    def test_invalid_body_fails(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "login", "-u", "https://api.example.com", "-m", "POST", "-b", "{bad"])

        assert result.exit_code == 1
        assert "invalid body" in result.output
        assert not (rat_project / "requests" / "login.rat.yaml").exists()

    def test_saves_required_query_params(self, rat_project, runner):
        result = runner.invoke(
            cli,
            [
                "new",
                "search",
                "-u",
                "https://api.example.com",
                "-e",
                "/search",
                "-m",
                "GET",
                "--query-param",
                "a=b",
                "--query-param",
                "c=d",
            ],
        )

        assert result.exit_code == 0, result.output
        req = RequestManager.get("search")
        assert req.query_params == [
            QueryParam(name="a", value="b", required=True),
            QueryParam(name="c", value="d", required=True),
        ]

    def test_saves_optional_query_params(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "search", "-u", "https://api.example.com", "-m", "GET", "--optional-query-param", "c"],
        )

        assert result.exit_code == 0, result.output
        assert RequestManager.get("search").query_params == [
            QueryParam(name="c", value=None, required=False)
        ]

    def test_allows_empty_query_values(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "search", "-u", "https://api.example.com", "-m", "GET", "--query-param", "a="],
        )

        assert result.exit_code == 0, result.output
        assert RequestManager.get("search").query_params == [
            QueryParam(name="a", value="", required=True)
        ]

    def test_allows_duplicate_query_names(self, rat_project, runner):
        result = runner.invoke(
            cli,
            [
                "new",
                "search",
                "-u",
                "https://api.example.com",
                "-m",
                "GET",
                "--query-param",
                "tag=a",
                "--query-param",
                "tag=b",
            ],
        )

        assert result.exit_code == 0, result.output
        assert [param.name for param in RequestManager.get("search").query_params] == ["tag", "tag"]

    def test_saves_required_query_params_without_values(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "search", "-u", "https://api.example.com", "-m", "GET", "--query-param", "just-a-name"],
        )

        assert result.exit_code == 0, result.output
        assert RequestManager.get("search").query_params == [
            QueryParam(name="just-a-name", value=None, required=True)
        ]

    def test_short_query_param_flags(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "search", "-u", "https://api.example.com", "-m", "GET", "-Q", "a=b", "-O", "c"],
        )

        assert result.exit_code == 0, result.output
        assert RequestManager.get("search").query_params == [
            QueryParam(name="a", value="b", required=True),
            QueryParam(name="c", value=None, required=False),
        ]

    def test_rejects_empty_query_param_name(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "search", "-u", "https://api.example.com", "-m", "GET", "--query-param", "=value"],
        )

        assert result.exit_code == 1
        assert "name cannot be empty" in result.output
        assert not (rat_project / "requests" / "search.rat.yaml").exists()

    def test_rejects_invalid_optional_query_param(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "search", "-u", "https://api.example.com", "-m", "GET", "--optional-query-param", "a=b"],
        )

        assert result.exit_code == 1
        assert "must be only a name" in result.output
        assert not (rat_project / "requests" / "search.rat.yaml").exists()

    def test_saves_headers(self, rat_project, runner):
        result = runner.invoke(
            cli,
            [
                "new",
                "get-user",
                "-u",
                "https://api.example.com",
                "-m",
                "GET",
                "-H",
                "Authorization=Bearer token",
                "-H",
                "Accept=application/json",
            ],
        )

        assert result.exit_code == 0, result.output
        assert RequestManager.get("get-user").headers_required == [
            "Authorization=Bearer token",
            "Accept=application/json",
        ]

    def test_saves_header_names_without_values(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "get-user", "-u", "https://api.example.com", "-m", "GET", "-H", "Authorization"],
        )

        assert result.exit_code == 0, result.output
        assert RequestManager.get("get-user").headers_required == ["Authorization"]

    def test_rejects_empty_header_name(self, rat_project, runner):
        result = runner.invoke(
            cli,
            ["new", "get-user", "-u", "https://api.example.com", "-m", "GET", "-H", "=value"],
        )

        assert result.exit_code == 1
        assert "name cannot be empty" in result.output
        assert not (rat_project / "requests" / "get-user.rat.yaml").exists()

    def test_list_body_saves_the_parsed_body_base(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "create-users", "-u", "https://api.example.com", "-m", "POST", "-b", '["string", 1]'])

        assert result.exit_code == 0, result.output
        assert RequestManager.get("create-users").body_base == ["STRING", "INT"]

    @pytest.mark.parametrize("str_body, expected", [
        ("42", "INT"),
        ("3.14", "FLOAT"),
        ("true", "BOOL"),
        ('"hello"', "STRING"),
        ("null", "ANY"),
    ])
    def test_scalar_body_saves_its_field_type(self, rat_project, runner, str_body, expected):
        result = runner.invoke(cli, ["new", "login", "-u", "https://api.example.com", "-m", "POST", "-b", str_body])

        assert result.exit_code == 0, result.output
        # BodyFieldType markers are stored as plain strings by RequestStorage.
        assert RequestManager.get("login").body_base == expected


class TestNewCommandBodyTypes:
    """Creating a request with a body of every supported JSON shape."""

    @pytest.mark.parametrize("str_body, expected", [
        pytest.param(
            '{"name": "dylan", "age": 25, "height": 1.8, "active": true, "nickname": null}',
            {"name": "STRING", "age": "INT", "height": "FLOAT", "active": "BOOL", "nickname": "ANY"},
            id="flat object with every scalar",
        ),
        pytest.param(
            '{"user": {"name": "dylan", "age": 25}}',
            {"user": {"name": "STRING", "age": "INT"}},
            id="nested object",
        ),
        pytest.param(
            '{"tags": [1, "two", true, null, 1.5]}',
            {"tags": ["INT", "STRING", "BOOL", "ANY", "FLOAT"]},
            id="object with a list value",
        ),
        pytest.param(
            '[{"id": 1}, {"id": 2}]',
            [{"id": "INT"}, {"id": "INT"}],
            id="list of objects",
        ),
        pytest.param(
            '{"items": [{"price": 1.5}]}',
            {"items": [{"price": "FLOAT"}]},
            id="object with a list of objects",
        ),
        pytest.param(
            '{"a": {"b": {"c": [true]}}}',
            {"a": {"b": {"c": ["BOOL"]}}},
            id="deeply nested",
        ),
        pytest.param(
            "{}",
            "DICT",
            id="empty object",
        ),
        pytest.param(
            "[]",
            "LIST",
            id="empty list",
        ),
        pytest.param(
            '{"type": "int", "note": "string"}',
            {"type": "INT", "note": "STRING"},
            id="string values that name a type",
        ),
    ])
    def test_body_shape_roundtrip(self, rat_project, runner, str_body, expected):
        result = runner.invoke(
            cli,
            ["new", "login", "-u", "https://api.example.com", "-m", "POST", "-b", str_body],
        )

        assert result.exit_code == 0, result.output
        # BodyFieldType markers are stored as plain strings by RequestStorage.
        assert RequestManager.get("login").body_base == expected


class TestShowCommand:
    def test_shows_request_details(self, rat_project, runner, make_request):
        RequestManager.save(
            make_request(
                name="create-user",
                method=Method.POST,
                endpoint="/users",
                description="Creates a user",
                body_base={"name": "string", "age": "int"},
            )
        )

        result = runner.invoke(cli, ["show", "create-user"])

        assert result.exit_code == 0, result.output
        output = strip_ansi(result.output)
        assert "POST https://api.example.com/users" in output
        assert "Creates a user" in output
        assert "BODY" in output
        assert "name: string" in output
        assert "age: int" in output

    def test_minimal_request_shows_only_header(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["show", "get-user"])

        assert result.exit_code == 0, result.output
        output = strip_ansi(result.output)
        assert "GET https://api.example.com/users/1" in output
        assert "BODY" not in output

    def test_shows_the_complete_url(self, rat_project, runner, make_request):
        RequestManager.save(
            make_request(
                name="login",
                method=Method.POST,
                base_url="http://localhost:8080/",
                endpoint="auth",
            )
        )

        result = runner.invoke(cli, ["show", "login"])

        assert result.exit_code == 0, result.output
        assert "POST http://localhost:8080/auth" in strip_ansi(result.output)

    def test_shows_query_params(self, rat_project, runner, make_request):
        RequestManager.save(
            make_request(
                name="search",
                endpoint="/search",
                query_params=[
                    QueryParam(name="a", value="b", required=True),
                    QueryParam(name="c", value="", required=True),
                ],
            )
        )

        result = runner.invoke(cli, ["show", "search"])

        assert result.exit_code == 0, result.output
        assert "GET https://api.example.com/search?a=b&c=" in strip_ansi(result.output)

    def test_missing_request_fails(self, rat_project, runner):
        result = runner.invoke(cli, ["show", "ghost"])

        assert result.exit_code == 1
        assert "doesn't exist" in result.output

    def test_invalid_saved_endpoint_fails_cleanly(self, rat_project, runner):
        (rat_project / "requests" / "bad.rat.yaml").write_text(
            "name: bad\nmethod: GET\nbase_url: ''\nendpoint: /users//{id}\n"
        )

        result = runner.invoke(cli, ["show", "bad"])

        assert result.exit_code == 1
        assert "request \"bad\"" in result.output
        assert "consecutive slashes" in result.output

    def test_saved_complete_url_fails_cleanly(self, rat_project, runner):
        (rat_project / "requests" / "legacy.rat.yaml").write_text(
            "name: legacy\nmethod: GET\nbase_url: ''\nendpoint: https://api.example.com/users\n"
        )

        result = runner.invoke(cli, ["show", "legacy"])

        assert result.exit_code == 1
        assert "request \"legacy\"" in result.output
        assert "must be a path" in result.output


class TestShowIsRegisteredInHelp:
    def test_help_lists_new_commands(self, runner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "edit" in result.output
        assert "show" in result.output

    def test_short_h_is_a_help_alias(self, runner):
        result = runner.invoke(cli, ["send", "-h"])

        assert result.exit_code == 0
        assert "--header" in result.output


class TestSendCommand:
    def test_sends_timeout_of_twenty_seconds(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user"])

        assert result.exit_code == 0, result.output
        assert fake_request.timeouts == [20]

    def test_sends_to_the_complete_url(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="login", method=Method.POST, base_url="http://localhost:8080/", endpoint="auth"))

        result = runner.invoke(cli, ["send", "login"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "http://localhost:8080/auth"

    def test_path_param_option_replaces_the_placeholder(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-user",
            base_url="https://api.example.com",
            endpoint="/users/{id}",
        ))

        result = runner.invoke(cli, ["send", "get-user", "-p", "id=123"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/123"

    def test_long_path_param_option_replaces_the_placeholder(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-user",
            base_url="https://api.example.com",
            endpoint="/users/{id}",
        ))

        result = runner.invoke(cli, ["send", "get-user", "--path-param", "id=123"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/123"

    def test_multiple_path_params_are_replaced(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-post",
            base_url="https://api.example.com",
            endpoint="/users/{user_id}/posts/{post_id}",
        ))

        result = runner.invoke(cli, ["send", "get-post", "-p", "user_id=7", "-p", "post_id=42"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/7/posts/42"

    def test_missing_path_param_prompts_for_a_value(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-user",
            base_url="https://api.example.com",
            endpoint="/users/{id}",
        ))

        result = runner.invoke(cli, ["send", "get-user"], input="123\n")

        assert result.exit_code == 0, result.output
        assert "/users/{id}" in strip_ansi(result.output)
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/123"

    def test_provided_path_param_skips_the_prompt(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-user",
            base_url="https://api.example.com",
            endpoint="/users/{id}",
        ))

        result = runner.invoke(cli, ["send", "get-user", "-p", "id=123"], input="")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/123"

    def test_only_missing_path_params_are_prompted(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-post",
            base_url="https://api.example.com",
            endpoint="/users/{user_id}/posts/{post_id}",
        ))

        result = runner.invoke(cli, ["send", "get-post", "-p", "user_id=7"], input="42\n")

        assert result.exit_code == 0, result.output
        output = strip_ansi(result.output)
        assert "/users/7/posts/{post_id}" in output
        assert "/users/{user_id}" not in output
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/7/posts/42"

    def test_invalid_path_param_fails_without_sending(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user", endpoint="/users/{id}"))

        result = runner.invoke(cli, ["send", "get-user", "-p", "just-a-name"])

        assert result.exit_code == 1
        assert "must look like name=value" in result.output
        assert fake_request == []

    def test_path_param_value_may_contain_equals(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-token",
            base_url="https://api.example.com",
            endpoint="/tokens/{token}",
        ))

        result = runner.invoke(cli, ["send", "get-token", "-p", "token=a=b"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/tokens/a=b"

    def test_path_param_name_and_value_are_trimmed(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-user",
            base_url="https://api.example.com",
            endpoint="/users/{id}",
        ))

        result = runner.invoke(cli, ["send", "get-user", "-p", "  id = 123  "])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/123"

    def test_path_params_work_with_a_base_url_override(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-user",
            base_url="https://api.example.com",
            endpoint="/users/{id}",
        ))

        result = runner.invoke(cli, ["send", "get-user", "-p", "id=123", "-u", "https://other.example.com/"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://other.example.com/users/123"

    def test_path_param_value_with_repeated_slashes_fails_without_sending(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-file",
            base_url="https://api.example.com",
            endpoint="/files/{path}",
        ))

        result = runner.invoke(cli, ["send", "get-file", "-p", "path=a//b"])

        assert result.exit_code == 1
        assert "consecutive slashes" in result.output
        assert fake_request == []

    def test_path_param_value_with_query_parameters_fails_without_sending(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-user",
            base_url="https://api.example.com",
            endpoint="/users/{id}",
        ))

        result = runner.invoke(cli, ["send", "get-user", "-p", "id=1?expand=posts"])

        assert result.exit_code == 1
        assert "query parameters" in result.output
        assert fake_request == []

    def test_path_params_and_body_are_prompted_in_order(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="create-post",
            method=Method.POST,
            base_url="https://api.example.com",
            endpoint="/users/{id}/posts",
            body_base={"title": "string"},
        ))

        result = runner.invoke(cli, ["send", "create-post"], input="7\nhello\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/7/posts"
        assert fake_request[0]["json"] == {"title": "hello"}

    def test_sends_query_params(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[
                QueryParam(name="a", value="b", required=True),
                QueryParam(name="c", value="d", required=True),
            ],
        ))

        result = runner.invoke(cli, ["send", "search"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?a=b&c=d"

    def test_passes_query_param_on_send(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="search", endpoint="/search"))

        result = runner.invoke(cli, ["send", "search", "-Q", "q=rat"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?q=rat"

    def test_empty_query_value_is_sent(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="a", value="", required=True)],
        ))

        result = runner.invoke(cli, ["send", "search"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?a="

    def test_required_query_param_without_a_value_prompts_for_it(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="q", value=None, required=True)],
        ))

        result = runner.invoke(cli, ["send", "search"], input="hello\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?q=hello"

    def test_required_query_param_does_not_ask_whether_to_use_it(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="q", value=None, required=True)],
        ))

        result = runner.invoke(cli, ["send", "search"], input="hello\n")

        assert result.exit_code == 0, result.output
        assert "do you wanna use" not in result.output

    def test_required_query_param_accepts_an_empty_value(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="q", value=None, required=True)],
        ))

        result = runner.invoke(cli, ["send", "search"], input="\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?q="

    def test_required_query_param_uses_a_stored_value_without_prompting(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="q", value="stored", required=True)],
        ))

        result = runner.invoke(cli, ["send", "search"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?q=stored"

    def test_optional_query_param_is_omitted_when_declined(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="c", value=None, required=False)],
        ))

        result = runner.invoke(cli, ["send", "search"], input="n\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search"

    def test_optional_query_param_is_included_when_accepted(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="c", value=None, required=False)],
        ))

        result = runner.invoke(cli, ["send", "search"], input="y\nvalue\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?c=value"

    def test_optional_query_param_accepts_an_empty_value(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="c", value=None, required=False)],
        ))

        result = runner.invoke(cli, ["send", "search"], input="y\n\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?c="

    def test_optional_query_param_uses_a_stored_value(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="search",
            endpoint="/search",
            query_params=[QueryParam(name="c", value="d", required=False)],
        ))

        result = runner.invoke(cli, ["send", "search"], input="y\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/search?c=d"

    def test_base_url_overrides_the_saved_base_url(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="login", base_url="http://localhost:8080", endpoint="/auth"))

        result = runner.invoke(cli, ["send", "login", "-u", "http://localhost:9090/"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "http://localhost:9090/auth"

    def test_sends_body_and_headers(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user", method=Method.POST, endpoint="/users"))

        result = runner.invoke(cli, ["send", "create-user", "-b", "{\"user\": \"dylan67\"}", "-H", "authorization=bearer rat-token"])

        assert result.exit_code == 0, result.output
        assert fake_request == [
            {
                "method": Method.POST,
                "endpoint": "https://api.example.com/users",
                "json": {"user": "dylan67"},
                "headers": {"authorization": "bearer rat-token"},
            },
        ]

    def test_sends_multiple_headers(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user", method=Method.POST, endpoint="/users"))

        result = runner.invoke(cli, ["send", "create-user", "-H", "authorization=bearer rat-token", "-H", "accept=application/json"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["headers"] == {
            "authorization": "bearer rat-token",
            "accept": "application/json",
        }

    def test_trims_spaces_around_header_name_and_value(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user", "-H", "  Accept = application/vnd.api+json  "])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["headers"] == {"Accept": "application/vnd.api+json"}

    def test_header_value_may_contain_equals(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user", "-H", "authorization=bearer token=1.0"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["headers"] == {"authorization": "bearer token=1.0"}

    def test_invalid_header_fails_without_sending(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user", "-H", "badheader"])

        assert result.exit_code == 1
        assert "must look like name=value" in result.output
        assert fake_request == []

    def test_sends_saved_headers(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="get-user",
            headers_required=["Authorization=Bearer token", "Accept=application/json"],
        ))

        result = runner.invoke(cli, ["send", "get-user"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["headers"] == {
            "Authorization": "Bearer token",
            "Accept": "application/json",
        }

    def test_prompts_for_saved_headers_without_a_value(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user", headers_required=["Authorization"]))

        result = runner.invoke(cli, ["send", "get-user"], input="Bearer token\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["headers"] == {"Authorization": "Bearer token"}

    def test_saved_header_without_a_value_accepts_an_empty_value(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user", headers_required=["X-Trace"]))

        result = runner.invoke(cli, ["send", "get-user"], input="\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["headers"] == {"X-Trace": ""}

    def test_command_line_headers_override_saved_headers(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user", headers_required=["Authorization=Bearer old"]))

        result = runner.invoke(cli, ["send", "get-user", "-H", "Authorization=Bearer new"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["headers"] == {"Authorization": "Bearer new"}

    def test_missing_body_prompts_for_every_field(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="create-user",
            method=Method.POST,
            body_base={"name": "string", "age": "int", "height": "float", "active": "bool"},
        ))

        result = runner.invoke(cli, ["send", "create-user"], input="naly\n25\n1.8\ny\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["json"] == {"name": "naly", "age": 25, "height": 1.8, "active": True}

    def test_missing_body_prompts_for_nested_and_list_fields(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(
            name="create-post",
            method=Method.POST,
            body_base={"user": {"name": "string"}, "tags": ["int", "string"]},
        ))

        result = runner.invoke(cli, ["send", "create-post"], input="dylan\n1\ntag\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["json"] == {"user": {"name": "dylan"}, "tags": [1, "tag"]}

    def test_missing_body_prompts_for_a_scalar_body(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="send-id", method=Method.POST, body_base=BodyFieldType.INT))

        result = runner.invoke(cli, ["send", "send-id"], input="42\n")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["json"] == 42

    def test_prompted_body_that_doesnt_match_fails(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user", method=Method.POST, body_base=BodyFieldType.DICT))

        result = runner.invoke(cli, ["send", "create-user"], input="[1, 2]\n")

        assert result.exit_code == 1
        assert "doesn't match" in result.output
        assert fake_request == []

    def test_body_option_skips_the_prompts(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user", method=Method.POST, body_base={"name": "string"}))

        result = runner.invoke(cli, ["send", "create-user", "-b", "{\"name\": \"naly\"}"], input="")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["json"] == {"name": "naly"}

    def test_body_option_rejects_body_that_does_not_match_example(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user", body_base={"name": "STRING"}))

        result = runner.invoke(cli, ["send", "create-user", "-b", '{"name": 3}'])

        assert result.exit_code == 1
        assert "doesn't match" in result.output
        assert fake_request == []

    def test_missing_body_without_body_base_doesnt_prompt(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user"], input="")

        assert result.exit_code == 0, result.output
        assert fake_request[0]["json"] is None

    def test_base_url_option_keeps_the_endpoint_path(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-post", endpoint="/posts/1"))

        result = runner.invoke(cli, ["send", "get-post", "-u", "https://api.example.com/v2"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/v2/posts/1"

    def test_default_output_shows_status_and_body(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user"])

        assert result.exit_code == 0, result.output
        output = strip_ansi(result.output)
        assert "201 Created" in output
        assert "Content-Type: application/json" in output
        assert "HEADERS" in output
        assert "s)" in output
        assert '{\n  "id": 1\n}' in output

    def test_code_only_prints_the_status_code(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "-C"])

        assert result.exit_code == 0, result.output
        assert result.output.strip() == "201"

    def test_body_only_prints_the_body(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "-B"])

        assert result.exit_code == 0, result.output
        assert result.output.strip() == '{\n  "id": 1\n}'

    def test_json_prints_code_and_body(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "-j"])

        assert result.exit_code == 0, result.output
        payload = json.loads(result.output)
        assert payload["code"] == 201
        assert payload["body"] == {"id": 1}
        assert payload["headers"] == {"Content-Type": "application/json"}
        assert isinstance(payload["time"], float)

    def test_json_with_a_body_that_is_not_json(self, rat_project, runner, make_request, monkeypatch):
        def _fake_plain_request(method, endpoint, json=None, headers=None, timeout=None):
            return FakeResponse(status_code=200, reason="OK", text="plain text")

        monkeypatch.setattr("rat.sdk.request.requests.request", _fake_plain_request)
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user", "-j"])

        assert result.exit_code == 0, result.output
        payload = json.loads(result.output)
        assert payload["code"] == 200
        assert payload["body"] == "plain text"
        assert payload["headers"] == {"Content-Type": "application/json"}
        assert isinstance(payload["time"], float)

    def test_json_with_code_only_prints_the_status_code(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "-j", "-C"])

        assert result.exit_code == 0, result.output
        assert result.output.strip() == "201"

    def test_json_with_body_only_prints_the_body(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "-j", "-B"])

        assert result.exit_code == 0, result.output
        assert result.output.strip() == '{\n  "id": 1\n}'

    def test_quiet_prints_nothing(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "-q"])

        assert result.exit_code == 0, result.output
        assert result.output == ""

    def test_silent_alias_prints_nothing(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "--silent"])

        assert result.exit_code == 0, result.output
        assert result.output == ""

    def test_copy_puts_the_output_on_the_clipboard(self, rat_project, runner, make_request, fake_request, monkeypatch):
        RequestManager.save(make_request(name="create-user"))
        copied = []

        def fake_copy(text: str) -> bool:
            copied.append(text)
            return True

        monkeypatch.setattr("rat.commands.request.copy_to_clipboard", fake_copy)

        result = runner.invoke(cli, ["send", "create-user", "-c"])

        assert result.exit_code == 0, result.output
        assert "201 Created (" in copied[0]
        assert "Content-Type: application/json" in copied[0]
        assert '{\n  "id": 1\n}' in copied[0]
        assert "output copied to the clipboard" in strip_ansi(result.output)

    def test_copy_warns_when_no_clipboard_tool(self, rat_project, runner, make_request, fake_request, monkeypatch):
        RequestManager.save(make_request(name="create-user"))
        monkeypatch.setattr("rat.commands.request.copy_to_clipboard", lambda text: False)

        result = runner.invoke(cli, ["send", "create-user", "-c"])

        assert result.exit_code == 0, result.output
        assert "could not copy the output to the clipboard" in strip_ansi(result.output)
        assert "201 Created" in strip_ansi(result.output)

    def test_copy_works_with_quiet(self, rat_project, runner, make_request, fake_request, monkeypatch):
        RequestManager.save(make_request(name="create-user"))
        copied = []

        def fake_copy(text: str) -> bool:
            copied.append(text)
            return True

        monkeypatch.setattr("rat.commands.request.copy_to_clipboard", fake_copy)

        result = runner.invoke(cli, ["send", "create-user", "-c", "-q"])

        assert result.exit_code == 0, result.output
        assert "201 Created (" in copied[0]
        assert "Content-Type: application/json" in copied[0]
        assert result.output == ""

    def test_invalid_body_fails(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "-b", "{not json"])

        assert result.exit_code == 1
        assert "invalid body" in result.output

    def test_invalid_header_fails(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="create-user"))

        result = runner.invoke(cli, ["send", "create-user", "-H", "just-a-name"])

        assert result.exit_code == 1
        assert "name=value" in result.output

    def test_missing_request_fails(self, rat_project, runner):
        result = runner.invoke(cli, ["send", "ghost"])

        assert result.exit_code == 1
        assert "doesn't exist" in result.output

    def test_method_and_endpoint_override_a_saved_request(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user", "-m", "POST", "-e", "/users/9"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["method"] == Method.POST
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/9"

    def test_long_method_and_endpoint_options_override_a_saved_request(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user", "--method", "delete", "--endpoint", "users/9"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["method"] == Method.DELETE
        assert fake_request[0]["endpoint"] == "https://api.example.com/users/9"

    def test_sends_without_a_saved_request(self, rat_project, runner, fake_request):
        result = runner.invoke(
            cli,
            ["send", "-u", "https://api.example.com", "-e", "/users", "-m", "POST", "-b", '{"name": "naly"}', "-H", "Accept=application/json"],
        )

        assert result.exit_code == 0, result.output
        assert fake_request[0]["method"] == Method.POST
        assert fake_request[0]["endpoint"] == "https://api.example.com/users"
        assert fake_request[0]["json"] == {"name": "naly"}
        assert fake_request[0]["headers"] == {"Accept": "application/json"}

    def test_without_a_saved_request_the_endpoint_defaults_to_root(self, rat_project, runner, fake_request):
        result = runner.invoke(cli, ["send", "-u", "https://api.example.com", "-m", "GET"])

        assert result.exit_code == 0, result.output
        assert fake_request[0]["endpoint"] == "https://api.example.com/"

    def test_without_a_saved_request_a_base_url_is_required(self, rat_project, runner, fake_request):
        result = runner.invoke(cli, ["send", "-e", "/users", "-m", "GET"])

        assert result.exit_code == 1
        assert "--base-url" in result.output
        assert fake_request == []

    def test_without_a_saved_request_a_method_is_required(self, rat_project, runner, fake_request):
        result = runner.invoke(cli, ["send", "-u", "https://api.example.com", "-e", "/users"])

        assert result.exit_code == 1
        assert "--method" in result.output
        assert fake_request == []

    def test_invalid_method_override_fails_without_sending(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user", "-m", "BANANA"])

        assert result.exit_code == 1
        assert "BANANA" in result.output
        assert fake_request == []

    def test_invalid_endpoint_override_fails_without_sending(self, rat_project, runner, make_request, fake_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user", "-e", "/users//9"])

        assert result.exit_code == 1
        assert "consecutive slashes" in result.output
        assert fake_request == []

    def test_connection_error_fails(self, rat_project, runner, make_request, monkeypatch):
        def broken_request(*args, **kwargs):
            raise requests.ConnectionError("boom")

        monkeypatch.setattr("rat.sdk.request.requests.request", broken_request)
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["send", "get-user"])

        assert result.exit_code == 1
        assert "could not send" in strip_ansi(result.output)
