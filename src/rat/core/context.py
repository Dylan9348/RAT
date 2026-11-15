import sys

from ..helpers import directory
from ..helpers.formatting import Logger

_rat_directory = None


def get_rat_directory():
    global _rat_directory

    if _rat_directory is None:
        found = directory.find(".RAT")

        if found is None:
            Logger.error("Not a RAT project (no .RAT folder found). Run `rat init` first.")
            sys.exit(1)

        _rat_directory = found

    return _rat_directory