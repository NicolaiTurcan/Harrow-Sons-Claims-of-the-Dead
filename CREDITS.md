# Credits and third-party licenses

Every entry must allow commercial use. Check before adding; keep this file current.

## Models shipped with the game

| Component | License | Source |
|---|---|---|
| Qwen3.5-9B (dialogue, `high` profile) | Apache-2.0 | https://huggingface.co/Qwen/Qwen3.5-9B |
| Qwen3.5-4B (dialogue, `lite` profile) | Apache-2.0 (check model card when adopted) | https://huggingface.co/Qwen |
| Embedding model | to choose: bge-m3 (MIT) or Qwen3-Embedding (Apache-2.0) | |
| Speech recognition (faster-whisper, Whisper weights) | MIT | https://github.com/SYSTRAN/faster-whisper |

## Models used to create art (not shipped)

Local files verified on 2026-12-09: SHA-256 matches the official file in the source repository.

| File (`ComfyUI/models/…`) | Model | License | Source repository | SHA-256 |
|---|---|---|---|---|
| `diffusion_models/flux-2-klein-4b-fp8.safetensors` | FLUX.2 [klein] 4B, fp8 | Apache-2.0 | black-forest-labs/FLUX.2-klein-4b-fp8 | `97ed34fe0567e436200f2faee3939b88f2b5d99f8af2a4dc16532c4245c0ccb6` |
| `diffusion_models/z_image_turbo_bf16.safetensors` | Z-Image Turbo (Tongyi-MAI) | Apache-2.0 | Comfy-Org/Z-Image-Turbo | `2407613050b809ffdff18a4ac99af83ea6b95443ecebdf80e064a79c825574a6` |
| `text_encoders/qwen_3_4b.safetensors` | Qwen3-4B text encoder | Apache-2.0 | Comfy-Org/Z-Image-Turbo, Comfy-Org/Flux-2-Klein-4B | `6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a` |
| `vae/ae.safetensors` | FLUX.1 autoencoder (used by Z-Image) | Apache-2.0 | Comfy-Org/Z-Image-Turbo | `afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38` |
| `vae/flux2-vae.safetensors` | FLUX.2 VAE | Apache-2.0 | Comfy-Org/Flux-2-Klein-4B | `868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3` |

The `flux2-vae.safetensors` from Comfy-Org/Flux-2-Dev is a different file (non-commercial license); don't swap it in.
ComfyUI itself (GPL-3.0, https://github.com/comfyanonymous/ComfyUI) is a tool only and is not distributed.

Not allowed (non-commercial): FLUX.2 [klein] 9B, FLUX.1/FLUX.2 [dev], FLUX Kontext [dev].

## Runtime

| Component | License |
|---|---|
| llama.cpp server (bundled in release builds) | MIT |
| Ollama (development only) | MIT |

## Python libraries

Licenses of runtime dependencies are listed here when they are added with `uv add`.

| Package | License |
|---|---|
| pydantic | MIT |
| PyYAML | MIT |
| platformdirs | MIT |
| openai (client for the local model server; no cloud calls) | Apache-2.0 |
| httpx2, httpcore2, idna | BSD-3-Clause |
| anyio, h11, jiter, sniffio, truststore | MIT |

## Fonts

To choose; SIL Open Font License only, with German umlauts and ß.
