import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit

import yaml

from . import context
from .method import Method
from .path_param import PathParam
from .query_param import QueryParam
from .request_body import BodyFieldType, ParsedBody

# Request names become file names under .RAT/requests, so they must not
# contain path separators, spaces or a leading dot (hidden files).
_NAME_RE = re.compile(r"(?!\.)[\w.-]+")


def is_valid_name(name: str) -> bool:
    """Check that a request name is safe to store as `<name>.rat.yaml`."""
    return _NAME_RE.fullmatch(name) is not None


def _validate_endpoint(endpoint: str) -> str:
    """Reject unsupported endpoint syntax and make the path start with `/`."""
    if "?" in endpoint:
        raise ValueError(f'query parameters are not supported in endpoint "{endpoint}"')

    if "#" in endpoint:
        raise ValueError(f'fragments are not supported in endpoint "{endpoint}"')

    # An endpoint is a path appended to the base URL, so it never holds a host.
    # Checked after `?` so a query value such as `?next=http://...` reports the
    # query parameter error instead of the complete URL one.
    if "://" in endpoint:
        raise ValueError(f'endpoint "{endpoint}" must be a path, put the scheme and host in the base URL')

    if "//" in endpoint:
        raise ValueError(f'endpoint "{endpoint}" contains consecutive slashes')

    if not endpoint.startswith("/"):
        endpoint = f"/{endpoint}"

    return endpoint


def _normalize_base_url(base_url: str) -> str:
    """Keep only the base URL, dropping the query, fragment and trailing slash.

    A path prefix such as `/api` or `/v2` is preserved because it is part of
    the base URL.
    """
    parts = urlsplit(base_url)
    path = parts.path.rstrip("/")

    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _extract_path_params(endpoint: str) -> list[PathParam]:
    """Find every `{name}` segment in the endpoint, in route order."""
    segments = [segment for segment in endpoint.split("/") if segment]
    path_params: list[PathParam] = []
    seen_names: set[str] = set()

    for segment in segments:
        if not (segment.startswith("{") and segment.endswith("}")):
            continue

        name = segment[1:-1]

        if name in seen_names:
            raise ValueError(f'duplicate path parameter "{name}" in endpoint "{endpoint}"')

        seen_names.add(name)
        path_params.append(PathParam(name=name, route=endpoint))

    return path_params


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
    query_params: list[QueryParam] = field(default_factory=list)
    path_params: list[PathParam] = field(init=False, default_factory=list)

    def __post_init__(self):
        """Find the endpoint's path parameters."""
        self._update_path_params()

    def __setattr__(self, name: str, value):
        """Validate and normalize fields whenever they change."""
        if name == "endpoint":
            value = _validate_endpoint(value)
        elif name == "base_url":
            value = _normalize_base_url(value)
        elif name == "query_params":
            # YAML stores query params as plain dicts; rebuild the dataclasses
            # so Request.query_params always holds QueryParam objects.
            value = [
                param if isinstance(param, QueryParam) else QueryParam(**param)
                for param in (value or [])
            ]

        object.__setattr__(self, name, value)

        # During __init__ the path_params field may not exist yet.
        if name == "endpoint" and "path_params" in self.__dict__:
            self._update_path_params()

    def _update_path_params(self):
        self.path_params = _extract_path_params(self.endpoint)

    def _parse_query_params(self) -> str:
        """Build the query string from the request's query parameters.

        A required parameter without a value is rendered as a bare `name` so
        `rat show` still displays it; `rat send` fills it before sending.
        Optional parameters without a value are omitted.
        """
        parts: list[str] = []

        for param in self.query_params:
            if param.value is None:
                if param.required:
                    parts.append(urlencode([(param.name, "")])[:-1])
                continue

            parts.append(urlencode([(param.name, param.value)]))

        if not parts:
            return ""

        return f"?{'&'.join(parts)}"

    @property
    def route(self) -> Path:
        return context.get_rat_directory() / "requests" / f"{self.name}.rat.yaml"

    @property
    def url(self) -> str:
        """The complete URL the request calls, without the query string."""
        return self.base_url + self.endpoint


class RequestStorage:
    @staticmethod
    def save(req: Request):
        data = asdict(req)
        # Path params are derived from the endpoint, so they are not stored.
        data.pop("path_params", None)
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
        if not isinstance(data_object, dict):
            raise ValueError("request file must contain a YAML object")
        data_object.pop("path_params", None)
        req = Request(**data_object)

        return req
