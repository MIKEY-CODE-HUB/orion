"""Bounded document parser, invoked as a worker with no application credentials."""

import io
import json
import re
import resource
import sys
import zipfile
from pathlib import Path

MAX_UPLOAD = 5 * 1024 * 1024
MAX_TEXT = 200_000
MAX_SECTIONS = 200
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract(suffix: str, data: bytes):
    if suffix == ".pdf":
        from pypdf import PdfReader

        if not data.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF header")
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted or len(reader.pages) > MAX_SECTIONS:
            raise ValueError("Unsupported PDF")
        for number, page in enumerate(reader.pages, 1):
            yield number, None, page.extract_text()
        return

    if suffix == ".docx":
        from defusedxml.ElementTree import fromstring

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            member = archive.getinfo("word/document.xml")
            if member.file_size > MAX_UPLOAD:
                raise ValueError("DOCX text stream is too large")
            tree = fromstring(archive.read(member))
        if tree.tag != WORD_NS + "document":
            raise ValueError("Invalid DOCX document")
        text = "\n".join(
            "".join(node.text or "" for node in paragraph.iter(WORD_NS + "t"))
            for paragraph in tree.iter(WORD_NS + "p")
        )
        yield None, None, text
        return

    text = data.decode("utf-8-sig")
    if any(ord(char) < 32 and char not in "\t\n\r" for char in text):
        raise ValueError("Invalid text document")
    if suffix == ".txt":
        yield None, None, text
        return
    heading = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+)$", re.MULTILINE)
    start, section = 0, None
    for match in heading.finditer(text):
        yield None, section, text[start:match.start()]
        start, section = match.start(), match.group(1)[:200]
    yield None, section, text[start:]


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
    suffix = Path(sys.argv[1]).suffix.lower()
    data = sys.stdin.buffer.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD or suffix not in {".pdf", ".docx", ".md", ".txt"}:
        return 1
    sections = []
    total = 0
    try:
        for page, section, text in extract(suffix, data):
            if not text.strip():
                continue
            total += len(text)
            if total > MAX_TEXT or len(sections) >= MAX_SECTIONS:
                return 1
            sections.append((page, section, text))
    except Exception:
        return 1
    json.dump(sections, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
