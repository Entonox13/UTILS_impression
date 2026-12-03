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
    Mode,
    PdfBuildError,
    Stack,
    build_pdf,
    output_page_count,
    source_page_count,
)


def _write_source(path: Path, pages: list[tuple[float, float]]) -> None:
    document = pymupdf.open()
    for index, (width, height) in enumerate(pages, start=1):
        page = document.new_page(width=width, height=height)
        page.insert_text((36, min(72, height - 10)), f"PAGE{index}")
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


def _sizes(path: Path) -> list[tuple[float, float]]:
    document = pymupdf.open(path)
    try:
        return [(page.rect.width, page.rect.height) for page in document]
    finally:
        document.close()


class OutputPageCountTests(unittest.TestCase):
    def test_separator_odd_document_two_stacks(self) -> None:
        stacks = [Stack(1, "A"), Stack(2, "B")]
        self.assertEqual(output_page_count(3, stacks, Mode.SEPARATOR), 14)

    def test_rotate_odd_document_two_stacks(self) -> None:
        stacks = [Stack(1), Stack(1)]
        self.assertEqual(output_page_count(3, stacks, Mode.ROTATE), 7)

    def test_single_page_two_stacks_separator(self) -> None:
        stacks = [Stack(1, "A"), Stack(1, "B")]
        self.assertEqual(output_page_count(1, stacks, Mode.SEPARATOR), 7)

    def test_rejects_zero_copies(self) -> None:
        with self.assertRaises(PdfBuildError):
            output_page_count(1, [Stack(0)], Mode.SEPARATOR)


class BuildPdfTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.temp.name)

    def tearDown(self) -> None:
        gc.collect()
        self.temp.cleanup()

    def _source(self, name: str, pages: list[tuple[float, float]]) -> Path:
        path = self.dir / name
        _write_source(path, pages)
        return path

    def test_separator_three_pages_collated_with_pad(self) -> None:
        source = self._source("trois.pdf", [(595, 842)] * 3)
        dest = self.dir / "sortie.pdf"
        stacks = [Stack(1, "Été"), Stack(2, "B")]
        count = build_pdf(source, stacks, Mode.SEPARATOR, dest)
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

    def test_separator_one_page_two_stacks(self) -> None:
        source = self._source("une.pdf", [(595, 842)])
        dest = self.dir / "sortie.pdf"
        count = build_pdf(
            source,
            [Stack(1, "Un"), Stack(1, "")],
            Mode.SEPARATOR,
            dest,
        )
        self.assertEqual(count, output_page_count(1, [Stack(1, "Un"), Stack(1, "")], Mode.SEPARATOR))
        self.assertEqual(
            _tokens(dest),
            ["Un", "BLANK", "PAGE1", "BLANK", "BLANK", "BLANK", "PAGE1"],
        )

    def test_empty_mention_is_blank_sheet(self) -> None:
        source = self._source("une.pdf", [(595, 842)])
        dest = self.dir / "sortie.pdf"
        build_pdf(source, [Stack(1, "   ")], Mode.SEPARATOR, dest)
        self.assertEqual(_tokens(dest), ["BLANK", "BLANK", "PAGE1"])

    def test_rotate_alternates_and_has_no_separator(self) -> None:
        source = self._source("trois.pdf", [(595, 842)] * 3)
        dest = self.dir / "sortie.pdf"
        stacks = [Stack(1, "ignoré"), Stack(1, "aussi"), Stack(1)]
        count = build_pdf(source, stacks, Mode.ROTATE, dest)
        self.assertEqual(count, output_page_count(3, stacks, Mode.ROTATE))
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
        build_pdf(source, [Stack(1), Stack(1)], Mode.ROTATE, dest)
        self.assertEqual(_rotations(dest), [90, 0, 270])

    def test_pad_uses_last_content_size_separator_uses_first(self) -> None:
        source = self._source(
            "mix.pdf",
            [(100, 100), (100, 100), (250, 350)],
        )
        dest = self.dir / "sortie.pdf"
        build_pdf(source, [Stack(1, "A"), Stack(1, "B")], Mode.SEPARATOR, dest)
        sizes = _sizes(dest)
        self.assertEqual(len(sizes), output_page_count(3, [Stack(1, "A"), Stack(1, "B")], Mode.SEPARATOR))
        self.assertEqual(sizes[0], (100, 100))
        self.assertEqual(sizes[1], (100, 100))
        self.assertEqual(sizes[4], (250, 350))
        self.assertEqual(sizes[5], (250, 350))
        self.assertEqual(sizes[6], (100, 100))

    def test_missing_file(self) -> None:
        with self.assertRaises(PdfBuildError) as caught:
            build_pdf(self.dir / "absent.pdf", [Stack(1)], Mode.ROTATE, self.dir / "out.pdf")
        self.assertIn("introuvable", str(caught.exception))

    def test_refuses_to_overwrite_source(self) -> None:
        source = self._source("une.pdf", [(595, 842)])
        with self.assertRaises(PdfBuildError):
            build_pdf(source, [Stack(1)], Mode.ROTATE, source)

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
        stacks = [Stack(10), Stack(10)]
        build_pdf(source, stacks, Mode.ROTATE, dest)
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
            self.assertEqual(
                [item.rotation for item in produced],
                [0] * 10 + [180] * 10,
            )
        finally:
            produced.close()

    def test_unreadable_pdf(self) -> None:
        garbage = self.dir / "faux.pdf"
        garbage.write_text("pas un pdf", encoding="utf-8")
        with self.assertRaises(PdfBuildError) as caught:
            build_pdf(garbage, [Stack(1)], Mode.SEPARATOR, self.dir / "out.pdf")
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
            build_pdf(source, [Stack(1)], Mode.ROTATE, self.dir / "out.pdf")
        self.assertIn("chiffr", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
