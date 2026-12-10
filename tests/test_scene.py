from pathlib import Path

import pytest
from pydantic import ValidationError

from harrow.scene import load_scene

STUDY = Path(__file__).parents[1] / "cases" / "01_greyhallow" / "scenes" / "study.yaml"

SCENE_YAML = """\
id: hall
image: pictures/hall.png
hotspots:
  - id: clock
    name: Clock
    description: It stopped at ten past two.
    polygon: {polygon}
"""


def write_scene(folder: Path, polygon: str = "[[0.1, 0.1], [0.2, 0.1], [0.2, 0.3]]") -> Path:
    (folder / "pictures").mkdir()
    (folder / "pictures" / "hall.png").write_bytes(b"")
    scene_file = folder / "hall.yaml"
    scene_file.write_text(SCENE_YAML.format(polygon=polygon), encoding="utf-8")
    return scene_file


def test_study_scene_loads_with_the_glass_and_vial() -> None:
    scene = load_scene(STUDY)

    assert scene.image.is_file()
    assert scene.hotspot("brandy_glass") is not None
    assert scene.hotspot("laudanum_vial") is not None


def test_picture_path_is_resolved_from_the_scene_folder(tmp_path: Path) -> None:
    scene = load_scene(write_scene(tmp_path))

    assert scene.image == (tmp_path / "pictures" / "hall.png").resolve()


def test_missing_picture_is_reported(tmp_path: Path) -> None:
    scene_file = write_scene(tmp_path)
    (tmp_path / "pictures" / "hall.png").unlink()

    with pytest.raises(FileNotFoundError, match=r"hall\.png"):
        load_scene(scene_file)


@pytest.mark.parametrize(
    "polygon",
    [
        "[[0.1, 0.1], [1.2, 0.1], [0.2, 0.3]]",  # pixels or a typo, not a fraction
        "[[0.1, 0.1], [0.2, 0.1]]",  # two points are not an area
    ],
)
def test_bad_polygons_are_rejected(tmp_path: Path, polygon: str) -> None:
    with pytest.raises(ValidationError):
        load_scene(write_scene(tmp_path, polygon))
