from pathlib import Path

import pytest

from rat.core.method import Method
from rat.core.path_param import PathParam
from rat.core.query_param import QueryParam
from rat.core.request_body import BodyFieldType
from rat.core.requests import Request, RequestStorage, is_valid_name


class TestRequest:
    def test_route_points_to_requests_dir(self, rat_project: Path, make_request):
        req = make_request(name="get-user")

        assert req.route == rat_project / "requests" / "get-user.rat.yaml"

    def test_list_fields_default_to_empty(self, make_request):
        req = make_request()

        assert req.body_base == {}
        assert req.headers_required == []
        assert req.query_params == []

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

    def test_base_url_drops_query_and_fragment(self, make_request):
        req = make_request(base_url="https://api.example.com/v2/?x=1#frag")

        assert req.base_url == "https://api.example.com/v2"

    def test_base_url_drops_the_trailing_slash(self, make_request):
        req = make_request(base_url="https://api.example.com/api/")

        assert req.base_url == "https://api.example.com/api"

    def test_base_url_assignment_is_normalized(self, make_request):
        req = make_request()

        req.base_url = "https://api.example.com/v2/?x=1"

        assert req.base_url == "https://api.example.com/v2"


class TestRequestEndpointValidation:
    def test_adds_a_leading_slash(self, make_request):
        req = make_request(name="get-user", endpoint="users/1")

        assert req.endpoint == "/users/1"

    def test_repeated_slashes_are_rejected(self, make_request):
        with pytest.raises(ValueError, match="consecutive slashes"):
            make_request(name="get-user", endpoint="users//{id}")

    def test_repeated_slashes_are_rejected_when_the_endpoint_changes(self, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")

        with pytest.raises(ValueError, match="consecutive slashes"):
            req.endpoint = "/users//{id}"

    def test_query_parameters_are_rejected(self, make_request):
        with pytest.raises(ValueError, match="query parameters"):
            make_request(name="get-user", endpoint="/users/{id}?expand=posts")

    def test_query_parameters_are_rejected_when_the_endpoint_changes(self, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")

        with pytest.raises(ValueError, match="query parameters"):
            req.endpoint = "/users/{id}?expand=posts"

    def test_query_parameters_are_rejected_before_complete_urls(self, make_request):
        # The query value holds a complete URL, but the endpoint is still
        # invalid because query parameters are not part of it.
        with pytest.raises(ValueError, match="query parameters"):
            make_request(name="get-user", endpoint="?redirect=http://app.example.com")

    def test_query_parameters_in_a_complete_url_are_rejected(self, make_request):
        with pytest.raises(ValueError, match="query parameters"):
            make_request(name="get-user", endpoint="https://api.example.com/users/{id}?expand=posts")

    def test_fragments_are_rejected(self, make_request):
        with pytest.raises(ValueError, match="fragments"):
            make_request(name="get-user", endpoint="/users/{id}#details")

    def test_complete_urls_are_rejected(self, make_request):
        with pytest.raises(ValueError, match="must be a path"):
            make_request(name="get-user", endpoint="https://api.example.com/users/{id}")

    def test_complete_urls_are_rejected_when_the_endpoint_changes(self, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")

        with pytest.raises(ValueError, match="must be a path"):
            req.endpoint = "https://api.example.com/users/{id}"

    def test_other_schemes_are_rejected(self, make_request):
        with pytest.raises(ValueError, match="must be a path"):
            make_request(name="get-user", endpoint="ftp://api.example.com/users")

    def test_a_failed_assignment_keeps_the_previous_endpoint(self, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")

        with pytest.raises(ValueError):
            req.endpoint = "https://api.example.com/users/{id}"

        assert req.endpoint == "/users/{id}"


class TestRequestPathParams:
    def test_initializes_from_the_endpoint(self, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")

        assert len(req.path_params) == 1
        param = req.path_params[0]
        assert isinstance(param, PathParam)
        assert param.name == "id"
        assert param.route == "/users/{id}"

    def test_keeps_the_route_order(self, make_request):
        req = make_request(name="get-post", endpoint="/users/{user_id}/posts/{post_id}")

        assert [param.name for param in req.path_params] == ["user_id", "post_id"]

    def test_endpoint_without_parameters_has_an_empty_list(self, make_request):
        req = make_request(name="get-user", endpoint="/users/1")

        assert req.path_params == []

    def test_updates_when_the_endpoint_changes(self, make_request):
        req = make_request(name="get-user", endpoint="/users")

        req.endpoint = "/posts/{post_id}"

        assert [param.name for param in req.path_params] == ["post_id"]
        assert req.path_params[0].route == "/posts/{post_id}"

    def test_clears_when_the_new_endpoint_has_no_parameters(self, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")

        req.endpoint = "/users/1"

        assert req.path_params == []

    def test_duplicate_parameter_names_are_rejected(self, make_request):
        with pytest.raises(ValueError, match="duplicate path parameter"):
            make_request(name="get-user", endpoint="/users/{id}/posts/{id}")

    def test_duplicates_are_rejected_when_the_endpoint_changes(self, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")

        with pytest.raises(ValueError, match="duplicate path parameter"):
            req.endpoint = "/posts/{id}/comments/{id}"

    def test_path_params_cannot_be_passed_to_the_constructor(self):
        with pytest.raises(TypeError):
            Request(name="get-user", method=Method.GET, base_url="", endpoint="/", path_params=[])


class TestRequestQueryParams:
    def test_defaults_to_an_empty_list(self, make_request):
        assert make_request().query_params == []

    def test_stores_query_params_from_the_constructor(self, make_request):
        params = [
            QueryParam(name="a", value="b", required=True),
            QueryParam(name="c", value=None, required=False),
        ]

        req = make_request(query_params=params)

        assert req.query_params == params

    def test_builds_the_query_string(self, make_request):
        req = make_request(query_params=[
            QueryParam(name="a", value="b", required=True),
            QueryParam(name="c", value="d", required=True),
        ])

        assert req._parse_query_params() == "?a=b&c=d"

    def test_empty_values_are_sent(self, make_request):
        req = make_request(query_params=[QueryParam(name="a", value="", required=True)])

        assert req._parse_query_params() == "?a="

    def test_unselected_optional_params_are_omitted(self, make_request):
        req = make_request(query_params=[
            QueryParam(name="a", value="b", required=True),
            QueryParam(name="c", value=None, required=False),
        ])

        assert req._parse_query_params() == "?a=b"

    def test_required_params_without_a_value_are_shown_by_name(self, make_request):
        req = make_request(query_params=[
            QueryParam(name="a", value="b", required=True),
            QueryParam(name="q", value=None, required=True),
        ])

        assert req._parse_query_params() == "?a=b&q"

    def test_duplicate_names_are_preserved(self, make_request):
        req = make_request(query_params=[
            QueryParam(name="tag", value="a", required=True),
            QueryParam(name="tag", value="b", required=True),
        ])

        assert req._parse_query_params() == "?tag=a&tag=b"

    def test_query_values_are_url_encoded(self, make_request):
        req = make_request(query_params=[QueryParam(name="q", value="hello world", required=True)])

        assert req._parse_query_params() == "?q=hello+world"

    def test_url_does_not_include_the_query_string(self, make_request):
        req = make_request(endpoint="/search", query_params=[QueryParam(name="a", value="b", required=True)])

        assert req.url == "https://api.example.com/search"

    def test_accepts_query_params_as_dicts(self, make_request):
        req = make_request(query_params=[{"name": "a", "value": "b", "required": True}])

        assert req.query_params == [QueryParam(name="a", value="b", required=True)]

    def test_assignment_normalizes_dicts(self, make_request):
        req = make_request()

        req.query_params = [{"name": "a", "value": "b", "required": False}]

        assert req.query_params == [QueryParam(name="a", value="b", required=False)]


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

    def test_path_params_are_rebuilt_after_loading(self, rat_project: Path, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")
        RequestStorage.save(req)

        loaded = RequestStorage.load("get-user")

        assert loaded == req
        assert [param.name for param in loaded.path_params] == ["id"]

    def test_path_params_are_not_stored_in_the_file(self, rat_project: Path, make_request):
        req = make_request(name="get-user", endpoint="/users/{id}")
        RequestStorage.save(req)

        saved = req.route.read_text()

        assert "path_params" not in saved
        assert "endpoint: /users/{id}" in saved

    def test_query_params_are_saved_and_loaded(self, rat_project: Path, make_request):
        req = make_request(
            name="search",
            query_params=[
                QueryParam(name="a", value="b", required=True),
                QueryParam(name="c", value=None, required=False),
            ],
        )
        RequestStorage.save(req)

        saved = req.route.read_text()
        loaded = RequestStorage.load("search")

        assert "query_params" in saved
        assert loaded is not None
        assert loaded.query_params == req.query_params

    def test_load_without_query_params_defaults_to_empty(self, rat_project: Path):
        (rat_project / "requests" / "legacy.rat.yaml").write_text(
            "name: legacy\nmethod: GET\nbase_url: https://api.example.com\nendpoint: /users\n"
        )

        loaded = RequestStorage.load("legacy")

        assert loaded is not None
        assert loaded.query_params == []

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
