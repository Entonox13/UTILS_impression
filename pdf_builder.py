"""Assemblage d'un PDF d'impression recto-verso en piles.

Une feuille physique occupe deux pages consécutives : le recto est une page
impaire (1, 3, 5…), le verso la page paire qui suit. Les copies d'un document
de plusieurs pages s'enchaînent sans page vide. Un document d'une seule page
est un recto : chaque copie, sauf la toute dernière du fichier, est suivie
d'un verso blanc. Une pile suivante commence toujours sur un recto.
"""

from __future__ import annotations

import gc
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Sequence

import pymupdf

MAX_STACKS = 99


def _app_dir() -> Path:
    """Dossier du programme, y compris dans un exe ou une AppImage PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


def _font_candidates() -> tuple[Path, ...]:
    bundled = _app_dir() / "fonts" / "DejaVuSans.ttf"
    return (
        bundled,
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    )


class PdfBuildError(Exception):
    """Erreur explicable à l'utilisateur, message en français."""


_POINT_PER_MM = 72 / 25.4
A4_SIZE = (210 * _POINT_PER_MM, 297 * _POINT_PER_MM)
A3_SIZE = (297 * _POINT_PER_MM, 420 * _POINT_PER_MM)


class Mode(Enum):
    SEPARATOR = "separator"
    SEPARATOR_A4 = "separator-a4"
    SEPARATOR_A3 = "separator-a3"
    ROTATE = "rotate"


def _uses_separator(mode: Mode) -> bool:
    return mode is not Mode.ROTATE


@dataclass(frozen=True)
class Stack:
    copies: int
    pages: int
    name: str = ""
    source: Path | None = None


def parse_stacks(stacks: Sequence[Stack]) -> list[Stack]:
    if not stacks:
        raise PdfBuildError("Indiquez au moins une pile.")
    if len(stacks) > MAX_STACKS:
        raise PdfBuildError(f"Le nombre de piles est limité à {MAX_STACKS}.")
    parsed: list[Stack] = []
    for index, stack in enumerate(stacks, start=1):
        copies = stack.copies
        if isinstance(copies, bool) or not isinstance(copies, int) or copies < 1:
            raise PdfBuildError(f"La pile {index} doit avoir au moins une copie.")
        pages = stack.pages
        if isinstance(pages, bool) or not isinstance(pages, int) or pages < 1:
            raise PdfBuildError(f"La pile {index} n'a aucune page.")
        parsed.append(
            Stack(
                copies=copies,
                pages=pages,
                name=stack.name or "",
                source=None if stack.source is None else Path(stack.source),
            )
        )
    return parsed


def output_page_count(stacks: Sequence[Stack], mode: Mode) -> int:
    """Nombre de pages du PDF produit, sans ouvrir les fichiers sources."""
    stacks = parse_stacks(stacks)
    if not isinstance(mode, Mode):
        raise PdfBuildError("Mode de séparation inconnu.")
    total = 0
    last = len(stacks) - 1
    for index, stack in enumerate(stacks):
        if _uses_separator(mode):
            total += 2
        if stack.pages == 1:
            for copy_index in range(stack.copies):
                total += 1
                another_copy = copy_index != stack.copies - 1 or index != last
                if another_copy and total % 2 == 1:
                    total += 1
            continue
        total += stack.pages * stack.copies
        if index != last and total % 2 == 1:
            total += 1
    return total


def source_page_count(source: Path | str) -> int:
    document = _open_source(source)
    try:
        return document.page_count
    finally:
        document.close()


def build_pdf(
    stacks: Sequence[Stack],
    mode: Mode,
    dest: Path | str,
) -> int:
    """Écrit le PDF d'impression et retourne son nombre de pages."""
    stacks = parse_stacks(stacks)
    if not isinstance(mode, Mode):
        raise PdfBuildError("Mode de séparation inconnu.")

    dest_path = Path(dest)
    if not dest_path.parent.exists():
        raise PdfBuildError("Dossier de destination introuvable.")
    if dest_path.exists() and _same_as_source(dest_path, stacks):
        raise PdfBuildError("Enregistrez le résultat sous un autre nom que le fichier source.")

    documents: dict[Path, pymupdf.Document] = {}
    out = pymupdf.open()
    try:
        for index, stack in enumerate(stacks, start=1):
            if stack.source is None:
                raise PdfBuildError(f"La pile {index} n'a pas de fichier.")
        needs_font = _uses_separator(mode) and any(stack.name.strip() for stack in stacks)
        font_file = _font_file() if needs_font else None
        last = len(stacks) - 1
        for index, stack in enumerate(stacks):
            source = _document_for(documents, index + 1, stack)
            if _uses_separator(mode):
                separator_size = _separator_size(mode, source[0])
                _add_blank(out, separator_size)
                _draw_mention(out[-1], stack.name, font_file)
                _add_blank(out, separator_size)
            rotate = mode is Mode.ROTATE and index % 2 == 1
            for copy_index in range(stack.copies):
                _append_document(out, source, rotate)
                if stack.pages != 1:
                    continue
                another_copy = copy_index != stack.copies - 1 or index != last
                if another_copy and out.page_count % 2 == 1:
                    _add_blank(out, _visual_size(out[-1]))
            if stack.pages != 1 and index != last and out.page_count % 2 == 1:
                _add_blank(out, _visual_size(out[-1]))
        page_count = out.page_count
        out.save(dest_path, garbage=4, deflate=True)
        return page_count
    finally:
        out.close()
        for document in documents.values():
            document.close()


