"""Entry point of the packaged prototype; `tools/build_exe.py` builds it."""

import multiprocessing
import sys

from harrow.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # NiceGUI opens the game window in a child process
    sys.exit(main(["prototype", *sys.argv[1:]]))
