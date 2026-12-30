"""Run each test of work-sessions in its own process, some at a time: python run.py [how many]"""

import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def names(suite):
    for one in suite:
        yield from names(one) if isinstance(one, unittest.TestSuite) else [one.id().split(".", 1)[1]]


def run(name):
    done = subprocess.run([sys.executable, str(HERE / "test_work_sessions.py"), name], capture_output=True, text=True, errors="replace")
    return name, done.returncode, done.stderr


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE))
    tests = list(names(unittest.defaultTestLoader.loadTestsFromName("test_work_sessions")))
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else os.cpu_count() or 2) as pool:
        results = list(pool.map(run, tests))
    failed = [(name, text) for name, code, text in results if code]
    for name, text in failed:
        print(f"=== {name}\n{text}")
    skipped = [name for name, _, text in results if "skipped=1" in text]
    print(f"{len(tests)} tests, {len(failed)} failed, {len(skipped)} skipped{': ' if skipped else ''}{', '.join(skipped)}")
    sys.exit(1 if failed or not tests else 0)