def _same_as_source(dest: Path, stacks: Sequence[Stack]) -> bool:
    resolved = dest.resolve()
    for stack in stacks:
        if stack.source is None:
            continue
        path = Path(stack.source)
        if path.is_file() and path.resolve() == resolved:
            return True
    return False


def _document_for(
    documents: dict[Path, pymupdf.Document],
    stack_number: int,
    stack: Stack,
) -> pymupdf.Document:
    path = Path(stack.source) if stack.source is not None else None
    if path is None:
        raise PdfBuildError(f"La pile {stack_number} n'a pas de fichier.")
    if not path.is_file():
        raise PdfBuildError(f"Pile {stack_number} : fichier introuvable.")
    key = path.resolve()
    cached = documents.get(key)
    if cached is not None:
        return cached
    try:
        document = _open_source(path)
    except PdfBuildError as exc:
        raise PdfBuildError(f"Pile {stack_number} : {exc}") from exc
    documents[key] = document
    return document


def _open_source(source: Path | str) -> pymupdf.Document:
    path = Path(source)
    if not path.is_file():
        raise PdfBuildError("Fichier introuvable.")
    try:
        document = pymupdf.open(path)
    except Exception as exc:
        # Sous Windows, MuPDF peut garder le fichier ouvert après l'échec.
        gc.collect()
        raise PdfBuildError("PDF illisible.") from exc
    if document.is_encrypted and not document.authenticate(""):
        document.close()
        raise PdfBuildError("PDF chiffré : mot de passe requis.")
    if document.page_count < 1:
        document.close()
        raise PdfBuildError("Le PDF ne contient aucune page.")
    return document


def _separator_size(mode: Mode, first_page: pymupdf.Page) -> tuple[float, float]:
    if mode is Mode.SEPARATOR_A4:
        return A4_SIZE
    if mode is Mode.SEPARATOR_A3:
        return A3_SIZE
    return _visual_size(first_page)


def _visual_size(page: pymupdf.Page) -> tuple[float, float]:
    rect = page.rect
    return float(rect.width), float(rect.height)


def _add_blank(document: pymupdf.Document, size: tuple[float, float]) -> None:
    width, height = size
    document.new_page(width=width, height=height)


def _append_document(out: pymupdf.Document, src: pymupdf.Document, rotate: bool) -> None:
    start = out.page_count
    out.insert_pdf(src)
    if not rotate:
        return
    for index in range(start, out.page_count):
        page = out[index]
        page.set_rotation((page.rotation + 180) % 360)


def _font_file() -> Path:
    for candidate in _font_candidates():
        if candidate.is_file():
            return candidate
    raise PdfBuildError("Police introuvable pour écrire la mention.")


def _wrap_lines(font: pymupdf.Font, text: str, fontsize: float, max_width: float) -> list[str]:
    lines: list[str] = []
    for paragraph in text.splitlines():
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = ""
        for word in words:
            trial = word if not current else f"{current} {word}"
            if font.text_length(trial, fontsize) <= max_width:
                current = trial
                continue
            if current:
                lines.append(current)
            current = word
        if current:
            lines.append(current)
    return lines or [""]


def _draw_mention(page: pymupdf.Page, text: str, font_file: Path | None) -> None:
    mention = (text or "").strip()
    if not mention:
        return
    if font_file is None:
        raise PdfBuildError("Police introuvable pour écrire la mention.")
    font = pymupdf.Font(fontfile=str(font_file))
    max_width = page.rect.width * 0.84
    max_height = page.rect.height * 0.7
    fontsize = 36.0
    lines = _wrap_lines(font, mention, fontsize, max_width)
    while fontsize > 10:
        too_wide = any(
            font.text_length(line, fontsize) > max_width for line in lines if line
        )
        too_tall = (fontsize * 1.35) * len(lines) > max_height
        if not too_wide and not too_tall:
            break
        fontsize -= 2
        lines = _wrap_lines(font, mention, fontsize, max_width)
    page.insert_font(fontname="mention", fontfile=str(font_file))
    line_height = fontsize * 1.35
    total_height = line_height * len(lines)
    baseline = (page.rect.height - total_height) / 2 + fontsize * 0.8
    for line in lines:
        if line:
            width = font.text_length(line, fontsize)
            x = (page.rect.width - width) / 2
            page.insert_text(
                pymupdf.Point(x, baseline),
                line,
                fontname="mention",
                fontsize=fontsize,
                color=(0, 0, 0),
            )
        baseline += line_height
