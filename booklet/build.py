#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
בונה את חוברת הלימוד (PDF + HTML) מקבצי Markdown.

שימוש:
    python3 booklet/build.py                # בונה את כל החוברת לפי manifest.txt
    python3 booklet/build.py --only chapters/03-xxx.md   # בונה קובץ בודד (לבדיקה)
    python3 booklet/build.py --html-only    # ללא PDF

מוסכמות כתיבה (ראו booklet/STYLE_GUIDE.md):
  * ^[טקסט הערת שוליים]      -> הערת שוליים אוטומטית בתחתית העמוד
  * ::: summary ... :::      -> תיבה מסוגננת (summary / box / fact / caution / landscape / nobreak)
  * שורת כיתוב לטבלה:  "טבלה 3.1: ..." + שורה הבאה "{: .tcap}"
  * רצפי אותיות לטיניות עוטפים אוטומטית ב-LTR כדי לא להתהפך בתוך משפט עברי.
"""
import argparse
import datetime
import html
import pathlib
import re
import sys

import markdown

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT.parent / "output"
MANIFEST = "manifest.txt"

FN_OPEN, FN_CLOSE = "\uE000", "\uE001"
BIB: list = []  # (כותרת פרק, markdown של רשימת מקורות)
BIB_RE = re.compile(r"(?ms)^:::[ \t]*bib[ \t]*\n(.*?)^:::[ \t]*$")


# ------------------------------------------------------------------ helpers
def md_inline(text: str) -> str:
    out = markdown.markdown(text.strip(), extensions=["tables"])
    out = re.sub(r"^<p>(.*)</p>$", r"\1", out.strip(), flags=re.S)
    return out


def extract_footnotes(text: str, store: list) -> str:
    """מחליף ^[...] (עם סוגריים מרובעים מקוננים) בסימון זמני."""
    res, i, n = [], 0, len(text)
    while i < n:
        if text.startswith("^[", i) and (i == 0 or text[i - 1] != "\\"):
            depth, j = 1, i + 2
            while j < n and depth:
                c = text[j]
                if c == "\\" and j + 1 < n:
                    j += 2
                    continue
                if c == "[":
                    depth += 1
                elif c == "]":
                    depth -= 1
                j += 1
            if depth:  # לא נסגר
                res.append(text[i])
                i += 1
                continue
            store.append(text[i + 2 : j - 1])
            res.append(f"{FN_OPEN}{len(store) - 1}{FN_CLOSE}")
            i = j
        else:
            res.append(text[i])
            i += 1
    return "".join(res)


def fence_divs(text: str) -> str:
    """::: class ... ::: -> <div class="class" markdown="1">"""
    out, stack = [], []
    for line in text.split("\n"):
        m = re.match(r"^:::\s*([A-Za-z0-9_\- ]+?)\s*$", line)
        if m:
            cls = m.group(1)
            out.append("")
            out.append(f'<div class="{cls}" markdown="1">')
            out.append("")
            stack.append(cls)
        elif line.strip() == ":::" and stack:
            stack.pop()
            out.append("")
            out.append("</div>")
            out.append("")
        else:
            out.append(line)
    return "\n".join(out)


LATIN_RE = re.compile(
    r"(?<![A-Za-z0-9֐-׿])"
    r"[A-Za-z][A-Za-z0-9’'’\-./&+]*"
    r"(?: [A-Za-z0-9][A-Za-z0-9’'’\-./&+]*)*"
)


def wrap_latin(html_text: str) -> str:
    """לא עושה דבר: אלגוריתם ה-bidi של יוניקוד (Pango) כבר שומר על רצפים לטיניים ומספרים כ-LTR.
    בדיקה (WeasyPrint 62): עטיפה ב-span עם dir=ltr גרמה להיפוך סדר ולחפיפת טקסט, ולכן בוטלה."""
    return html_text
    parts = re.split(r"(<[^>]+>)", html_text)
    skip = 0
    for k, part in enumerate([]):
        if part.startswith("<"):
            tag = re.match(r"</?\s*([a-zA-Z0-9]+)", part)
            if tag:
                name = tag.group(1).lower()
                if name in ("style", "script"):
                    skip += -1 if part.startswith("</") else 1
            continue
        if skip > 0 or not part.strip():
            continue

        def repl(m):
            s = m.group(0)
            trail = ""
            while s and s[-1] in ".-/&'’+":
                trail = s[-1] + trail
                s = s[:-1]
            if not s:
                return m.group(0)
            return f'<span class="ltr" dir="ltr">{s}</span>{trail}'

        parts[k] = LATIN_RE.sub(repl, part)
    return "".join(parts)


def protect_latin_hyphens(html_text: str) -> str:
    """מונע שבירת שורה אחרי מקף בתוך מילה לטינית (למשל full-time) בתוך טקסט עברי:
    שבירה כזו מעבירה את המקף לצד הלא נכון של השורה (בעיית bidi). משתמשים ב-WORD JOINER (U+2060)."""
    parts = re.split(r"(<[^>]+>)", html_text)
    for k, part in enumerate(parts):
        if part.startswith("<"):
            continue
        part = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", "\u2060-\u2060", part)
        # מרכאות סביב ציטוט לטיני בתוך טקסט עברי: LRM מצמיד אותן לרצף הלטיני (אחרת הפותחת מוצגת בצד הלא נכון)
        part = re.sub(r'(?<![A-Za-z])"(?=[A-Za-z])', '\u200e"', part)
        part = re.sub(r'(?<=[A-Za-z.,;?!])"(?![A-Za-z])', '"\u200e', part)
        parts[k] = part
    return "".join(parts)


def render_md(text: str) -> str:
    notes: list[str] = []
    text = extract_footnotes(text, notes)
    text = fence_divs(text)
    body = markdown.markdown(
        text,
        extensions=["tables", "attr_list", "md_in_html", "sane_lists"],
        output_format="html5",
    )
    # החזרת הערות שוליים
    def fn_repl(m):
        idx = int(m.group(1))
        return f'<span class="fn">{md_inline(notes[idx])}</span>'

    body = re.sub(f"{FN_OPEN}(\\d+){FN_CLOSE}", fn_repl, body)
    # מחלקת CSS לטבלה: שורה "{: .small}" לאחר שורת רווח שאחרי הטבלה (attr_list אינו חל על טבלאות)
    body = re.sub(
        r"<table>((?:(?!</table>).)*)</table>\s*<p>\{: \.([\w-]+)\}</p>",
        lambda m: f'<table class="{m.group(2)}">{m.group(1)}</table>',
        body,
        flags=re.S,
    )
    # כיתובי טבלה: פסקה עם class tcap שאחריה טבלה -> נשארת כמות שהיא
    body = wrap_latin(body)
    body = protect_latin_hyphens(body)
    return body


def add_heading_ids(body: str, prefix: str, toc: list) -> str:
    counters = {"h1": 0, "h2": 0}

    def repl(m):
        tag, attrs, inner = m.group(1), m.group(2) or "", m.group(3)
        counters[tag] += 1
        if tag == "h1":
            counters["h2"] = 0
            hid = f"{prefix}"
        else:
            hid = f"{prefix}-s{counters['h2'] if tag == 'h2' else 0}"
        title = re.sub(r"<[^>]+>", "", inner)
        title = re.sub(r"\s+", " ", title).strip()
        toc.append((tag, hid, title, inner))
        return f'<{tag} id="{hid}"{attrs}>{inner}</{tag}>'

    return re.sub(r"<(h1|h2)([^>]*)>(.*?)</\1>", repl, body, flags=re.S)


def cover_html(title, subtitle, edition):
    return f"""
