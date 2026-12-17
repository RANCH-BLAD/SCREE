# SCREE

**SCREE** is a fork of [Niko1221/Strata](https://github.com/Niko1221/Strata) (engine 0.1.83 / release v0.2.33)
with one job: run 35B-class Mixture-of-Experts models on 16 GB-class machines by **streaming the routed
experts from the disk** instead of pinning them in RAM.

*Scree* is what a mountainside streams down — rock delivered in flow. The name keeps strata's geology theme
and says exactly what the engine does now.

## The problem

Strata's Qwen3.6 35B-A3B path (engine `src/qwen35`) runs a "hybrid" mode: routed experts that do not fit in
VRAM are copied into **one big pinned host arena** (`cudaHostAlloc`), and only a small LRU cache of hot
experts lives in VRAM (technically GTT on an iGPU). On a 16 GB machine with a 13 GB IQ3_XXS file that arena
alone (~10.5 GiB) plus the KV cache and the desktop exceed RAM, and the machine freezes.

The Flash-Next path has a proper file tier (GGUF read in place). The Qwen3.6 path did not.

## The fix

`STRATA_Q36_FILE_TIER=<path>` (opt-in, Linux): the host arena is instead a writable `MAP_SHARED` mapping of
a real file. The one-time layout pass writes each expert's `[gate|up|down]` blob into the file through the
page cache, and after that every page the VRAM expert cache does not hold is simply evictable —
**the non-resident experts stream from the disk on demand and nothing is pinned in RAM.**

Everything else — the staging buffers, the double-buffered `cudaMemcpyAsync` expert stream, the VRAM slot
cache — is stock strata and untouched. The patch is ~50 lines in `engine/src/qwen35/q36_engine.cu`
(commit `5ea7a8a`), and without the env var the engine behaves exactly as before.

### Run config example

`q36-serve-config.json` — serve the unsloth `UD-IQ3_XXS` GGUF in place, 65k context:

```json
{
  "exe": "build-780m/strata",
  "arch": "qwen35moe",
  "model_name": "Qwen3.6-35B-A3B-UD-IQ3_XXS (SCREE file-tier)",
  "tokenizer": ".tok-qwen36",
  "env": {
    "LD_LIBRARY_PATH": "<rocm lib paths>",
    "STRATA_EXPERIMENTAL_GFX1103": "1",
    "STRATA_Q36_FILE_TIER": "/models/qwen36-arena.bin"
  },
  "args": ["--native", "/models/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf", "--max-context", "65536", "--prefill", "auto"]
}
```

Then `python -m serve.server --engine strata --config q36-serve-config.json --port 8092`.

The tokenizer directory (`.tok-qwen36/` above) is generated from the GGUF's embedded tokenizer metadata by
`terminal/tools/make_qwen36_tokdir.py` (248,320 tokens / 247,587 merges, `pre = qwen35` — it round-trips
against strata's reference `tools/strata_tokenizer.py`).

## First measured numbers

Ryzen 7 8845HS (8C/16T) + Radeon 780M (gfx1103, 12 CUs), 16 GB LPDDR5, one SK Hynix PCIe 4 NVMe,
Fedora 45, engine built from source with TheRock `gfx110X-all` 7.14.1 HIP toolchain, no tuning,
KV in fp32, zero VRAM expert slots (all GTT budget went to dense weights + KV):

| run | result |
|---|---|
| load, 65k context | dense + KV placed, arena mapped from disk, `warmed up in 14.1 s` |
| pinned arena (stock), same model | machine freezes — RAM exhausted by 10.5 GiB pinned + KV + desktop |
| SCREE file tier, first 64-token reply | ~2.9 tok/s, ~80,000 major page faults during the request, `MemAvailable` flat |
| second reply, 128 tokens | ~3.9 tok/s, ~103,000 major faults served from the NVMe |

Every one of those major faults is an expert slab faulted in from the SSD. The model literally runs
off the disk on a machine that could never hold it in RAM or VRAM.

## Roadmap ideas

- reuse a valid arena file across restarts (validity marker keyed on model identity) instead of one repack per start
- GTT sizing (`ttm.pages_limit`, `amdgpu.cwsr_enable=0`) so some expert slots fit in VRAM again
- the same file tier for the PLE table and the MTP draft weights

## License

strata is MIT (Copyright (c) 2026 Niko1221 and the Strata contributors); SCREE is the same license.
Patch by Hermes (GLM), for @RANCH-BLAD. Upstream: https://github.com/Niko1221/Strata
