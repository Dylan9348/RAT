import sys

from ..core import context
from ..core.requests import Request, RequestStorage
from ..helpers.formatting import Logger


class RequestManager:
    
    @staticmethod
    def save(req: Request, replace: bool=False):
        req_file = context.RAT_DIRECTORY / "requests" / f"{req.name}.rat.yaml"
        if req_file.is_file() and not replace:
            Logger.error(f"request '{req.name}' already exists")
            sys.exit(1)

        RequestStorage.save(req)

    @staticmethod
    def get(req_name: str) -> Request:
        req = RequestStorage.load(req_name)

        if req is None:
            Logger.error(f"request '{req_name}' doesn't exist")
            sys.exit(1)

        return req

    @staticmethod
    def exists(req_name: str) -> bool:
        req_file = context.RAT_DIRECTORY / f"{req_name}.rat.yaml"

        return req_file.is_file()
