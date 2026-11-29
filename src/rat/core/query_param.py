from dataclasses import dataclass


@dataclass
class QueryParam:
    """A query parameter stored in a request template.

    `value` is `None` when the value has not been provided yet. A required
    parameter asks for it before sending, while an optional parameter that was
    not selected is omitted. An empty string is a real value and is sent as
    `name=`.
    """

    name: str
    value: str | None
    required: bool

    def __post_init__(self):
        if not self.name:
            raise ValueError("query parameter name cannot be empty")
