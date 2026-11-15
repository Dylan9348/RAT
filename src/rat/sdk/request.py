import sys

from ..core import context
from ..core.requests import Request, RequestStorage
from ..helpers.formatting import Logger


class RequestManager:
    
    @staticmethod
    def save(req: Request, replace: bool=False):
        req_file = context.get_rat_directory() / "requests" / f"{req.name}.rat.yaml"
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

    @classmethod
    def remove(cls, req_name: str):
        req = cls.get(req_name)

        req.route.unlink()


    @classmethod
    def edit(cls, old_name: str, new_req):
        if RequestManager.exists(new_req.name):
            print("already exists a request with the name '{new_name}'")
            sys.exit(1)

        cls.save(new_req)
        cls.remove(old_name)


    @staticmethod
    def exists(req_name: str) -> bool:
        req_file = context.get_rat_directory() / f"{req_name}.rat.yaml"

        return req_file.is_file()

    @staticmethod
    def get_list() -> list[str]:
        req_dir = context.get_rat_directory() / "requests"
        req_names_list = []

        for req in req_dir.iterdir():
            if not req.is_file():
                continue

            if not req.name.endswith(".rat.yaml"):
                continue

            if len(req.name) < 9:
                # TODO: THROW AN EXCEPTION AND REMOVE ELSE
                pass
            else:
                req_names_list.append(req.name[:-9])

        return req_names_list    