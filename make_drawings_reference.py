"""Probe searchable PDFs, review selections, then build and copy a register."""

import argparse
import json
import re
import shutil
from pathlib import Path

import openpyxl
import pdfplumber
from openpyxl.styles import Font, PatternFill
from tags import expand_anchor_tag, expand_hv_tag, parse_sheet2_temp_type, parse_sheet3

PATTERN = r"(?P<number>.+)_(?P<revision>[A-Za-z0-9.-]+)(?:\s+(?P<tag>.*))?\.pdf"
HEADER = ("Drawing", "Revision", "Relative PDF", "Tag", "Matched pages", "Note")


class DrawingIndex:
    def __init__(self, root, pattern=PATTERN):
        self.root = Path(root).resolve(strict=True)
        self.files = {}
        regex = re.compile(pattern, re.IGNORECASE)
        if not {"number", "revision"} <= regex.groupindex.keys():
            raise ValueError("Filename pattern needs named number and revision groups")
        for path in sorted(self.root.rglob("*")):
            if path.suffix.lower() != ".pdf" or not path.is_file():
                continue
            if not path.resolve().is_relative_to(self.root):
                raise ValueError("Outside library: " + path.name)
            match = regex.fullmatch(path.name)
            row = match.groupdict() if match else {}
            rel = path.relative_to(self.root).as_posix()
            self.files[rel] = {
                key: (row.get(key) or "").strip()
                for key in ("number", "revision", "tag")
            }

    def find(self, number, revision=None):
        return [
            p
            for p, f in self.files.items()
            if f["number"] == number and (revision is None or f["revision"] == revision)
        ]

    def search_tag(self, code, mode="literal"):
        expand = {
            "anchor": expand_anchor_tag,
            "hv": expand_hv_tag,
            "literal": lambda tag: tag.upper().split(),
        }[mode]
        return [p for p, f in self.files.items() if code.upper() in expand(f["tag"])]


def probe(index, terms, bridge=False):
    patterns = {
        term: re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)
        for term in terms
        if term.strip()
    }
    rows = []
    for rel, meta in index.files.items():
        row = {
            **meta,
            "file": rel,
            "include": False,
            "hits": {},
            "review": [],
            "note": "",
        }
        if not meta["number"] or not meta["revision"]:
            row["review"].append("Check filename")
        elif len(index.find(meta["number"])) > 1:
            row["review"].append("Multiple files for this drawing")
        with pdfplumber.open(index.root / rel) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if not text.strip():
                    row["review"].append(f"Page {page.page_number}: no searchable text")
                for term, regex in patterns.items():
                    if regex.search(text):
                        row["hits"].setdefault(term, []).append(page.page_number)
                if bridge and text:
                    fields = parse_sheet3(text + "\n")
                    fields["temporary_type"] = parse_sheet2_temp_type(text)
                    if any(fields.values()):
                        row.setdefault("bridge_hints", {})[str(page.page_number)] = (
                            fields
                        )
                page.close()
        rows.append(row)
    if not rows:
        raise ValueError("No PDFs found")
    return rows


def checked(rows, index):
    seen = set()
    result = []
    for row in rows:
        if row.get("include") is not True:
            continue
        rel = row["file"]
        if rel not in index.files:
            raise ValueError(f"Unknown PDF: {rel}")
        for field in ("number", "revision"):
            value = row[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Missing {field}: {rel}")
            actual = index.files[rel][field]
            if actual and value != actual:
                raise ValueError(f"Check {field} against filename: {rel}")
        key = row["number"].strip().casefold()
        if key in seen:
            raise ValueError("Choose only one revision for " + key)
        seen.add(key)
        result.append(row)
    if not result:
        raise ValueError(
            "Review the file list and set include to true for at least one PDF"
        )
    return result


def write_xlsx(rows, output):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "References"
    sheet.append(HEADER)
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="17435A")
        cell.font = Font(bold=True, color="FFFFFF")
    for row in rows:
        pages = " | ".join(
            f"{k}: {', '.join(map(str, v))}" for k, v in row.get("hits", {}).items()
        )
        values = [
            row["number"],
            row["revision"],
            row["file"],
            row.get("tag", ""),
            pages,
            row.get("note", ""),
        ]
        sheet.append([str(v) for v in values])
        for cell in sheet[sheet.max_row]:
            cell.data_type = "s"
    for col, width in zip("ABCDEF", (24, 14, 52, 26, 36, 44)):
        sheet.column_dimensions[col].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    with Path(output).open("xb") as stream:
        book.save(stream)
    book.close()


def read_xlsx(path):
    book = openpyxl.load_workbook(path, read_only=True)
    try:
        values = book["References"].values
        if next(values) != HEADER:
            raise ValueError("Unexpected reference columns")
        return [
            {"number": n, "revision": r, "file": p, "include": True}
            for n, r, p, *_ in values
            if p
        ]
    finally:
        book.close()


def copy_drawings(rows, index, dest):
    dest = Path(dest).resolve()
    if dest.is_relative_to(index.root):
        raise ValueError("Use a new directory outside the source library")
    dest.mkdir(parents=True, exist_ok=False)
    for row in rows:
        rel = row["file"]
        src = (index.root / rel).resolve(strict=True)
        if not src.is_relative_to(index.root) or rel not in index.files:
            raise ValueError("PDF outside index")
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as source, target.open("xb") as out:
            shutil.copyfileobj(source, out)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    for cmd in ("probe", "build", "copy"):
        parser = sub.add_parser(cmd)
        parser.add_argument("library", type=Path)
        parser.add_argument("--pattern", default=PATTERN)
        if cmd == "probe":
            parser.add_argument("terms", nargs="*")
            parser.add_argument("--bridge", action="store_true")
            parser.add_argument("-o", type=Path, default=Path("review.json"))
        else:
            parser.add_argument("input", type=Path)
            parser.add_argument("output", type=Path)
    args = cli.parse_args()
    index = DrawingIndex(args.library, args.pattern)
    if args.command == "probe":
        rows = probe(index, args.terms, args.bridge)
        with args.o.open("x", encoding="utf-8") as stream:
            json.dump(rows, stream, ensure_ascii=False, indent=2)
    elif args.command == "build":
        rows = checked(json.loads(args.input.read_text(encoding="utf-8-sig")), index)
        write_xlsx(rows, args.output)
    else:
        rows = checked(read_xlsx(args.input), index)
        copy_drawings(rows, index, args.output)
    print(args.command, len(rows), "PDF(s)")


if __name__ == "__main__":
    main()
