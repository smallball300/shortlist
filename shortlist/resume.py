"""The user's resume as data, built into a Harvard-style .docx. Stdlib only.

Font, body size and page cap come from the `resume` setting in the profile.
Margins and the line math are layout constants.

Setup copies the user's existing resume into resume.json once. Tailoring copies
that file and fine-tunes it; `check` makes sure the tailored copy kept the base
resume's structure. `build` writes the .docx, which Google Drive converts to a
Google Doc on upload.

resume.json:
{
  "name": "First Last",
  "contact": ["City, ST", "name@example.com", "linkedin.com/in/handle"],
  "headline": "",                       optional line under the contact block
  "sections": [
    {"title": "EXPERIENCE", "entries": [
      {"org": "Company", "location": "City, ST", "title": "Job title",
       "title_options": ["Other true titles"], "dates": "Mar 2021 - Aug 2025",
       "bullets": ["..."]}]},
    {"title": "EDUCATION", "entries": [
      {"org": "School", "location": "City, ST", "title": "B.S. Subject", "dates": "2019", "bullets": []}]},
    {"title": "SKILLS", "lines": ["Tools: ...", "Certifications: ..."]}
  ]
}
"""

from __future__ import annotations

import json
import math
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

FONT = "Times New Roman"
BODY_HALF_PTS = 20          # 10pt
NAME_HALF_PTS = 22          # 11pt
MARGIN_TWIPS = 720          # 0.5 inch
TEXT_WIDTH_TWIPS = 12240 - 2 * MARGIN_TWIPS
CHARS_PER_BULLET_LINE = 150
LINES_PER_PAGE = 64

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
HYPERLINK_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""

PACKAGE_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

def styles_xml(font: str = FONT, body_half_pts: int = BODY_HALF_PTS) -> str:
    f = escape(font, {'"': "&quot;"})
    return (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {W_NS}>'
        f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{f}" w:hAnsi="{f}" w:eastAsia="{f}" w:cs="{f}"/>'
        f'<w:sz w:val="{body_half_pts}"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
        '</w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>'
    )


STYLES = styles_xml()


def _half_pts(style: dict | None) -> tuple[int, int]:
    """(body, name) sizes in half points. The name is one point bigger than the body."""
    body = int(round(float((style or {}).get("body_pt", BODY_HALF_PTS / 2)) * 2))
    return body, body + 2


class Doc:
    """Collects paragraphs and hyperlink relationships."""

    def __init__(self):
        self.body: list[str] = []
        self.links: list[str] = []

    def link_id(self, url: str) -> str:
        self.links.append(url)
        return f"rId{len(self.links) + 1}"  # rId1 is the styles part


def _run(text: str, bold=False, italic=False, underline=False, size=None, color=None) -> str:
    props = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + \
            ('<w:u w:val="single"/>' if underline else "") + \
            (f'<w:color w:val="{color}"/>' if color else "") + \
            (f'<w:sz w:val="{size}"/>' if size else "")
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    parts = text.split("\t")
    inner = "<w:tab/>".join(f'<w:t xml:space="preserve">{escape(p)}</w:t>' for p in parts)
    return f"<w:r>{rpr}{inner}</w:r>"


def _para(runs: str, align=None, before=0, after=0, keep_next=False, tabs=None, ind=None) -> str:
    ppr = ""
    if keep_next:
        ppr += "<w:keepNext/>"
    if tabs:
        ppr += "<w:tabs>" + "".join(f'<w:tab w:val="{k}" w:pos="{p}"/>' for k, p in tabs) + "</w:tabs>"
    ppr += f'<w:spacing w:before="{before}" w:after="{after}"/>'
    if ind:
        ppr += f'<w:ind w:left="{ind[0]}" w:hanging="{ind[1]}"/>'
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    return f"<w:p><w:pPr>{ppr}</w:pPr>{runs}</w:p>"


def _contact_run(doc: Doc, item: str) -> str:
    url = None
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", item):
        url = "mailto:" + item
    elif re.match(r"(https?://)?(www\.)?[\w-]+\.[\w.-]+/\S*$", item) and "@" not in item:
        url = item if item.startswith("http") else "https://" + item
    if not url:
        return _run(item)
    rid = doc.link_id(url)
    return f'<w:hyperlink r:id="{rid}">{_run(item, underline=True, color="1155CC")}</w:hyperlink>'


def _left_right(left: str, right: str, bold=False, italic=False, before=0, keep_next=True) -> str:
    runs = _run(left, bold=bold, italic=italic) + (_run("\t" + right) if right else "")
    return _para(runs, before=before, keep_next=keep_next, tabs=[("right", TEXT_WIDTH_TWIPS)])


def _bullet(text: str, keep_next: bool) -> str:
    return _para(_run("●\t" + text), keep_next=keep_next, tabs=[("left", 720)], ind=(720, 360))


