"""Load a case folder into a `Case`, reporting every mistake in it at once."""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import yaml
from pydantic import BaseModel, TypeAdapter, ValidationError

from harrow.engine.cases.checks import check_case
from harrow.engine.cases.problems import CaseError, Problem
from harrow.engine.cases.schema import (
    Case,
    CaseManifest,
    Ending,
    Evidence,
    LoreFile,
    LoreHeader,
    Npc,
    Scene,
)
from harrow.engine.cases.texts import I18N_DIR, NPCS_DIR, STRINGS_FILE, check_texts, flatten
from harrow.engine.values import ID_PATTERN

CASE_FILE = "case.yaml"
SCENES_DIR = "scenes"
EVIDENCE_FILE = "evidence.yaml"
ENDINGS_FILE = "endings.yaml"
LORE_DIR = "lore"
FRONT_MATTER = re.compile(r"\A---\n(.*?\n)---\n", re.DOTALL)
NO_FRONT_MATTER = "start the file with front matter: ---, visibility: public or npc:<id>, ---"


def load_case(folder: Path) -> Case:
    """Read and check the whole case. Raises `CaseError` listing every problem found."""
    reader = Reader(folder)
    manifest = reader.model(CASE_FILE, CaseManifest)
    scenes = reader.models_in(SCENES_DIR, Scene, required=True)
    npcs = reader.models_in(NPCS_DIR, Npc, required=False)
    evidence = reader.items(EVIDENCE_FILE, Evidence, required=False)
    endings = reader.items(ENDINGS_FILE, Ending, required=True)
    texts = reader.texts(manifest.languages if manifest else [])
    lore = reader.lore()
    reader.unique_ids(EVIDENCE_FILE, [item.id for item in evidence], "evidence")
    if manifest is None or reader.problems:
        raise CaseError(folder, reader.problems)
    case = Case(
        folder=folder,
        manifest=manifest,
        scenes={
            scene_id: reader.with_picture(scene_id, scene) for scene_id, scene in scenes.items()
        },
        npcs=npcs,
        evidence={item.id: item for item in evidence},
        endings=endings,
        texts=texts,
        lore=lore,
    )
    problems = [*reader.problems, *check_case(case), *check_texts(case)]
    if problems:
        raise CaseError(folder, problems)
    return case


class Failed:
    """Marks a file that could not be read; its problem is already reported."""


FAILED = Failed()


