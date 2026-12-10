"""Load a scene picture and the clickable hotspots painted into it."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

type Point = tuple[float, float]


class Hotspot(BaseModel):
    """A clickable object in the scene, outlined by a polygon over the picture."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    description: str
    polygon: list[Point] = Field(min_length=3)

    @field_validator("polygon")
    @classmethod
    def points_are_fractions(cls, polygon: list[Point]) -> list[Point]:
        for x, y in polygon:
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise ValueError(f"point ({x}, {y}) is outside the picture; use fractions 0..1")
        return polygon


class Scene(BaseModel):
    """A scene picture with its hotspots. `image` is relative to the scene file."""

    model_config = ConfigDict(frozen=True)

    id: str
    image: Path
    hotspots: list[Hotspot]

    def hotspot(self, hotspot_id: str) -> Hotspot | None:
        return next((h for h in self.hotspots if h.id == hotspot_id), None)


def load_scene(path: Path) -> Scene:
    """Read a scene file and resolve its picture path against the file's folder."""
    scene = Scene.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    image = (path.parent / scene.image).resolve()
    if not image.is_file():
        raise FileNotFoundError(f"Scene '{scene.id}' points to a missing picture: {image}")
    return scene.model_copy(update={"image": image})


def hotspots_svg(scene: Scene) -> str:
    """SVG layer with one polygon per hotspot, drawn over the picture.

    The nested `viewBox="0 0 1 1"` stretches over the whole picture, so polygon points stay in
    the same 0..1 fractions as in the scene file.
    """
    polygons = "".join(
        f'<polygon id="hotspot-{h.id}" class="hotspot" '
        f'points="{" ".join(f"{x},{y}" for x, y in h.polygon)}" />'
        for h in scene.hotspots
    )
    return (
        '<svg x="0" y="0" width="100%" height="100%" viewBox="0 0 1 1" '
        f'preserveAspectRatio="none">{polygons}</svg>'
    )
