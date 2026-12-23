"""Build the desktop app for the system this runs on: python desktop/build.py"""
import shutil
import subprocess
import sys
from pathlib import Path

DESKTOP = Path(__file__).parent
ROOT = DESKTOP.parent
sys.path.insert(0, str(ROOT))

import start  # noqa: E402


def run(*command, cwd=ROOT):
    subprocess.run([shutil.which(command[0]) or command[0], *map(str, command[1:])], cwd=cwd, check=True)


start.install_stockfish()
start.build_web()
# The rules' source files go in too, because stats.py checks whether they changed.
data = [arg for source, target in (("review", "review"), ("openings", "openings"), ("web/dist", "web/dist"))
        for arg in ("--add-data", f"{ROOT / source}:{target}")]
run(sys.executable, "-m", "PyInstaller", DESKTOP / "server.py", "--name", "game-review-server", "--noconfirm", "--clean",
    "--paths", ROOT, "--distpath", DESKTOP / "build/server", "--workpath", DESKTOP / "build/work",
    "--specpath", DESKTOP / "build", *data)
run("npm", "ci", cwd=DESKTOP)
run("npm", "run", "dist", cwd=DESKTOP)
