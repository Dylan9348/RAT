import pytest

from rat.core.request_body import (
    BodyFieldType,
    parse,
    parse_dict,
    parse_list,
    parse_value,
    verify,
    verify_dict,
    verify_list,
    verify_value,
)


class TestParseValue:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (True, BodyFieldType.BOOL),
            (False, BodyFieldType.BOOL),
            (0, BodyFieldType.INT),
            (-7, BodyFieldType.INT),
            (3.14, BodyFieldType.FLOAT),
            ("hello", BodyFieldType.STRING),
            ("", BodyFieldType.STRING),
            (None, BodyFieldType.ANY),
            ({}, BodyFieldType.DICT),
            ([], BodyFieldType.LIST),
        ],
    )
    def test_literals(self, value, expected):
        assert parse_value(value) is expected

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("string", BodyFieldType.STRING),
            ("int", BodyFieldType.INT),
            ("float", BodyFieldType.FLOAT),
            ("bool", BodyFieldType.BOOL),
            ("list", BodyFieldType.LIST),
            ("dict", BodyFieldType.DICT),
            ("any", BodyFieldType.ANY),
        ],
    )
    def test_type_aliases(self, value, expected):
        assert parse_value(value) is expected

    def test_type_aliases_are_case_insensitive(self):
        assert parse_value("INT") is BodyFieldType.INT
        assert parse_value("Bool") is BodyFieldType.BOOL

    def test_bool_takes_precedence_over_int(self):
        assert parse_value(True) is BodyFieldType.BOOL


class TestParseDict:
    def test_maps_each_value(self):
        result = parse_dict({"name": "string", "age": 30, "active": True})
        assert result == {
            "name": BodyFieldType.STRING,
            "age": BodyFieldType.INT,
            "active": BodyFieldType.BOOL,
        }

    def test_nested_bodies_are_parsed_recursively(self):
        result = parse_dict({"user": {"name": "string"}, "tags": ["int"]})
        assert result["user"] == {"name": BodyFieldType.STRING}
        assert result["tags"] == [BodyFieldType.INT]


class TestParseList:
    def test_maps_each_item(self):
        assert parse_list(["string", 1, False]) == [
            BodyFieldType.STRING,
            BodyFieldType.INT,
            BodyFieldType.BOOL,
        ]


class TestParse:
    def test_dict_body(self):
        assert parse({"a": 1}) == {"a": BodyFieldType.INT}

    def test_list_body(self):
        assert parse([1]) == [BodyFieldType.INT]

    def test_scalar_body(self):
        assert parse(1.5) is BodyFieldType.FLOAT


class TestVerifyValue:
    @pytest.mark.parametrize(
        ("value", "expected", "should_pass"),
        [
            (True, BodyFieldType.BOOL, True),
            (False, BodyFieldType.BOOL, True),
            (1, BodyFieldType.BOOL, False),
            ("true", BodyFieldType.BOOL, False),
            (3, BodyFieldType.INT, True),
            (True, BodyFieldType.INT, False),  # bool is not a valid int
            (3.5, BodyFieldType.INT, False),
            (3, BodyFieldType.FLOAT, True),  # ints satisfy float fields
            (3.5, BodyFieldType.FLOAT, True),
            ("hi", BodyFieldType.FLOAT, False),
            ("hi", BodyFieldType.STRING, True),
            (5, BodyFieldType.STRING, False),
            ({"a": 1}, BodyFieldType.DICT, True),
            ([1], BodyFieldType.DICT, False),
            ([], BodyFieldType.LIST, True),
            ({"a": 1}, BodyFieldType.LIST, False),
            ("anything", BodyFieldType.ANY, True),
            (None, BodyFieldType.ANY, True),
        ],
    )
    def test_expected_types(self, value, expected, should_pass):
        assert verify_value(value, expected) is should_pass


class TestVerifyDict:
    def test_matching_keys_and_types(self):
        body = {"name": "naly", "age": 25}
        example = {"name": BodyFieldType.STRING, "age": BodyFieldType.INT}
        assert verify_dict(body, example) is True

    def test_missing_key_fails(self):
        body = {"name": "naly"}
        example = {"name": BodyFieldType.STRING, "age": BodyFieldType.INT}
        assert verify_dict(body, example) is False

    def test_extra_key_fails(self):
        body = {"name": "naly", "age": 25, "extra": 1}
        example = {"name": BodyFieldType.STRING, "age": BodyFieldType.INT}
        assert verify_dict(body, example) is False

    def test_non_dict_body_fails(self):
        assert verify_dict([1, 2], {"name": BodyFieldType.STRING}) is False

    def test_nested_example(self):
        body = {"user": {"name": "naly"}}
        example = {"user": {"name": BodyFieldType.STRING}}
        assert verify_dict(body, example) is True

    def test_nested_type_mismatch(self):
        body = {"user": {"name": 5}}
        example = {"user": {"name": BodyFieldType.STRING}}
        assert verify_dict(body, example) is False


class TestVerifyList:
    def test_matching_items(self):
        example = [BodyFieldType.INT, BodyFieldType.STRING]
        assert verify_list([1, "a"], example) is True

    def test_length_mismatch_fails(self):
        example = [BodyFieldType.INT, BodyFieldType.INT]
        assert verify_list([1], example) is False

    def test_non_list_body_fails(self):
        assert verify_list({"a": 1}, [BodyFieldType.INT]) is False

    def test_item_type_mismatch_fails(self):
        example = [BodyFieldType.INT, BodyFieldType.STRING]
        assert verify_list([1, 2], example) is False


class TestVerify:
    def test_dispatches_to_dict(self):
        assert verify({"a": 1}, {"a": BodyFieldType.INT}) is True

    def test_dispatches_to_list(self):
        assert verify([1], [BodyFieldType.INT]) is True

    def test_dispatches_to_value(self):
        assert verify(1, BodyFieldType.INT) is True

    def test_example_type_mismatch(self):
        assert verify(1, BodyFieldType.STRING) is False

    def test_realistic_flow_parse_then_verify(self):
        # The intended usage: an example body is parsed once, then real
        # responses are verified against it.
        example = parse({"user": {"name": "string", "age": "int"}, "active": "bool"})
        assert isinstance(example, dict)
        body = {"user": {"name": "naly", "age": 25}, "active": True}

        assert verify(body, example) is True
