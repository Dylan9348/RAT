import sys

from ..helpers import directory


def load_context():
    global RAT_DIRECTORY
    rat_dir = directory.find(".RAT")

    if rat_dir is None:
        sys.exit(1)

    RAT_DIRECTORY = rat_dir


load_context()