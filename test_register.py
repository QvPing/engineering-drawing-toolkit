import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import make_drawings_reference as toolkit
import openpyxl
from reportlab.pdfgen.canvas import Canvas


def run(*args):
    with patch.object(sys, "argv", ["toolkit", *map(str, args)]):
        toolkit.main()


class RegisterTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = self.root / "library"
        self.lib.mkdir()
        for name in ["GA-01_A H01-H03.pdf", "GA-01_B.pdf", "scan.pdf"]:
            doc = Canvas(str(self.lib / name))
            if not name.startswith("scan"):
                doc.drawString(40, 600, "UNIT-11")
                doc.showPage()
                doc.drawString(40, 600, "UNIT-1")
            doc.showPage()
            doc.save()
        self.index = toolkit.DrawingIndex(self.lib)
        self.rows = toolkit.probe(self.index, ["UNIT-1"])

    def test_workflow(self):
        config = self.root / "review.json"
        book = self.root / "register.xlsx"
        dest = self.root / "package"
        run("probe", self.lib, "UNIT-1", "-o", config)
        rows = json.loads(config.read_text(encoding="utf8"))
        row = rows[0]
        self.assertEqual(row["hits"], {"UNIT-1": [2]})
        self.assertTrue(rows[-1]["review"])
        self.assertFalse(row["include"])
        row.update(include=True, note="=2+2")
        config.write_text(json.dumps(rows), encoding="utf8")
        run("build", self.lib, config, book)
        wb = openpyxl.load_workbook(book)
        self.assertEqual(wb.active["F2"].data_type, "s")
        wb.close()
        run("copy", self.lib, book, dest)
        self.assertEqual(
            (dest / row["file"]).read_bytes(), (self.lib / row["file"]).read_bytes()
        )
        with self.assertRaises(FileExistsError):
            run("copy", self.lib, book, dest)

    def test_revision_and_paths(self):
        for row in self.rows[:2]:
            row["include"] = True
        with self.assertRaises(ValueError):
            toolkit.checked(self.rows, self.index)
        self.rows[0]["file"] = "../outside.pdf"
        with self.assertRaises(ValueError):
            toolkit.checked(self.rows, self.index)

    def test_tags(self):
        self.assertEqual(self.index.search_tag("H02", "hv"), [self.rows[0]["file"]])
        self.assertEqual(toolkit.expand_anchor_tag("AB12 3C"), ["AB1", "AB2", "AB3C"])
        with self.assertRaises(ValueError):
            toolkit.expand_hv_tag("H01-V03")
