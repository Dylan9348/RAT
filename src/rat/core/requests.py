import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from . import context
from .method import Method
from .request_body import BodyFieldType, ParsedBody

# Request names become file names under .RAT/requests, so they must not
# contain path separators, spaces or a leading dot (hidden files).
_NAME_RE = re.compile(r"(?!\.)[\w.-]+")


def is_valid_name(name: str) -> bool:
    """Check that a request name is safe to store as `<name>.rat.yaml`."""
    return _NAME_RE.fullmatch(name) is not None


def _is_complete_url(value: str) -> bool:
    """Whether `value` already is a complete HTTP URL."""
    return value.startswith(("http://", "https://"))


def _body_to_plain(body):
    """Turn BodyFieldType markers into plain strings so yaml can store them."""
    if isinstance(body, BodyFieldType):
        return body.value

    if isinstance(body, dict):
        return {key: _body_to_plain(value) for key, value in body.items()}

    if isinstance(body, list):
        return [_body_to_plain(item) for item in body]

    return body


@dataclass
class Request:
    name: str
    method: Method
    base_url: str
    endpoint: str = "/"
    description: str | None = None
    body_base: ParsedBody = field(default_factory=dict)
    headers_required: list[str] = field(default_factory=list)
    authorization_type: str | None = None
    authorization_value: str | None = None

    def __post_init__(self):
        """Normalize the base URL and endpoint as soon as a request is built."""
        if self.base_url.endswith("/"):
            self.base_url = self.base_url.rstrip("/")

        # Requests saved before base URLs were split from endpoints still
        # hold a complete URL in `endpoint`; leave those untouched.
        if not _is_complete_url(self.endpoint) and not self.endpoint.startswith("/"):
            self.endpoint = f"/{self.endpoint}"

    @property
    def route(self) -> Path:
        return context.get_rat_directory() / "requests" / f"{self.name}.rat.yaml"

    @property
    def url(self) -> str:
        """The complete URL the request calls."""
        return self.base_url + self.endpoint


class RequestStorage:
    @staticmethod
    def save(req: Request):
        data = asdict(req)
        # Method is a StrEnum, which yaml cannot serialize directly.
        data["method"] = str(req.method)
        data["body_base"] = _body_to_plain(req.body_base)

        with open(req.route, "w", encoding="utf-8") as f:
            yaml_object = yaml.safe_dump(data, sort_keys=False)
            f.write(yaml_object)

    @staticmethod
    def load(req_name: str) -> Request | None:
        req_file = context.get_rat_directory() / "requests" / f"{req_name}.rat.yaml"

        if not req_file.is_file():
            return None

        yaml_object = req_file.read_text()
        data_object = yaml.safe_load(yaml_object)
        req = Request(**data_object)

        return req