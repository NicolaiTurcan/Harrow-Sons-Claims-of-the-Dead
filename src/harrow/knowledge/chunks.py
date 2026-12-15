"""The case's lore as chunks: one per `##` section, each readable on its own."""

from dataclasses import dataclass

from harrow.engine.cases.schema import Case, LoreFile
from harrow.engine.values import Id

PUBLIC = "public"


@dataclass(frozen=True)
class Chunk:
    """One lore section, with the title of its file in front so it makes sense alone."""

    id: str
    """Unique in the case, such as `agnes.md#2`."""
    text: str
    case: Id
    visibility: str
    """`public`, or `npc:<id>` for background only that NPC knows."""
    file: str
    section: str

    def metadata(self) -> dict[str, str]:
        return {
            "case": self.case,
            "visibility": self.visibility,
            "file": self.file,
            "section": self.section,
        }


def lore_chunks(case: Case) -> list[Chunk]:
    """Every `##` section of every lore file of the case, in file order."""
    return [chunk for lore in case.lore for chunk in file_chunks(case.manifest.id, lore)]


def file_chunks(case_id: Id, lore: LoreFile) -> list[Chunk]:
    sections = [(heading, text) for heading, text in lore.sections() if heading]
    return [
        Chunk(
            id=f"{lore.name}#{number}",
            text=f"{lore.title}: {heading}\n{body(text)}",
            case=case_id,
            visibility=lore.visibility,
            file=lore.name,
            section=heading,
        )
        for number, (heading, text) in enumerate(sections, start=1)
    ]


def body(section: str) -> str:
    """The section without its `## ` heading line."""
    return section.partition("\n")[2].strip()


def visible_to(npc_id: Id) -> list[str]:
    """The visibilities an NPC may read: public lore and their own."""
    return [PUBLIC, f"npc:{npc_id}"]
