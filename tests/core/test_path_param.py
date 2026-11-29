from colorama import Fore

from rat.core.path_param import PathParam


class TestPathParamProperties:
    def test_stores_name_and_route(self):
        param = PathParam(name="id", route="users/{id}")

        assert param.name == "id"
        assert param.route == "users/{id}"

    def test_placeholder_is_the_braced_name(self):
        param = PathParam(name="post_id", route="posts/{post_id}")

        assert param.placeholder == "{post_id}"


class TestPathParamHighlight:
    def test_highlights_only_the_parameter_with_cyan_by_default(self):
        param = PathParam(name="id", route="users/{id}/posts")

        assert param.highlight() == f"users/{Fore.CYAN}{{id}}{Fore.RESET}/posts"

    def test_accepts_a_custom_color(self):
        param = PathParam(name="id", route="users/{id}")

        assert param.highlight(Fore.RED) == f"users/{Fore.RED}{{id}}{Fore.RESET}"


class TestPathParamFill:
    def test_replaces_the_placeholder_with_the_value(self):
        param = PathParam(name="id", route="users/{id}")

        assert param.fill("123") == "users/123"

    def test_only_replaces_its_own_parameter(self):
        param = PathParam(name="id", route="users/{id}/posts/{post_id}")

        assert param.fill("123") == "users/123/posts/{post_id}"

    def test_converts_values_to_text(self):
        param = PathParam(name="id", route="users/{id}")

        assert param.fill(123) == "users/123"
