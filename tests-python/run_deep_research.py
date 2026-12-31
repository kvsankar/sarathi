"""Test deep-research: its own tests, then the tools that it copies, in a new corpus: python run_deep_research.py [how many]

Each test file runs in its own process, some at a time. With REQUIRE_ALL=1, a skipped browser or pandoc test is a failure.
"""

import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "skills" / "deep-research"


def run(job):
    folder, name, cwd = job
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-v", "-s", str(folder), "-p", name],
                          cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return name, done.returncode, done.stderr


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        corpus = Path(temporary) / "corpus"
        for command in ([str(SKILL / "scripts/new_corpus.py"), "--dir", str(corpus), "--title", "Sample Corpus", "--topics", "01-first"],
                        [str(corpus / "tools/merge_refs.py")], [str(corpus / "tools/build.py"), "--clean"]):
            subprocess.run([sys.executable, "-B", *command], cwd=corpus if corpus.is_dir() else HERE, check=True,
                           stdout=subprocess.DEVNULL)
        jobs = [(folder, file.name, cwd) for folder, cwd in ((HERE / "deep-research", HERE.parent), (corpus / "tools", corpus))
                for file in sorted(folder.glob("test_*.py"))]
        with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else min(4, os.cpu_count() or 2)) as pool:
            results = list(pool.map(run, jobs))
    count, wrong, skipped = 0, 0, []
    for name, code, text in results:
        ran = re.search(r"^Ran (\d+) test", text, re.M)
        count += int(ran[1]) if ran else 0
        skipped += [f"{name}: {why}" for why in re.findall(r"skipped ['\"](.*)['\"]$", text, re.M)]
        if code or not ran or ran[1] == "0":
            wrong += 1
            print(f"=== {name}\n{text}")
    print(f"{len(results)} files, {count} tests, {wrong} files failed, {len(skipped)} skipped")
    print("\n".join(sorted(set(skipped))))
    missing = [one for one in skipped if "needs " in one]
    sys.exit(1 if wrong or (missing and os.environ.get("REQUIRE_ALL")) else 0)
