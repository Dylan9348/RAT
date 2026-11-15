import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import requests
import yaml
from requests import Response

from . import context
from .method import Method


# Request names become file names under .RAT/requests, so they must not
# contain path separators, spaces or a leading dot (hidden files).
_NAME_RE = re.compile(r"(?!\.)[\w.-]+")


def is_valid_name(name: str) -> bool:
    """Check that a request name is safe to store as `<name>.rat.yaml`."""
    return _NAME_RE.fullmatch(name) is not None


@dataclass
class Request:
    name: str
    endpoint: str
    method: Method
    description: str | None = None
    body_base: dict = field(default_factory=dict)
    headers_required: list[str] = field(default_factory=list)
    authorization_type: str | None = None
    authorization_value: str | None = None

    @property
    def route(self) -> Path:
        return context.get_rat_directory() / "requests" / f"{self.name}.rat.yaml"

    def send(self, body: dict, headers: dict) -> Response:
        return requests.request(self.method, self.endpoint, data=body, headers=headers)


class RequestStorage:
    @staticmethod
    def save(req: Request):
        data = asdict(req)
        # Method is a StrEnum, which yaml cannot serialize directly.
        data["method"] = str(req.method)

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