"""Private, network-disabled retrieval experiment. No editorial approvals."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from backend.domains.llm_wiki.claim_alignment import terms
from backend.services.reading_local_model import offline
from calibrate_semantic_review import fingerprint, read
from replay315 import FREEZES, ROOT

MODEL = "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88"
TOKENIZER = "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"


def vectors(folder, texts):
    import numpy as np
    import onnxruntime as rt
    from tokenizers import Tokenizer
    model = folder / "model_qint8_avx512_vnni.onnx"
    config = folder / "tokenizer.json"
    if sha256(model.read_bytes()).hexdigest() != MODEL or sha256(config.read_bytes()).hexdigest() != TOKENIZER:
        raise ValueError("Unexpected local model")
    tok = Tokenizer.from_file(str(config))
    tok.enable_truncation(max_length=256)
    tok.enable_padding(pad_id=1, pad_token="<pad>")
    options = rt.SessionOptions()
    options.intra_op_num_threads = 2
    session = rt.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
    result = {}
    unique = sorted(set(texts), key=lambda t: (len(t), t))
    for pos in range(0, len(unique), 8):
        batch = unique[pos:pos+8]
        encoded = tok.encode_batch(batch)
        ids = np.asarray([t.ids for t in encoded], dtype=np.int64)
        mask = np.asarray([t.attention_mask for t in encoded], dtype=np.int64)
        hidden = session.run(None, dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids)))[0]
        pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1)[:, None]
        unit = pooled / np.linalg.norm(pooled, axis=1, keepdims=True)
        result.update(zip(batch, unit, strict=True))
    return result


def trials():
    for folder, digest in FREEZES.items():
        base = ROOT / folder
        manifest = read(base / "freeze.json")
        if fingerprint(manifest) != digest:
            raise ValueError("Changed inputs")
        for key, expected in manifest.get("results", manifest).items():
            data = read(base / (key + ".json"))
            if fingerprint(data) != expected:
                raise ValueError("Changed notes")
            notes = data["checks"]["notes"]
            passages = sorted({c["quote"] for n in notes for c in n["citations"]})
            for i, note in enumerate(notes):
                gold = {c["quote"] for c in note["citations"]}
                if gold and gold != set(passages):
                    yield key, i, note["body_md"], passages, gold


def main(folder):
    sys.addaudithook(offline)
    rows = list(trials())
    items = ["query: " + r[2] for r in rows] + ["passage: " + t for r in rows for t in r[3]]
    vec = vectors(folder / "model", items)
    metrics = []
    for key, i, body, passages, gold in rows:
        words = terms(body)
        lexical = max(passages, key=lambda p: len(words & terms(p)) / max(1, len(words | terms(p))))
        dense = max(passages, key=lambda p: vec["query: " + body] @ vec["passage: " + p])
        metrics.append(dict(run=key, note=i, lexical=lexical in gold, dense=dense in gold))
    (folder / "retrieval.json").write_text(json.dumps(metrics))
    print(len(metrics), len(vec), sum(m["lexical"] for m in metrics), sum(m["dense"] for m in metrics))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
