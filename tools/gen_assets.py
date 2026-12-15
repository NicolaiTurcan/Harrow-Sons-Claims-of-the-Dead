"""Generate candidate images for one asset in `art/manifest.yaml` with the local ComfyUI.

    uv run python tools/gen_assets.py greyhallow_study                 # 4 candidates, random seeds
    uv run python tools/gen_assets.py greyhallow_study --seeds 7 42
    uv run python tools/gen_assets.py greyhallow_study --workflow flux2_klein_4b

Candidates land in `art/candidates/<asset_id>/<workflow>-<seed>.png`, each with a `.json` next to it
that records how it was made. Choosing one and copying it to its final path is done by hand.

An asset with `source` is an edit: its prompt is an instruction applied to the chosen candidate of
the source asset, so the source must have `chosen_seed` set.
"""

import argparse
import json
import random
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "art" / "manifest.yaml"
CANDIDATES = ROOT / "art" / "candidates"
COMFY_URL = "http://127.0.0.1:8188"
POLL_SECONDS = 1.0
TIMEOUT_SECONDS = 600.0

# A ComfyUI API workflow is free-form JSON keyed by node id; its shape depends on the nodes used.
type Workflow = dict[str, Any]


class WorkflowSpec(BaseModel):
    file: Path
    prompt_node: str
    seed_node: str
    seed_input: str = "seed"
    output_node: str
    size_nodes: list[str] = []
    image_node: str | None = None
    megapixels_node: str | None = None
    mask_size_node: str | None = None
    mask_position_node: str | None = None
    style_prefix: bool = True


class Rect(BaseModel):
    """An area of the source image in pixels, e.g. the part an inpaint workflow repaints."""

    x: int
    y: int
    width: int
    height: int


class Asset(BaseModel):
    workflow: str | None = None  # None only for images made outside this pipeline
    width: int
    height: int
    prompt: str
    style_prefix: str | None = None  # overrides the manifest's style prefix, e.g. for style tests
    source: str | None = None
    mask: Rect | None = None
    output: Path | None = None
    chosen_seed: int | None = None
    origin: str | None = None
    """Set when the image was made outside this pipeline: how it was made instead."""


class Manifest(BaseModel):
    style_prefix: str
    workflows: dict[str, WorkflowSpec]
    assets: dict[str, Asset]


def load_manifest() -> Manifest:
    return Manifest.model_validate(yaml.safe_load(MANIFEST.read_text(encoding="utf-8")))


def candidate_path(asset_id: str, workflow_name: str, seed: int) -> Path:
    return CANDIDATES / asset_id / f"{workflow_name}-{seed}.png"


def source_image(manifest: Manifest, asset: Asset) -> Path | None:
    if asset.source is None:
        return None
    source = manifest.assets[asset.source]
    if source.workflow is None or source.chosen_seed is None:
        raise ValueError(f"Choose a candidate for '{asset.source}' first (set chosen_seed).")
    return candidate_path(asset.source, source.workflow, source.chosen_seed)


def build_workflow(
    spec: WorkflowSpec, prompt: str, seed: int, asset: Asset, image_name: str | None
) -> Workflow:
    workflow: Workflow = json.loads((ROOT / spec.file).read_text(encoding="utf-8"))
    workflow[spec.prompt_node]["inputs"]["text"] = prompt
    workflow[spec.seed_node]["inputs"][spec.seed_input] = seed
    for node in spec.size_nodes:
        workflow[node]["inputs"]["width"] = asset.width
        workflow[node]["inputs"]["height"] = asset.height
    if spec.megapixels_node:
        # ComfyUI counts a megapixel as 1024 * 1024 pixels.
        megapixels = round(asset.width * asset.height / 1024**2, 2)
        workflow[spec.megapixels_node]["inputs"]["megapixels"] = megapixels
    if spec.image_node:
        workflow[spec.image_node]["inputs"]["image"] = image_name
    if spec.mask_size_node and spec.mask_position_node:
        if asset.mask is None:
            raise ValueError("This workflow repaints an area: give the asset a `mask`.")
        workflow[spec.mask_size_node]["inputs"] |= {
            "width": asset.mask.width,
            "height": asset.mask.height,
        }
        workflow[spec.mask_position_node]["inputs"] |= {"x": asset.mask.x, "y": asset.mask.y}
    return workflow


