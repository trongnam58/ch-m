"""Optional local query encoder. Only activity names and role definitions are embedded."""

import hashlib
from pathlib import Path

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}


def validate(directory):
    for filename, expected in FILES.items():
        path = directory / Path(filename).name
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Unexpected encoder content: {path}")


def rank(directory, queries, vocabulary):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    validate(directory)
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding()
    texts = [
        *queries.values(),
        *(a[2:] if a[:2] in ("O_", "A_", "W_") else a for a in vocabulary),
    ]
    batch = tokenizer.encode_batch(texts)
    inputs = {
        name: np.asarray([getattr(t, attribute) for t in batch], dtype=np.int64)
        for name, attribute in [
            ("input_ids", "ids"),
            ("attention_mask", "attention_mask"),
            ("token_type_ids", "type_ids"),
        ]
    }
    session = ort.InferenceSession(
        str(directory / "model_quint8_avx2.onnx"), providers=["CPUExecutionProvider"]
    )
    hidden = session.run(None, {i.name: inputs[i.name] for i in session.get_inputs()})[
        0
    ]
    mask = inputs["attention_mask"][:, :, None].astype(np.float32)
    vectors = (hidden * mask).sum(axis=1) / mask.sum(axis=1)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    similarity = vectors[: len(queries)] @ vectors[len(queries) :].T
    if not np.isfinite(similarity).all():
        raise ValueError("Invalid embedding")
    return {
        role: sorted(
            (
                {"activity": a, "cosine": round(float(value), 6)}
                for a, value in zip(vocabulary, scores, strict=True)
            ),
            key=lambda candidate: (-candidate["cosine"], candidate["activity"]),
        )
        for role, scores in zip(queries, similarity, strict=True)
    }
