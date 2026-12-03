"""Assemblage duplex : feuilles de séparation, remplissage, rotation."""

from __future__ import annotations

import gc
import os
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdf_builder import (  # noqa: E402
    A3_SIZE,
    A4_SIZE,
    Mode,
    PdfBuildError,
    Stack,
    build_pdf,
    output_page_count,
    source_page_count,
)


def _write_source(
    path: Path,
    pages: list[tuple[float, float]],
    labels: list[str] | None = None,
) -> None:
    document = pymupdf.open()
    for index, (width, height) in enumerate(pages, start=1):
        page = document.new_page(width=width, height=height)
        text = labels[index - 1] if labels is not None else f"PAGE{index}"
        page.insert_text((36, min(72, height - 10)), text)
    document.save(path)
    document.close()


def _tokens(path: Path) -> list[str]:
    document = pymupdf.open(path)
    try:
        tokens = []
        for page in document:
            text = page.get_text().strip()
            tokens.append(text if text else "BLANK")
        return tokens
    finally:
        document.close()


def _rotations(path: Path) -> list[int]:
    document = pymupdf.open(path)
    try:
        return [page.rotation for page in document]
    finally:
        document.close()


def stack(copies: int, pages: int, name: str = "", source: Path | None = None) -> Stack:
    return Stack(copies=copies, pages=pages, name=name, source=source)


def _sizes(path: Path) -> list[tuple[float, float]]:
    document = pymupdf.open(path)
    try:
        return [(page.rect.width, page.rect.height) for page in document]
    finally:
        document.close()


class OutputPageCountTests(unittest.TestCase):
    def test_separator_odd_document_two_stacks(self) -> None:
        stacks = [stack(1, 3, "A"), stack(2, 3, "B")]
        self.assertEqual(output_page_count(stacks, Mode.SEPARATOR), 14)

    def test_rotate_odd_document_two_stacks(self) -> None:
        stacks = [stack(1, 3), stack(1, 3)]
        self.assertEqual(output_page_count(stacks, Mode.ROTATE), 7)

    def test_single_page_two_stacks_separator(self) -> None:
        stacks = [stack(1, 1, "A"), stack(1, 1, "B")]
        self.assertEqual(output_page_count(stacks, Mode.SEPARATOR), 7)

    def test_mixed_lengths(self) -> None:
        stacks = [stack(1, 1), stack(1, 3)]
        self.assertEqual(output_page_count(stacks, Mode.SEPARATOR), 9)

    def test_rejects_zero_copies(self) -> None:
        with self.assertRaises(PdfBuildError):
            output_page_count([stack(0, 1)], Mode.SEPARATOR)

    def test_rejects_stack_without_pages(self) -> None:
        with self.assertRaises(PdfBuildError) as caught:
            output_page_count([Stack(copies=1, pages=0)], Mode.SEPARATOR)
        self.assertIn("pile 1", str(caught.exception).lower())


class BuildPdfTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.temp.name)

    def tearDown(self) -> None:
        gc.collect()
        self.temp.cleanup()

    def _source(
        self,
        name: str,
        pages: list[tuple[float, float]],
        labels: list[str] | None = None,
    ) -> Path:
        path = self.dir / name
        _write_source(path, pages, labels)
        return path

    def test_separator_three_pages_collated_with_pad(self) -> None:
        source = self._source("trois.pdf", [(595, 842)] * 3)
        dest = self.dir / "sortie.pdf"
        stacks = [stack(1, 3, "Été", source), stack(2, 3, "B", source)]
        count = build_pdf(stacks, Mode.SEPARATOR, dest)
        self.assertEqual(count, 14)
        self.assertEqual(source_page_count(dest), 14)
        self.assertEqual(
            _tokens(dest),
            [
                "Été",
                "BLANK",
                "PAGE1",
                "PAGE2",
                "PAGE3",
                "BLANK",
                "B",
                "BLANK",
                "PAGE1",
                "PAGE2",
                "PAGE3",
                "PAGE1",
                "PAGE2",
                "PAGE3",
            ],
        )

    def test_one_page_copies_each_get_a_blank_back(self) -> None:
        source = self._source("une.pdf", [(320, 480)], ["RECTO"])
        dest = self.dir / "sortie.pdf"
        stacks = [stack(3, 1, "Fiche", source)]
        count = build_pdf(stacks, Mode.SEPARATOR, dest)
        self.assertEqual(count, output_page_count(stacks, Mode.SEPARATOR))
        self.assertEqual(
            _tokens(dest),
            ["Fiche", "BLANK", "RECTO", "BLANK", "RECTO", "BLANK", "RECTO"],
        )
        sizes = _sizes(dest)
        self.assertEqual(sizes[2], (320, 480))
        self.assertEqual(sizes[3], (320, 480))
        self.assertEqual(sizes[5], (320, 480))

    def test_one_page_copies_rotate_without_trailing_blank(self) -> None:
        source = self._source("une.pdf", [(595, 842)], ["RECTO"])
        dest = self.dir / "sortie.pdf"
        stacks = [stack(2, 1, source=source)]
        count = build_pdf(stacks, Mode.ROTATE, dest)
        self.assertEqual(count, 3)
        self.assertEqual(_tokens(dest), ["RECTO", "BLANK", "RECTO"])
        self.assertEqual(_rotations(dest), [0, 0, 0])

    def test_separator_one_page_two_stacks(self) -> None:
        source = self._source("une.pdf", [(595, 842)])
        dest = self.dir / "sortie.pdf"
        stacks = [stack(1, 1, "Un", source), stack(1, 1, "", source)]
        count = build_pdf(stacks, Mode.SEPARATOR, dest)
        self.assertEqual(count, output_page_count(stacks, Mode.SEPARATOR))
        self.assertEqual(
            _tokens(dest),
            ["Un", "BLANK", "PAGE1", "BLANK", "BLANK", "BLANK", "PAGE1"],
        )

    def test_empty_mention_is_blank_sheet(self) -> None:
        source = self._source("une.pdf", [(595, 842)])
        dest = self.dir / "sortie.pdf"
        build_pdf([stack(1, 1, "   ", source)], Mode.SEPARATOR, dest)
        self.assertEqual(_tokens(dest), ["BLANK", "BLANK", "PAGE1"])

    def test_rotate_alternates_and_has_no_separator(self) -> None:
        source = self._source("trois.pdf", [(595, 842)] * 3)
        dest = self.dir / "sortie.pdf"
        stacks = [stack(1, 3, "ignoré", source), stack(1, 3, "aussi", source), stack(1, 3, source=source)]
        count = build_pdf(stacks, Mode.ROTATE, dest)
        self.assertEqual(count, output_page_count(stacks, Mode.ROTATE))
        self.assertEqual(
            _tokens(dest),
            ["PAGE1", "PAGE2", "PAGE3", "BLANK", "PAGE1", "PAGE2", "PAGE3", "BLANK", "PAGE1", "PAGE2", "PAGE3"],
        )
        self.assertEqual(
            _rotations(dest),
            [0, 0, 0, 0, 180, 180, 180, 0, 0, 0, 0],
        )

    def test_rotate_keeps_existing_rotation(self) -> None:
        source = self._source("une.pdf", [(595, 842)])
        document = pymupdf.open(source)
        document[0].set_rotation(90)
        document.save(source, incremental=True, encryption=pymupdf.PDF_ENCRYPT_KEEP)
        document.close()
        dest = self.dir / "sortie.pdf"
        build_pdf([stack(1, 1, source=source), stack(1, 1, source=source)], Mode.ROTATE, dest)
        self.assertEqual(_rotations(dest), [90, 0, 270])

    def test_forced_separator_size_leaves_content_unchanged(self) -> None:
        source = self._source("petit.pdf", [(120, 120)], ["AAA"])
        stacks = [stack(1, 1, "Fiche", source)]
        for mode, sheet in ((Mode.SEPARATOR_A4, A4_SIZE), (Mode.SEPARATOR_A3, A3_SIZE)):
            dest = self.dir / f"sortie-{mode.value}.pdf"
            count = build_pdf(stacks, mode, dest)
            self.assertEqual(count, output_page_count(stacks, Mode.SEPARATOR))
            self.assertEqual(_tokens(dest)[0], "Fiche")
            sizes = _sizes(dest)
            for actual in sizes[:2]:
                self.assertAlmostEqual(actual[0], sheet[0], places=2)
                self.assertAlmostEqual(actual[1], sheet[1], places=2)
            self.assertEqual(sizes[2], (120, 120))

    def test_pad_uses_last_content_size_separator_uses_first(self) -> None:
        source = self._source(
            "mix.pdf",
            [(100, 100), (100, 100), (250, 350)],
        )
        dest = self.dir / "sortie.pdf"
        stacks = [stack(1, 3, "A", source), stack(1, 3, "B", source)]
        build_pdf(stacks, Mode.SEPARATOR, dest)
        sizes = _sizes(dest)
        self.assertEqual(len(sizes), output_page_count(stacks, Mode.SEPARATOR))
        self.assertEqual(sizes[0], (100, 100))
        self.assertEqual(sizes[1], (100, 100))
        self.assertEqual(sizes[4], (250, 350))
        self.assertEqual(sizes[5], (250, 350))
        self.assertEqual(sizes[6], (100, 100))

    def test_missing_file(self) -> None:
        with self.assertRaises(PdfBuildError) as caught:
            build_pdf(
                [stack(1, 1, source=self.dir / "absent.pdf")],
                Mode.ROTATE,
                self.dir / "out.pdf",
            )
        self.assertIn("introuvable", str(caught.exception))

    def test_refuses_to_overwrite_source(self) -> None:
        source = self._source("une.pdf", [(595, 842)])
        with self.assertRaises(PdfBuildError):
            build_pdf([stack(1, 1, source=source)], Mode.ROTATE, source)

    def test_copies_reuse_the_same_content(self) -> None:
        source = self.dir / "lourd.pdf"
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 72), "PAGE1")
        pixmap = pymupdf.Pixmap(pymupdf.csRGB, 180, 180, os.urandom(180 * 180 * 3), False)
        page.insert_image(page.rect, pixmap=pixmap)
        document.save(source)
        document.close()
        dest = self.dir / "sortie.pdf"
        stacks = [stack(10, 1, source=source), stack(10, 1, source=source)]
        build_pdf(stacks, Mode.ROTATE, dest)
        self.assertLess(dest.stat().st_size, source.stat().st_size * 2)
        produced = pymupdf.open(dest)
        try:
            content_ids = [
                produced.xref_get_key(item.xref, "Contents")[1]
                for item in produced
                if "PAGE1" in item.get_text()
            ]
            self.assertEqual(len(content_ids), 20)
            self.assertEqual(set(content_ids), {content_ids[0]})
            self.assertEqual(produced.page_count, output_page_count(stacks, Mode.ROTATE))
            self.assertEqual(
                [item.rotation for item in produced],
                [0] * 20 + [180, 0] * 9 + [180],
            )
        finally:
            produced.close()

    def test_unreadable_pdf(self) -> None:
        garbage = self.dir / "faux.pdf"
        garbage.write_text("pas un pdf", encoding="utf-8")
        with self.assertRaises(PdfBuildError) as caught:
            build_pdf([stack(1, 1, source=garbage)], Mode.SEPARATOR, self.dir / "out.pdf")
        self.assertIn("illisible", str(caught.exception))

    def test_empty_pdf(self) -> None:
        empty = self.dir / "vide.pdf"
        empty.write_bytes(
            b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [] /Count 0 >>
endobj
xref
0 3
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
trailer
<< /Size 3 /Root 1 0 R >>
startxref
110
%%EOF
"""
        )
        with self.assertRaises(PdfBuildError) as caught:
            source_page_count(empty)
        self.assertIn("aucune page", str(caught.exception))

    def test_encrypted_pdf(self) -> None:
        source = self.dir / "secret.pdf"
        document = pymupdf.open()
        document.new_page()
        document.save(
            source,
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw="secret",
            owner_pw="owner",
        )
        document.close()
        with self.assertRaises(PdfBuildError) as caught:
            build_pdf([stack(1, 1, source=source)], Mode.ROTATE, self.dir / "out.pdf")
        self.assertIn("chiffr", str(caught.exception))

    def test_two_sources_keep_their_own_pages(self) -> None:
        short = self._source("court.pdf", [(120, 120)], ["AAA"])
        long = self._source("long.pdf", [(400, 500)] * 3, ["B1", "B2", "B3"])
        dest = self.dir / "sortie.pdf"
        stacks = [stack(1, 1, "Court", short), stack(1, 3, "Long", long)]
        count = build_pdf(stacks, Mode.SEPARATOR, dest)
        self.assertEqual(count, output_page_count(stacks, Mode.SEPARATOR))
        self.assertEqual(
            _tokens(dest),
            ["Court", "BLANK", "AAA", "BLANK", "Long", "BLANK", "B1", "B2", "B3"],
        )
        sizes = _sizes(dest)
        self.assertEqual(sizes[0], (120, 120))
        self.assertEqual(sizes[4], (400, 500))
        self.assertEqual(sizes[6], (400, 500))

    def test_different_sources_do_not_share_content(self) -> None:
        first = self._source("un.pdf", [(595, 842)], ["AAA"])
        second = self._source("deux.pdf", [(595, 842)], ["BBB"])
        dest = self.dir / "sortie.pdf"
        build_pdf(
            [stack(1, 1, source=first), stack(1, 1, source=second)],
            Mode.ROTATE,
            dest,
        )
        produced = pymupdf.open(dest)
        try:
            by_text: dict[str, str] = {}
            for page in produced:
                text = page.get_text().strip()
                if text:
                    by_text[text] = produced.xref_get_key(page.xref, "Contents")[1]
            self.assertNotEqual(by_text["AAA"], by_text["BBB"])
        finally:
            produced.close()


if __name__ == "__main__":
    unittest.main()
