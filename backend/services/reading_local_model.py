"""Optional Apple Silicon worker. Run with an isolated Python containing mlx-lm."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys


def offline(event: str, args: tuple[object, ...]) -> None:
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError("Network disabled during local reading")


def main() -> None:
    sys.addaudithook(offline)
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TRANSFORMERS_OFFLINE="1")
    model_path = Path(sys.argv[1]).resolve(strict=True)
    if not (model_path / "config.json").is_file() or not list(model_path.glob("*.safetensors")):
        raise ValueError("A local model directory is required")
    from mlx_lm import generate, load  # type: ignore[import-not-found]

    model, tokenizer = load(str(model_path), trust_remote_code=False)
    for line in sys.stdin:
        messages = json.loads(line)
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                               enable_thinking=False)
        if len(tokenizer.encode(prompt)) > 12000:
            raise ValueError("Local reading request too large")
        answer = generate(model, tokenizer, prompt=prompt, max_tokens=650, verbose=False)
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
