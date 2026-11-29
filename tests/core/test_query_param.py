import pytest

from rat.core.query_param import QueryParam


class TestQueryParam:
    def test_stores_name_value_and_required(self):
        param = QueryParam(name="a", value="b", required=True)

        assert param.name == "a"
        assert param.value == "b"
        assert param.required is True

    def test_allows_empty_values(self):
        param = QueryParam(name="a", value="", required=True)

        assert param.value == ""

    def test_allows_duplicate_names(self):
        first = QueryParam(name="a", value="b", required=True)
        second = QueryParam(name="a", value="c", required=True)

        assert first.name == second.name

    def test_optional_params_may_have_no_value(self):
        param = QueryParam(name="a", value=None, required=False)

        assert param.value is None

    def test_required_params_may_have_no_value_yet(self):
        param = QueryParam(name="a", value=None, required=True)

        assert param.value is None

    def test_rejects_an_empty_name(self):
        with pytest.raises(ValueError, match="cannot be empty"):
            QueryParam(name="", value="b", required=True)