@dataclass
class Reader:
    folder: Path
    problems: list[Problem] = field(default_factory=list[Problem])

    def name(self, path: Path) -> str:
        return path.relative_to(self.folder).as_posix()

    def report(self, path: Path, where: str, message: str) -> None:
        self.problems.append(Problem(self.name(path), where, message))

    def text(self, path: Path) -> str | Failed:
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            self.report(path, "", "the file is missing")
        except (OSError, UnicodeError) as exc:
            self.report(path, "", f"cannot be read: {exc}")
        return FAILED

    def read(self, path: Path) -> object:
        """Parsed YAML, or `FAILED`."""
        text = self.text(path)
        return text if isinstance(text, Failed) else self.parse(path, text)

    def parse(self, path: Path, text: str, first_line: int = 1) -> object:
        """YAML from `text`, which starts on line `first_line` of `path`. Only `yaml.safe_load`:
        case files can never run code."""
        try:
            return yaml.safe_load(text)
        except yaml.MarkedYAMLError as exc:
            mark = exc.problem_mark
            where = f"line {mark.line + first_line}" if mark is not None else ""
            self.report(path, where, f"not valid YAML: {exc.problem}")
        except yaml.YAMLError as exc:
            self.report(path, "", f"cannot be read: {exc}")
        return FAILED

    def validate[M: BaseModel](
        self, path: Path, model: type[M], data: object, where: str = ""
    ) -> M | None:
        try:
            return TypeAdapter(model).validate_python(data)
        except ValidationError as exc:
            for error in exc.errors():
                self.report(path, location(where, error["loc"]), error["msg"])
            return None

    def model[M: BaseModel](self, file: str, model: type[M]) -> M | None:
        path = self.folder / file
        data = self.read(path)
        return None if data is FAILED else self.validate(path, model, data)

    def models_in[M: BaseModel](
        self, folder: str, model: type[M], *, required: bool
    ) -> dict[str, M]:
        """One model per `<id>.yaml` in `folder`; the file name is the id."""
        directory = self.folder / folder
        if not directory.is_dir():
            if required:
                self.report(directory, "", "the folder is missing")
            return {}
        models: dict[str, M] = {}
        for path in sorted(directory.glob("*.yaml")):
            if not re.fullmatch(ID_PATTERN, path.stem):
                self.report(path, "", "the file name is the id: use lower_case_with_underscores")
                continue
            data = self.read(path)
            if data is not FAILED and (item := self.validate(path, model, data)):
                models[path.stem] = item
        return models

    def items[M: BaseModel](self, file: str, model: type[M], *, required: bool) -> list[M]:
        path = self.folder / file
        if not required and not path.exists():
            return []
        data = self.read(path)
        if data is FAILED or data is None:
            return []
        if not isinstance(data, list):
            self.report(path, "", "expected a list of entries, each starting with `- id: ...`")
            return []
        items: list[M] = []
        for index, entry in enumerate(cast(list[object], data)):
            if item := self.validate(path, model, entry, entry_label(entry, index)):
                items.append(item)
        return items

    def unique_ids(self, file: str, ids: Sequence[str], kind: str) -> None:
        for item_id, count in Counter(ids).items():
            if count > 1:
                self.report(
                    self.folder / file, item_id, f"{kind} '{item_id}' is defined {count} times"
                )

    def texts(self, languages: Sequence[str]) -> dict[str, dict[str, str]]:
        """Flattened texts of every language listed in `case.yaml`."""
        root = self.folder / I18N_DIR
        if root.is_dir():
            for path in sorted(p for p in root.iterdir() if p.is_dir()):
                if path.name not in languages:
                    self.report(path, "", "this language is not listed in case.yaml")
        return {language: self.language_texts(root / language) for language in languages}

    def language_texts(self, root: Path) -> dict[str, str]:
        texts: dict[str, str] = {}
        strings = root / STRINGS_FILE
        if strings.is_file():
            texts |= self.text_file(strings, "")
        npcs = root / NPCS_DIR
        for path in sorted(npcs.glob("*.yaml")) if npcs.is_dir() else []:
            texts |= self.text_file(path, f"{NPCS_DIR}.{path.stem}")
        return texts

    def text_file(self, path: Path, prefix: str) -> dict[str, str]:
        data = self.read(path)
        if data is FAILED or data is None:
            return {}
        if not isinstance(data, Mapping):
            self.report(path, "", "expected texts under names, such as `title: ...`")
            return {}
        problems: list[Problem] = []
        texts = flatten(cast(Mapping[str, object], data), self.name(path), problems)
        self.problems += problems
        return {f"{prefix}.{key}" if prefix else key: text for key, text in texts.items()}

    def lore(self) -> list[LoreFile]:
        directory = self.folder / LORE_DIR
        paths = sorted(directory.glob("*.md")) if directory.is_dir() else []
        return [lore for path in paths if (lore := self.lore_file(path)) is not None]

    def lore_file(self, path: Path) -> LoreFile | None:
        text = self.text(path)
        if isinstance(text, Failed):
            return None
        front_matter = FRONT_MATTER.match(text)
        if front_matter is None:
            self.report(path, "", NO_FRONT_MATTER)
            return None
        data = self.parse(path, front_matter[1], first_line=2)
        header = None if data is FAILED else self.validate(path, LoreHeader, data)
        if header is None:
            return None
        return LoreFile(path.name, header.visibility, text[front_matter.end() :])

    def with_picture(self, scene_id: str, scene: Scene) -> Scene:
        """The scene with its picture path resolved against the scene file's folder."""
        path = self.folder / SCENES_DIR / f"{scene_id}.yaml"
        image = (path.parent / scene.image).resolve()
        if not image.is_file():
            self.report(path, "image", f"the picture is missing: {image}")
        return scene.model_copy(update={"image": image})


def location(where: str, loc: tuple[int | str, ...]) -> str:
    """`('facts', 2, 'unlock', 'all', 'all', 0)` → `facts[2].unlock.all[0]`, after `where`.

    A one-key condition shows up twice in Pydantic's path (the key, then the field), so repeats
    are dropped.
    """
    parts = [where] if where else []
    previous: int | str | None = None
    for item in loc:
        if isinstance(item, int):
            parts.append(f"[{item}]")
        elif item != previous:
            parts.append(f".{item}" if parts else item)
        previous = item
    return "".join(parts)


def entry_label(entry: object, index: int) -> str:
    """A list entry is named by its id when it has one, otherwise by its position."""
    if isinstance(entry, Mapping):
        entry_id = cast(Mapping[str, object], entry).get("id")
        if isinstance(entry_id, str) and entry_id:
            return entry_id
    return f"[{index}]"