def to_document_xml(spec: dict, style: dict | None = None) -> tuple[str, list[str]]:
    doc = Doc()
    b = doc.body
    b.append(_para(_run(spec["name"], bold=True, size=_half_pts(style)[1]), align="center"))
    for item in spec.get("contact", []):
        b.append(_para(_contact_run(doc, item), align="center"))
    if spec.get("headline"):
        b.append(_para(_run(spec["headline"], bold=True), align="center", before=80))
    for section in spec.get("sections", []):
        b.append(_para(_run(section["title"].upper(), bold=True, underline=True), before=160, after=80, keep_next=True))
        for i, e in enumerate(section.get("entries", [])):
            b.append(_left_right(e.get("org", ""), e.get("location", ""), bold=True, before=160 if i else 0))
            if e.get("title") or e.get("dates"):
                b.append(_left_right(e.get("title", ""), e.get("dates", ""), italic=True))
            bullets = e.get("bullets", [])
            for j, text in enumerate(bullets):
                b.append(_bullet(text, keep_next=j < len(bullets) - 1))
        for line in section.get("lines", []):
            label, sep, rest = line.partition(": ")
            runs = (_run(label + sep, bold=True) + _run(rest)) if sep else _run(line)
            b.append(_para(runs))
    sect = (f'<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="{MARGIN_TWIPS}" w:right="{MARGIN_TWIPS}" '
            f'w:bottom="{MARGIN_TWIPS}" w:left="{MARGIN_TWIPS}" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>')
    xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W_NS}><w:body>'
           + "".join(b) + sect + "</w:body></w:document>")
    return xml, doc.links


def _doc_rels(links: list[str]) -> str:
    rels = ['<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>']
    for i, url in enumerate(links, start=2):
        rels.append(f'<Relationship Id="rId{i}" Type="{HYPERLINK_TYPE}" Target={quoteattr(url)} TargetMode="External"/>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(rels) + "</Relationships>")


def estimate_pages(spec: dict) -> float:
    lines = 1 + len(spec.get("contact", [])) + (2 if spec.get("headline") else 0)
    for section in spec.get("sections", []):
        lines += 2 + len(section.get("lines", []))
        for e in section.get("entries", []):
            lines += 3
            lines += sum(math.ceil(len(t) / CHARS_PER_BULLET_LINE) for t in e.get("bullets", []))
    return round(lines / LINES_PER_PAGE, 2)


def build(spec: dict, out: str | Path, style: dict | None = None) -> Path:
    """style is the profile's `resume` setting: font, body_pt, max_pages."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    xml, links = to_document_xml(spec, style)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", PACKAGE_RELS)
        z.writestr("word/_rels/document.xml.rels", _doc_rels(links))
        z.writestr("word/document.xml", xml)
        z.writestr("word/styles.xml", styles_xml((style or {}).get("font", FONT), _half_pts(style)[0]))
    return out


def text(spec: dict) -> str:
    """Plain text of the resume, for the gate."""
    out = [spec.get("headline", "")]
    for section in spec.get("sections", []):
        for e in section.get("entries", []):
            out.append(e.get("title", ""))
            out += e.get("bullets", [])
        out += section.get("lines", [])
    return "\n".join(x for x in out if x)


def xyz_gaps(spec: dict) -> list[str]:
    """Experience bullets with no measurable result, the Y in Google's XYZ format."""
    gaps = []
    for section in spec.get("sections", []):
        if section.get("title", "").upper() in {"EDUCATION", "SKILLS", "SKILLS & INTERESTS"}:
            continue
        for e in section.get("entries", []):
            gaps += [b for b in e.get("bullets", []) if not re.search(r"\d", b)]
    return gaps

def known_text(spec: dict) -> str:
    """Names and numbers the base resume already contains, so the gate accepts them."""
    out = [spec.get("name", "")] + spec.get("contact", [])
    for section in spec.get("sections", []):
        for e in section.get("entries", []):
            out += [e.get("org", ""), e.get("location", ""), e.get("dates", ""), e.get("title", "")]
            out += e.get("title_options", [])
        out += section.get("lines", [])
    return "\n".join(out)


def check_structure(base: dict, tailored: dict) -> list[str]:
    """Tailoring fine-tunes the base resume. It never adds a job or changes the record."""
    problems = []
    if tailored.get("name") != base.get("name"):
        problems.append("name changed")
    if tailored.get("contact") != base.get("contact"):
        problems.append("contact block changed")
    base_titles = [s["title"] for s in base.get("sections", [])]
    for s in tailored.get("sections", []):
        if s["title"] not in base_titles:
            problems.append(f"new section '{s['title']}'")
    base_entries = {(s["title"], e.get("org"), e.get("dates")): e
                    for s in base.get("sections", []) for e in s.get("entries", [])}
    order = list(base_entries)
    last = -1
    for s in tailored.get("sections", []):
        for e in s.get("entries", []):
            key = (s["title"], e.get("org"), e.get("dates"))
            if key not in base_entries:
                problems.append(f"'{e.get('org')}' ({e.get('dates')}) is not in the base resume, or its org or dates changed")
                continue
            if order.index(key) < last:
                problems.append(f"'{e.get('org')}' moved out of order")
            last = order.index(key)
            b = base_entries[key]
            if e.get("location") != b.get("location"):
                problems.append(f"location changed for '{e.get('org')}'")
            allowed = [b.get("title")] + b.get("title_options", [])
            if e.get("title") not in allowed:
                problems.append(f"title '{e.get('title')}' for '{e.get('org')}' is not the base title or one of its title_options")
    return problems


def load(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
