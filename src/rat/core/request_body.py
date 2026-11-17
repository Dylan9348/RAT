from enum import Enum
from typing import Any


class BodyFieldType(Enum):
    STRING = "STRING"
    INT = "INT"
    FLOAT = "FLOAT"
    BOOL = "BOOL"
    LIST = "LIST"
    DICT = "DICT"
    ANY = "ANY"
# TODO: ADD DATETIME AND DATEONLY SUPPORT
#    DATETIME = "DATETIME"
#    DATEONLY = "DATEONLY"


ParsedBody = BodyFieldType | dict | list


_STRING_TYPE_ALIASES = {type.value.lower(): type for type in BodyFieldType}


def parse_value(value: Any) -> ParsedBody:
    if isinstance(value, bool):
        return BodyFieldType.BOOL
    elif isinstance(value, int):
        return BodyFieldType.INT
    elif isinstance(value, float):
        return BodyFieldType.FLOAT
    elif isinstance(value, str):
        return _STRING_TYPE_ALIASES.get(value.lower(), BodyFieldType.STRING)
    elif isinstance(value, dict):
        if value:
            return parse_dict(value)
        return BodyFieldType.DICT
    elif isinstance(value, list):
        if value:
            return parse_list(value)
        return BodyFieldType.LIST
    else:
        return BodyFieldType.ANY

def parse_dict(body: dict) -> dict[str, ParsedBody]:
    parsed: dict[str, ParsedBody] = {}
    for key, value in body.items():
        parsed[key] = parse_value(value)
    return parsed

def parse_list(body: list) -> list[ParsedBody]:
    return [parse_value(value) for value in body]

def parse(body: Any) -> ParsedBody:
    if isinstance(body, dict) and body:
        return parse_dict(body)
    elif isinstance(body, list) and body:
        return parse_list(body)
    else:
        return parse_value(body)


def verify(body: Any, body_example: ParsedBody) -> bool:
    if isinstance(body_example, BodyFieldType):
        return verify_value(body, body_example)
    elif isinstance(body_example, dict):
        return verify_dict(body, body_example)
    elif isinstance(body_example, list):
        return verify_list(body, body_example)

def verify_value(body: Any, expected: BodyFieldType) -> bool:
    if expected is BodyFieldType.ANY:
        return True
    elif expected is BodyFieldType.BOOL:
        return isinstance(body, bool)
    elif expected is BodyFieldType.INT:
        return isinstance(body, int) and not isinstance(body, bool)
    elif expected is BodyFieldType.FLOAT:
        return isinstance(body, (int, float)) and not isinstance(body, bool)
    elif expected is BodyFieldType.STRING:
        return isinstance(body, str)
    elif expected is BodyFieldType.DICT:
        return isinstance(body, dict)
    elif expected is BodyFieldType.LIST:
        return isinstance(body, list)

def verify_dict(body: Any, body_example: dict) -> bool:
    if not isinstance(body, dict):
        return False
    if set(body.keys()) != set(body_example.keys()):
        return False

    for key, expected in body_example.items():
        if not verify(body[key], expected):
            return False

    return True

def verify_list(body: Any, body_example: list) -> bool:
    if not isinstance(body, list):
        return False
    if len(body) != len(body_example):
        return False

    for item, expected in zip(body, body_example):
        if not verify(item, expected):
            return False

    return True
