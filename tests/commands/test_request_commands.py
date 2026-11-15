"""Tests for the click commands in rat.commands.request."""
import re

import pytest
from click.testing import CliRunner

from rat.cli import cli
from rat.core.method import Method
from rat.sdk.request import RequestManager

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


class TestEditCommand:
    def test_edits_endpoint(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["edit", "-r", "get-user", "-e", "https://api.example.com/users/2"])

        assert result.exit_code == 0, result.output
        assert RequestManager.get("get-user").endpoint == "https://api.example.com/users/2"

    def test_edits_method_and_description(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["edit", "-r", "get-user", "-m", "POST", "-d", "Creates a user"])

        assert result.exit_code == 0, result.output
        req = RequestManager.get("get-user")
        assert req.method == Method.POST
        assert req.description == "Creates a user"

    def test_renames_the_request(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="old-name"))

        result = runner.invoke(cli, ["edit", "-r", "old-name", "-n", "new-name"])

        assert result.exit_code == 0, result.output
        assert (rat_project / "requests" / "new-name.rat.yaml").is_file()
        assert not (rat_project / "requests" / "old-name.rat.yaml").is_file()

    def test_missing_request_fails(self, rat_project, runner):
        result = runner.invoke(cli, ["edit", "-r", "ghost", "-e", "https://api.example.com"])

        assert result.exit_code == 1
        assert "doesn't exist" in result.output

    def test_invalid_method_fails(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["edit", "-r", "get-user", "-m", "BANANA"])

        assert result.exit_code == 1
        assert "BANANA" in result.output

    def test_rename_collision_fails(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="first"))
        RequestManager.save(make_request(name="second"))

        result = runner.invoke(cli, ["edit", "-r", "first", "-n", "second"])

        assert result.exit_code == 1
        assert RequestManager.get("first").name == "first"
        assert RequestManager.get("second").name == "second"


class TestNewCommand:
    def test_creates_the_request_file(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "-n", "get-user", "-e", "https://api.example.com/users/1", "-m", "GET"])

        assert result.exit_code == 0, result.output
        assert (rat_project / "requests" / "get-user.rat.yaml").is_file()

    def test_rejects_empty_name(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "-n", "", "-e", "https://api.example.com", "-m", "GET"])

        assert result.exit_code == 1
        assert "invalid request name" in result.output
        assert not (rat_project / "requests" / ".rat.yaml").exists()

    def test_rejects_names_with_path_separators(self, rat_project, runner):
        result = runner.invoke(cli, ["new", "-n", "sub/evil", "-e", "https://api.example.com", "-m", "GET"])

        assert result.exit_code == 1
        assert "invalid request name" in result.output
        assert not (rat_project / "requests" / "sub").exists()


class TestShowCommand:
    def test_shows_request_details(self, rat_project, runner, make_request):
        RequestManager.save(
            make_request(
                name="create-user",
                method=Method.POST,
                endpoint="https://api.example.com/users",
                description="Creates a user",
                body_base={"name": "string", "age": "int"},
            )
        )

        result = runner.invoke(cli, ["show", "-r", "create-user"])

        assert result.exit_code == 0, result.output
        output = strip_ansi(result.output)
        assert "POST https://api.example.com/users" in output
        assert "Creates a user" in output
        assert "BODY" in output
        assert "name: string" in output
        assert "age: int" in output

    def test_minimal_request_shows_only_header(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-user"))

        result = runner.invoke(cli, ["show", "-r", "get-user"])

        assert result.exit_code == 0, result.output
        output = strip_ansi(result.output)
        assert "GET https://api.example.com/users/1" in output
        assert "BODY" not in output

    def test_missing_request_fails(self, rat_project, runner):
        result = runner.invoke(cli, ["show", "-r", "ghost"])

        assert result.exit_code == 1
        assert "doesn't exist" in result.output


class TestShowIsRegisteredInHelp:
    def test_help_lists_new_commands(self, runner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "edit" in result.output
        assert "show" in result.output
