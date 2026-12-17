#!/usr/bin/env python3
"""Extract the Qwen4-35B-A3B GGUF's embedded tokenizer into the server's tokenizer/ dir format."""
import json, pathlib, sys
sys.path.insert(0, "/home/ryzen/Strata-source/terminal/tools")
from gguf_reader import GGUFFile

src = sys.argv[1] if len(sys.argv) > 1 else "/home/ryzen/models/Qwen4-35B-A3B-Uncensored-HauhauCS-Balanced-IQ4_XS.gguf"
md = GGUFFile(pathlib.Path(src)).metadata
tokens = list(md["tokenizer.ggml.tokens"])
merges = list(md["tokenizer.ggml.merges"])
types = list(md.get("tokenizer.ggml.token_type") or [])
pre = md.get("tokenizer.ggml.pre", "qwen4")

out = pathlib.Path("/home/ryzen/Strata-source/.tok-qwen4")
out.mkdir(exist_ok=True)
vocab = {}
for i, t in enumerate(tokens):
    vocab[t if t is not None else f"[id{i}]"] = i
(out / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=False), encoding="utf-8")
(out / "merges.txt").write_text("\n".join(merges), encoding="utf-8")
types = types or [0] * len(tokens)
(out / "token_type.json").write_text(json.dumps(types), encoding="utf-8")
(out / "tokenizer.json").write_text(json.dumps({"pre": pre}), encoding="utf-8")
print(f"tokens={len(vocab)} merges={len(merges)} pre={pre} types={len(types)}")
