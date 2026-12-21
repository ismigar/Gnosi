"""Private offline CLI. See --help for the input manifest. No live generation fallback."""
from __future__ import annotations

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from backend.services.reading_local_model import offline
from backend.services.reading_local_trial import Ask, run_trial


@contextmanager
def local_model(python: Path, model: Path) -> Iterator[Ask]:
    worker = Path(__file__).with_name("reading_local_model.py")
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
    with subprocess.Popen([str(python), "-I", str(worker), str(model.resolve(strict=True))],
                          text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as process:
        def ask(instruction: str, data: dict[str, Any]) -> str:
            assert process.stdin and process.stdout
            messages = [dict(role="system", content=instruction),
                        dict(role="user", content=json.dumps(data, ensure_ascii=False))]
            print(json.dumps(messages), file=process.stdin, flush=True)
            line = process.stdout.readline()
            if not line:
                raise RuntimeError("Local model stopped")
            return str(json.loads(line))
        try:
            yield ask
        finally:
            process.terminate()


def main() -> None:
    parser = argparse.ArgumentParser(description="Review PDF samples with an isolated mlx-lm Python and local weights")
    parser.add_argument("python", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("manifest", type=Path, help="JSON array with origin, pdf, extraction paths and sha256 for each PDF")
    parser.add_argument("output", type=Path, help="New private result directory")
    args = parser.parse_args()
    sys.addaudithook(offline)
    os.umask(0o077)
    args.output.mkdir(mode=0o700)
    with local_model(args.python, args.model) as ask:
        for i, row in enumerate(json.loads(args.manifest.read_bytes()), 1):
            result = run_trial(json.loads(Path(row["origin"]).read_bytes()), Path(row["pdf"]), row["sha256"],
                               json.loads(Path(row["extraction"]).read_bytes())["answer"], ask)
            (args.output / f"{i}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
            print(i, "issues", len(result["issues"]), flush=True)


if __name__ == "__main__":
    main()
