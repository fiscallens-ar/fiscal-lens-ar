"""Read LegiScan's text payload for a single Arkansas measure (roadmap A03).

All or nothing. The caller may use the title separately, but never receives a
partial document. No downloaded file, OCR guess or extracted text is published.
"""
import base64
import binascii
import hashlib
from io import BytesIO
import re

# Bound document work and prompt size separately. Never slice off provisions.
MAX_BYTES = 12 * 1024 * 1024
MAX_PAGES = 200
MAX_CHARS = 300_000
EDIT_LEGEND = re.compile(r"stricken language.*?underlined language", re.I | re.S)
UNREADABLE = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\ufffd]|\(cid:\d+\)")
# Raise when the reader learns to read documents it used to refuse: a summary
# written from the title because its text was refused is then tried again.
READER_REVISION = 2


class IncompleteText(ValueError):
    """A short diagnostic safe to log alongside the bill and document IDs."""


def read_document(document, latest, provider_bill_id):
    """Verify the provider envelope before trusting the bytes or PDF layout.

    LegiScan API manual, getBillText and Bill Text Data Dictionary. MD5 here
    checks the provider's file identity, not the authenticity of the filing.
    """
    for field, expected in (("doc_id", latest.get("doc_id")), ("bill_id", provider_bill_id)):
        if type(expected) is not int or expected <= 0 or type(document.get(field)) is not int or document[field] != expected:
            raise IncompleteText(f"unconfirmed {field}")
    encoded = document.get("doc")
    if not isinstance(encoded, str) or not encoded or len(encoded) > 4 * ((MAX_BYTES + 2) // 3):
        raise IncompleteText("missing or oversized document")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise IncompleteText("invalid base64") from exc
    if not data or len(data) > MAX_BYTES or type(document.get("text_size")) is not int or len(data) != document["text_size"]:
        raise IncompleteText("inconsistent document size")
    checksum = hashlib.md5(data, usedforsecurity=False).hexdigest()
    if checksum != latest.get("text_hash") or checksum != str(document.get("text_hash")).lower():
        raise IncompleteText("unconfirmed document fingerprint")

    mime = str(document.get("mime", "")).partition(";")[0].strip().lower()
    if mime == "application/pdf":
        return _pdf(data)
    if mime == "text/plain":
        return _plain(data)
    raise IncompleteText("unsupported document format")


def _check_page(text, number):
    if UNREADABLE.search(text) or not re.search(r"[A-Za-z]{2}", text):
        raise IncompleteText(f"page {number} has missing or unreadable text")


def _plain(data):
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as exc:
        raise IncompleteText("invalid UTF-8") from exc
    if len(text) > MAX_CHARS or text.lstrip().startswith(("%PDF-", "<", "{\\rtf")):
        raise IncompleteText("oversized or mislabeled plain text")
    # Plain text cannot tell us where typography was stripped during conversion.
    if EDIT_LEGEND.search(text) or re.search(r"</?(?:del|ins|strike|u|s|html)\b", text, re.I):
        raise IncompleteText("unverified edit marks in plain text")
    pages = text.removesuffix("\f").split("\f")
    if len(pages) > MAX_PAGES:
        raise IncompleteText("too many pages")
    for number, page in enumerate(pages, 1):
        _check_page(page, number)
    return "\n\n".join(pages).strip()


def _pdf(data):
    # Import only for the opt-in PDF path. A missing parser never turns PDF
    # binary into a text prompt or breaks a normal title-only update.
    from pdfminer.converter import PDFPageAggregator
    from pdfminer.pdfdocument import PDFDocument
    from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
    from pdfminer.pdfpage import PDFPage
    from pdfminer.pdfparser import PDFParser
    from pdfminer.pdftypes import resolve1

    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise IncompleteText("incomplete PDF")
    pdf = PDFDocument(PDFParser(BytesIO(data)), fallback=False)
    count = resolve1(resolve1(pdf.catalog["Pages"])["Count"])
    if type(count) is not int or not 0 < count <= MAX_PAGES or pdf.encryption:
        raise IncompleteText("unsupported page count or encrypted PDF")
    resources = PDFResourceManager()
    # Leave layout analysis off. Arkansas's printed line numbers can otherwise
    # become a separate column placed before or after an entire section.
    device = PDFPageAggregator(resources, laparams=None)
    interpreter = PDFPageInterpreter(resources, device)
    pages = []
    length = 0
    for number, page in enumerate(PDFPage.create_pages(pdf), 1):
        if number > count or page.rotate or resolve1(page.annots):
            raise IncompleteText(f"page {number} has unsupported layout or annotations")
        interpreter.process_page(page)
        body = _page_text(device.get_result(), number)
        length += len(body) + 16
        if length > MAX_CHARS:
            raise IncompleteText("document exceeds the prompt limit")
        pages.append(f"[Page {number}]\n{body}")
    if len(pages) != count:
        raise IncompleteText("missing PDF pages")
    text = "\n\n".join(pages)
    if EDIT_LEGEND.search(text) and "[added]" not in text and "[deleted]" not in text:
        raise IncompleteText("edit legend without recoverable marks")
    return text


def _page_text(layout, number):
    """Read the single-column state drafts, including edits within a line."""
    from pdfminer.layout import LTChar, LTLine, LTRect

    chars, spaces, rules = [], [], []
    for obj in layout:
        if isinstance(obj, LTChar) and obj.upright:
            (spaces if obj.get_text().isspace() else chars).append(obj)
        elif isinstance(obj, (LTLine, LTRect)) and obj.width > 0 and obj.height <= 1.5:
            rules.append(obj)
        else:
            # A scan with a selectable header or an embedded image is still
            # incomplete. Reject tables/figures whose rule semantics are unknown.
            raise IncompleteText(f"page {number} contains an image or unsupported drawing")
    if len(chars) > MAX_CHARS or len(rules) > 500:
        raise IncompleteText(f"page {number} is too complex")

    lines = []
    for char in sorted(chars, key=lambda c: -c.y0):
        if not lines or lines[-1][0].y0 - char.y0 > 3:
            lines.append([])
        lines[-1].append(char)

    used = set()
    result = []
    for line in lines:
        line.sort(key=lambda c: c.x0)
        # A thin filled rectangle (or a stroked line) through the middle
        # deletes text. One near the bottom adds it. Match glyph centers in
        # x so a single changed word doesn't mark its unchanged neighbors.
        nearby = [(i, (r.y0 + r.y1) / 2, r) for i, r in enumerate(rules)
                  if line[0].y0 - 5 <= r.y1 and r.y0 <= max(c.y1 for c in line)]
        pieces, previous, active = [], None, ""
        for char in line:
            center = (char.x0 + char.x1) / 2
            marks = set()
            for i, y, rule in nearby:
                if rule.x0 <= center <= rule.x1:
                    kind = _mark(y, char)
                    if not kind:
                        raise IncompleteText(f"page {number} has an ambiguous edit mark")
                    marks.add(kind)
                    used.add(i)
            # Struck wording is removed whatever else marks it: SB 2 strikes "(b)" inside an added line.
            mark = "deleted" if "deleted" in marks else next(iter(marks), "")
            if active and active != mark:
                pieces.append(f"[/{active}]")
            if previous and char.x0 - previous.x1 > 0.2 * char.size:
                pieces.append(" ")
            if mark and active != mark:
                pieces.append(f"[{mark}]")
            pieces.append(char.get_text())
            active, previous = mark, char
        if active:
            pieces.append(f"[/{active}]")
        result.append("".join(pieces))
    # A rule under a lone space marks no wording: HB 1030 underlines the gap between two added words.
    used.update(i for i, rule in enumerate(rules) if any(
        rule.x0 <= (space.x0 + space.x1) / 2 <= rule.x1 and space.height > 0 and _mark((rule.y0 + rule.y1) / 2, space)
        for space in spaces))
    if len(used) != len(rules):
        raise IncompleteText(f"page {number} has unmatched edit marks")
    text = "\n".join(result)
    _check_page(text, number)
    return text


def _mark(y, char):
    """What a rule at height y does to a glyph: "added" near its baseline, "deleted" through its middle, else ""."""
    height = (y - char.y0) / char.height
    return "added" if -0.15 <= height <= 0.21 else "deleted" if 0.32 <= height <= 0.68 else ""