<section class="cover">
  <div class="frame"></div><div class="frame2"></div>
  <div class="inner">
    <div class="kicker">חוברת לימוד · מחקר היסטורי, פוליטי ומשפטי</div>
    <h1 class="title">{title}</h1>
    <div class="rule"></div>
    <div class="subtitle">{subtitle}</div>
    <div class="desc">ניסיונות ההסדרה, המשא ומתן הפוליטי,<br/>עבודת הוועדות ופסיקת בית המשפט העליון<br/>מראשית המדינה ועד היום</div>
  </div>
  <div class="foot">{edition}</div>
</section>"""


def build(only=None, html_only=False):
    manifest = [
        ln.strip()
        for ln in (ROOT / MANIFEST).read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    title = "חוק הגיוס"
    subtitle = "בין הכנסת לבג״ץ"
    edition = "נובמבר 2026 · מהדורת מחקר"
    for ln in manifest:
        if ln.startswith("TITLE "):
            title = ln[6:].strip()
        elif ln.startswith("SUBTITLE "):
            subtitle = ln[9:].strip()
        elif ln.startswith("EDITION "):
            edition = ln[8:].strip()

    toc: list = []
    sections: list[str] = []
    toc_marker = "@@TOC@@"
    part_n = 0
    chap_n = 0
    for ln in manifest:
        if ln.startswith(("TITLE ", "SUBTITLE ", "EDITION ")):
            continue
        if ln == "COVER":
            sections.append(cover_html(title, subtitle, edition))
        elif ln == "TOC":
            sections.append(toc_marker)
        elif ln == "BIBLIOGRAPHY":
            chap_n += 1
            if only:
                continue
            md_parts = ["# ביבליוגרפיה מלאה", "", "המקורות מסודרים לפי פרקים. פרטי המקור המלאים (תאריך, עמוד או סעיף) מופיעים בהערות השוליים בכל פרק; כתובות האתרים נועדו לאיתור בלבד ואינן נדרשות להבנת הטקסט.", ""]
            for ctitle2, lst in BIB:
                md_parts += [f"## {ctitle2}", "", lst, ""]
            body = render_md("\n".join(md_parts))
            body = add_heading_ids(body, f"c{chap_n}", toc)
            sections.append(f'<section class="chapter bibl">{body}</section>')
        elif ln.startswith("PART "):
            part_n += 1
            t, _, d = ln[5:].partition("|")
            pid = f"part{part_n}"
            toc.append(("part", pid, t.strip(), t.strip()))
            sections.append(
                f'<section class="part" id="{pid}"><div class="rule"></div><h1>{wrap_latin(html.escape(t.strip()))}</h1>'
                f'<div class="pdesc">{wrap_latin(html.escape(d.strip()))}</div></section>'
            )
        elif ln.startswith("FILE "):
            rel = ln[5:].strip()
            if only and rel != only:
                continue
            path = ROOT / rel
            if not path.exists():
                print(f"[אזהרה] חסר קובץ {rel}", file=sys.stderr)
                continue
            chap_n += 1
            raw = path.read_text(encoding="utf-8")
            raw = re.sub(r"(?m)^@@include\s+(\S+)\s*$", lambda mm: (ROOT / mm.group(1)).read_text(encoding="utf-8") if (ROOT / mm.group(1)).exists() else f"[חסר קובץ {mm.group(1)}]", raw)
            m1 = re.search(r"(?m)^#\s+(.+)$", raw)
            ctitle = m1.group(1).strip() if m1 else rel
            for bm in BIB_RE.finditer(raw):
                BIB.append((ctitle, bm.group(1).strip()))
            raw = BIB_RE.sub("", raw)
            body = render_md(raw)
            body = add_heading_ids(body, f"c{chap_n}", toc)
            sections.append(f'<section class="chapter">{body}</section>')

    # תוכן עניינים
    items = []
    for kind, hid, ttl, inner in toc:
        if kind == "part":
            items.append(f'<li class="l1 part"><a href="#{hid}">{wrap_latin(html.escape(ttl))}</a></li>')
        elif kind == "h1":
            items.append(f'<li class="l1"><a href="#{hid}">{wrap_latin(html.escape(ttl))}</a></li>')
        else:
            items.append(f'<li class="l2"><a href="#{hid}">{wrap_latin(html.escape(ttl))}</a></li>')
    toc_html = '<nav class="toc"><h1 class="unnumbered">תוכן עניינים</h1><ul>' + "".join(items) + "</ul></nav>"
    full = "\n".join(sections).replace(toc_marker, toc_html if not only else "")

    doc = f"""<!doctype html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"/>
<title>{html.escape(title)} — {html.escape(subtitle)}</title>
<link rel="stylesheet" href="style.css"/></head>
<body>{full}</body></html>"""

    OUT.mkdir(exist_ok=True)
    stem = "haredi-draft-booklet" if not only else "partial-" + pathlib.Path(only).stem
    if MANIFEST != "manifest.txt" and not only:
        stem = "test-" + pathlib.Path(MANIFEST).stem
    html_path = ROOT / f"_{stem}.html"
    html_path.write_text(doc, encoding="utf-8")
    print("HTML:", html_path)
    if html_only:
        return
    from weasyprint import HTML

    pdf_path = OUT / f"{stem}.pdf"
    HTML(filename=str(html_path), base_url=str(ROOT)).write_pdf(str(pdf_path))
    print("PDF:", pdf_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--html-only", action="store_true")
    ap.add_argument("--manifest", default="manifest.txt")
    a = ap.parse_args()
    MANIFEST = a.manifest
    build(a.only, a.html_only)
