"""Integration tests that send real requests to JSONPlaceholder.

They talk to a real API over the internet, so they are skipped when the
API is not reachable.
"""
import json

import pytest
import requests
from click.testing import CliRunner

from rat.cli import cli
from rat.core.method import Method
from rat.core.query_param import QueryParam
from rat.sdk.request import RequestManager

JSONPLACEHOLDER = "https://jsonplaceholder.typicode.com"


def _jsonplaceholder_is_reachable() -> bool:
    try:
        return requests.get(f"{JSONPLACEHOLDER}/posts/1", timeout=5).status_code == 200
    except requests.RequestException:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _jsonplaceholder_is_reachable(), reason="JSONPlaceholder is not reachable"),
]


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


class TestSendRealRequests:
    def test_send_get_request(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-post", base_url=JSONPLACEHOLDER, endpoint="/posts/1"))

        result = runner.invoke(cli, ["send", "get-post", "-j"])

        assert result.exit_code == 0, result.output
        parsed = json.loads(result.output)
        assert parsed["code"] == 200
        assert parsed["body"]["id"] == 1

    def test_send_post_request_with_body(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="create-post", method=Method.POST, base_url=JSONPLACEHOLDER, endpoint="/posts"))

        result = runner.invoke(
            cli,
            ["send", "create-post", "-b", "{\"title\": \"hello\", \"body\": \"world\", \"userId\": 1}", "-j"],
        )

        assert result.exit_code == 0, result.output
        parsed = json.loads(result.output)
        assert parsed["code"] == 201
        assert parsed["body"]["id"] == 101

    def test_base_url_option_overrides_the_saved_base_url(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-post", base_url="https://example.invalid", endpoint="/posts/2"))

        result = runner.invoke(cli, ["send", "get-post", "-u", JSONPLACEHOLDER, "-B"])

        assert result.exit_code == 0, result.output
        body = json.loads(result.output)
        assert body["id"] == 2

    def test_code_only_prints_the_status_code(self, rat_project, runner, make_request):
        RequestManager.save(make_request(name="get-post", base_url=JSONPLACEHOLDER, endpoint="/posts/1"))

        result = runner.invoke(cli, ["send", "get-post", "-C"])

        assert result.exit_code == 0, result.output
        assert result.output.strip() == "200"

    def test_send_query_params(self, rat_project, runner, make_request):
        RequestManager.save(
            make_request(
                name="get-posts",
                base_url=JSONPLACEHOLDER,
                endpoint="/posts",
                query_params=[QueryParam(name="userId", value="1", required=True)],
            )
        )

        result = runner.invoke(cli, ["send", "get-posts", "-j"])

        assert result.exit_code == 0, result.output
        parsed = json.loads(result.output)
        assert parsed["code"] == 200
        assert all(post["userId"] == 1 for post in parsed["body"])
