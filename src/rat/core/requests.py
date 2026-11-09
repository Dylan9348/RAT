from pathlib import Path

from . import context

class Request:
    def __init__(self, name: str) -> None:
        self.name = name
        self.route = context.RAT_DIRECTORY / ""
        # TODO: add fields (route, body, method, required headers, etc)

class RequestStorage:
    @staticmethod
    def save(req: Request):
        # TODO: save the request in a YAML file in .RAT
        pass
