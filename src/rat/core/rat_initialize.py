from pathlib import Path

from ..helpers import directory


def initialize():
    rat_dir = Path.cwd() / ".RAT"

    rat_dir.mkdir(exist_ok= True)
    directory.mkdirs(rat_dir, ["environment", "requests", "scripts"])
