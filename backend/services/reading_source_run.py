"""Run an isolated local PDF trial with no reference or draft inputs."""
import argparse
import json
import os
from pathlib import Path
import sys

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_local_model import offline
from backend.services.reading_local_run import local_model
from backend.services.reading_source_trial import Row, _run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("python", "model", "pdf", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("first", type=int)
    parser.add_argument("last", type=int)
    parser.add_argument("--language", choices=["ca", "es", "en", "fr"], default="ca")
    args = parser.parse_args()
    sys.addaudithook(offline)
    os.umask(0o077)

    def fresh(prompt: str, data: Row) -> str:
        # Keep at most one model resident. No previous chat or response cache.
        with local_model(args.python, args.model) as ask:
            return ask(prompt, data)

    with args.output.open("x", encoding="utf-8") as file:
        result = _run(args.pdf, args.first, args.last, args.language, fresh, fresh)
        json.dump(dict(model_path_hash=canonical_hash(str(args.model.resolve())), result=result), file)
    print(result["status"], result["seal"])


if __name__ == "__main__":
    main()