def comfy_request(path: str, data: bytes | None = None, content_type: str = "") -> bytes:
    headers = {"Content-Type": content_type} if content_type else {}
    # S310 warns about file:// and custom schemes; the URL here is always the local ComfyUI.
    request = urllib.request.Request(f"{COMFY_URL}{path}", data=data, headers=headers)  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return response.read()


def upload_image(path: Path, name: str) -> str:
    """Put an image into ComfyUI's input folder and return the name `LoadImage` expects."""
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{name}"\r\n'
        "Content-Type: image/png\r\n\r\n"
    )
    tail = (
        f"\r\n--{boundary}\r\n"
        'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
        f"--{boundary}--\r\n"
    )
    body = head.encode() + path.read_bytes() + tail.encode()
    content_type = f"multipart/form-data; boundary={boundary}"
    uploaded = json.loads(comfy_request("/upload/image", body, content_type))
    name, subfolder = uploaded["name"], uploaded["subfolder"]
    return f"{subfolder}/{name}" if subfolder else name


def queue_prompt(workflow: Workflow) -> str:
    body = json.dumps({"prompt": workflow, "client_id": str(uuid.uuid4())}).encode()
    return json.loads(comfy_request("/prompt", body, "application/json"))["prompt_id"]


def wait_for_images(prompt_id: str, output_node: str) -> list[dict[str, str]]:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        history = json.loads(comfy_request(f"/history/{prompt_id}"))
        if entry := history.get(prompt_id):
            if entry["status"].get("status_str") == "error":
                raise RuntimeError(f"ComfyUI failed on {prompt_id}: {entry['status']}")
            return entry["outputs"][output_node]["images"]
        time.sleep(POLL_SECONDS)
    raise TimeoutError(f"ComfyUI did not finish {prompt_id} in {TIMEOUT_SECONDS:.0f} s")


def download_image(image: dict[str, str]) -> bytes:
    query = urllib.parse.urlencode(
        {"filename": image["filename"], "subfolder": image["subfolder"], "type": image["type"]}
    )
    return comfy_request(f"/view?{query}")


def generate(asset_id: str, seeds: list[int], workflow_name: str | None = None) -> list[Path]:
    manifest = load_manifest()
    asset = manifest.assets[asset_id]
    if asset.origin is not None:
        raise ValueError(f"'{asset_id}' was made outside this pipeline; see its origin")
    workflow_name = workflow_name or asset.workflow
    if workflow_name is None:
        raise ValueError(f"'{asset_id}' names no workflow")
    spec = manifest.workflows[workflow_name]
    style = asset.style_prefix or manifest.style_prefix
    prompt = f"{style}. {asset.prompt}" if spec.style_prefix else asset.prompt
    source = source_image(manifest, asset)
    image_name = upload_image(source, f"{asset_id}-source.png") if source else None
    folder = CANDIDATES / asset_id
    folder.mkdir(parents=True, exist_ok=True)

    paths: list[Path] = []
    for seed in seeds:
        started = time.perf_counter()
        prompt_id = queue_prompt(build_workflow(spec, prompt, seed, asset, image_name))
        images = wait_for_images(prompt_id, spec.output_node)
        path = candidate_path(asset_id, workflow_name, seed)
        path.write_bytes(download_image(images[0]))
        record = {
            "asset_id": asset_id,
            "workflow": workflow_name,
            "workflow_file": spec.file.as_posix(),
            "seed": seed,
            "source": source.relative_to(ROOT).as_posix() if source else None,
            "width": asset.width,
            "height": asset.height,
            "prompt": prompt,
        }
        path.with_suffix(".json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        print(f"{path.relative_to(ROOT).as_posix()}  ({time.perf_counter() - started:.1f} s)")
        paths.append(path)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate candidate images for one asset.")
    parser.add_argument("asset_id")
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--seeds", type=int, nargs="+")
    parser.add_argument("--workflow", help="workflow name from the manifest; default: the asset's")
    args = parser.parse_args()
    seeds: list[int] = args.seeds or [random.randrange(2**32) for _ in range(args.count)]
    generate(args.asset_id, seeds, args.workflow)


if __name__ == "__main__":
    main()
