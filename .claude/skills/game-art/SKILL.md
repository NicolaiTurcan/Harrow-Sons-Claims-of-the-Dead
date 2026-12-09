---
name: game-art
description: Generate game art (scenes, NPC portraits and emotion variants, evidence icons, case covers, ending illustrations, UI textures) with the local ComfyUI, produce several candidates per asset for the user to choose from, and file the approved ones. Use whenever the user asks for pictures, art, portraits, scenes, icons or "сгенерируй картинку".
---

# Game art with local ComfyUI

Read `art/STYLE_GUIDE.md` first: it holds the style prefix, sizes and per-asset rules.

## Allowed models (verified free for commercial use)
| Model | File in `ComfyUI/models/` | License | Use for |
|---|---|---|---|
| Z-Image Turbo | `diffusion_models/z_image_turbo_bf16.safetensors` + `text_encoders/qwen_3_4b.safetensors` + `vae/ae.safetensors` | Apache-2.0 | scenes, covers, endings, textures |
| FLUX.2 [klein] 4B | `diffusion_models/flux-2-klein-4b-fp8.safetensors` + `text_encoders/qwen_3_4b.safetensors` + `vae/flux2-vae.safetensors` | Apache-2.0 | portraits; emotion variants by editing an approved portrait |

Never use FLUX.2 [klein] **9B**, FLUX.2/FLUX.1 [dev] or FLUX Kontext [dev]: they are non-commercial,
even though ComfyUI ships templates for them. Any new model, LoRA or upscaler needs a license check
and a line in `CREDITS.md` before its first use.

## Setup
- ComfyUI portable lives in `G:\DevTools\ComfyUI`. Start it with `run_nvidia_gpu.bat` (or ask the
  user to). API: `http://127.0.0.1:8188`; check it with `GET /system_stats`.
- The GPU has 10 GB. Free it first: `ollama ps`, then `ollama stop <model>` for anything loaded.
- Workflows in API format live in `art/workflows/`:
  - `z_image_turbo_t2i.json` (template `image_z_image_turbo`)
  - `flux2_klein_4b_t2i.json` (template `image_flux2_klein_text_to_image`, set to the **4B** model)
  - `flux2_klein_4b_edit.json` (template `image_flux2_klein_image_edit_4b_distilled`)

  If one is missing, ask the user to open that template in ComfyUI, make sure it runs, then use
  Workflow → Export (API) and save it under that name. Read the JSON to find the node ids of the
  positive prompt, seed, width/height and (edit workflow) the reference image loader.

## Generating
- `tools/gen_assets.py` does the API work: patch prompt, seed and size into a workflow, `POST /prompt`,
  poll `GET /history/{prompt_id}`, download each image via `GET /view`. If the script does not exist
  yet, write it: typed, `httpx` (or stdlib `urllib`), no ComfyUI-specific dependencies.
- Prompt = style prefix from the style guide + the asset description from `art/manifest.yaml`.
- Make **4 candidates** per asset, each with its own seed, into `art/candidates/<asset_id>/<seed>.png`
  (git-ignored). Next to each image write `<seed>.json` with model, workflow, full prompt, seed and size.

## Review with the user
- Show the candidates: list the paths, and open them with the Read tool so you can describe them too.
  Point out flaws you see (hands, text-like scribbles, modern objects, off-style lighting).
- The user picks. Only then copy the chosen image to its final place (see the style guide), and
  record model, prompt and seed for that asset in `art/manifest.yaml` so it can be regenerated.
- Portraits: get the **neutral** portrait approved first. Then make `nervous`, `angry`, `sad` with the
  FLUX.2 [klein] 4B edit workflow from the approved neutral image ("same person, same clothes, same
  framing and light; expression: …"), again 4 candidates each.
- Scenes: after approval, remind the user that clickable objects need hotspot polygons in `scenes/<id>.yaml`.
