#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
מרכיב מקבצי research/data/*.json את החלקים המחושבים של החוברת:
  booklet/chapters/00b-timeline.md          — ציר זמן מאוחד
  booklet/chapters/17-appendices.md         — נספחים (פסקי דין, ועדות, חוקים, הצבעות, מילון)
  booklet/chapters/16a-comparative-tables.md — טבלאות להשוואה (נכללות בפרק ההשוואתי)

שימוש:  python3 research/tools/assemble.py [--check]
--check   רק בדיקת סכמה ודיווח בעיות.
"""
import glob, json, os, re, sys
from collections import defaultdict, OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "research", "data")
CH = os.path.join(ROOT, "booklet", "chapters")

TYPE_HE = {"law": "חוק", "bill": "הצעת חוק", "committee": "ועדה", "ruling": "פסק דין", "crisis": "משבר",
           "decision": "החלטה", "election": "בחירות", "other": "אחר"}
STATUS_HE = {"enacted": "נחקק", "failed": "לא עבר", "expired": "פקע", "invalidated": "נפסל בבג״ץ",
             "stalled": "נתקע", "replaced": "הוחלף"}
KIND_HE = {"law": "חוק", "government_bill": "הצעת חוק ממשלתית", "private_bill": "הצעת חוק פרטית", "amendment": "תיקון",
           "basic_law": "חוק יסוד", "government_decision": "החלטת ממשלה", "committee_outline": "מתווה ועדה",
           "administrative_policy": "מדיניות מנהלית"}
RTYPE_HE = {"primary_legislation_struck": "פסילת חקיקה ראשית", "administrative_arrangement_struck": "פסילת הסדר מנהלי",
            "lack_of_authority": "קביעת היעדר סמכות", "law_lapsed": "חוק שפקע", "bill_unfinished": "הצעה שלא הושלמה",
            "enforcement": "אכיפת הדין הקיים", "dismissed": "נדחתה", "other": "אחר"}
ROLE_HE = {"central": "מרכזי", "one_of_several": "אחד מכמה", "background": "רקע"}


def load():
    out = OrderedDict()
    for p in sorted(glob.glob(os.path.join(DATA, "*.json"))):
        try:
            out[os.path.basename(p)[:-5]] = json.load(open(p, encoding="utf-8"))
        except Exception as e:
            print(f"[שגיאה] {p}: {e}", file=sys.stderr)
    return out


def esc(s):
    if s is None: return ""
    s = str(s).replace("|", "\\|").replace("\n", " ").strip()
    return s


def cell(d, k, default=""):
    v = d.get(k)
    if v is None or v == "": return default
    if isinstance(v, list): return "; ".join(str(x) for x in v)
    if isinstance(v, dict): return "; ".join(f"{a}: {b}" for a, b in v.items())
    return str(v)


def fdate(s):
    """YYYY-MM-DD -> D.M.YYYY ; YYYY-MM -> M/YYYY ; YYYY -> YYYY"""
    if not s: return ""
    s = str(s)
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
    if m: return f"{int(m.group(3))}.{int(m.group(2))}.{m.group(1)}"
    m = re.match(r"^(\d{4})-(\d{2})$", s)
    if m: return f"{int(m.group(2))}/{m.group(1)}"
    return s


def table(headers, rows, cls=None, caption=None):
    lines = []
    if caption:
        lines += [caption, "{: .tcap}", ""]
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(["---"] * len(headers)) + "|")
    for r in rows:
        lines.append("| " + " | ".join(esc(c) for c in r) + " |")
    lines.append("")
    if cls:
        lines.append("")
    return "\n".join(lines)


def collect(data, key):
    items = []
    for ch, d in data.items():
        for it in d.get(key, []) or []:
            it = dict(it); it["_ch"] = ch
            items.append(it)
    return items


def dedupe(items, keyfn):
    seen, out = set(), []
    for it in items:
        k = keyfn(it)
        if k in seen: continue
        seen.add(k); out.append(it)
    return out


def sortdate(items, field):
    return sorted(items, key=lambda x: str(x.get(field) or "9999"))


# ----------------------------------------------------------------- timeline
def build_timeline(data):
    items = dedupe(sortdate(collect(data, "timeline"), "date"), lambda x: (str(x.get("date")), re.sub(r"\s+", "", str(x.get("title")))))
    md = ["# ציר זמן", "",
          "הטבלה הבאה ממפה בסדר כרונולוגי את הוועדות, החוקים והצעות החוק, ההחלטות, המשברים הפוליטיים, הבחירות ופסקי הדין המרכזיים. "
          "היא נבנתה מנתוני הפרקים; לפירוט, למקורות ולהסתייגויות — ראו את הפרק הרלוונטי.", "",
          "טבלה ציר.1: הציר הכרונולוגי המאוחד", "{: .tcap}", ""]
    md.append("| תאריך | סוג | אירוע | הערה |")
    md.append("|---|---|---|---|")
    for it in items:
        md.append(f"| {esc(fdate(it.get('date')))} | {esc(TYPE_HE.get(it.get('type'), it.get('type') or ''))} | {esc(it.get('title'))} | {esc(it.get('note'))} |")
    md.append("")
    return "\n".join(md)


# --------------------------------------------------------------- appendices
def build_appendices(data):
    out = ["# נספחים", "", "הנספחים נבנו מנתוני הפרקים ומרכזים את הרשימות הנדרשות לעיון מהיר. כל נתון מפורט, מקורו ומגבלותיו מופיעים בפרק הרלוונטי.", ""]

    # א. פסקי דין
    rul = dedupe(sortdate(collect(data, "rulings"), "date"), lambda x: (x.get("case_no"), x.get("date")))
    out += ["## נספח א׳: פסקי הדין המרכזיים", ""]
    rows = []
    for r in rul:
        rows.append([cell(r, "case_no"), cell(r, "name"), fdate(r.get("date")), RTYPE_HE.get(r.get("type"), cell(r, "type")),
                     cell(r, "panel"), cell(r, "remedy")])
    out.append(table(["הליך", "שמות הצדדים", "תאריך", "סוג ההכרעה", "הרכב", "סעד"], rows, caption="טבלה נ-א.1: פסקי הדין (מסודרים לפי תאריך)"))
    out.append("")
    out.append("#### תקציר הפגם/הנימוק המרכזי בכל פסק דין")
    out.append("")
    for r in rul:
        d = cell(r, "defect")
        if d:
            out.append(f"- **{esc(cell(r,'case_no'))} {esc(cell(r,'name'))} ({fdate(r.get('date'))}):** {esc(d)}")
    out.append("")

    # ב. ועדות
    com = dedupe(sortdate(collect(data, "committees"), "appointed_on"), lambda x: x.get("name"))
    out += ["## נספח ב׳: הוועדות והדוחות", ""]
    rows = [[cell(c, "name"), cell(c, "appointed_by"), fdate(c.get("appointed_on")), cell(c, "chair"), fdate(c.get("report_date")),
             cell(c, "main_recommendations"), cell(c, "implemented")] for c in com]
    out.append(table(["ועדה", "מינוי", "מועד", "יו״ר", "דוח", "עיקרי ההמלצות", "מה יושם"], rows, caption="טבלה נ-ב.1: הוועדות הציבוריות, הממשלתיות והפרלמנטריות"))

    # ג. חוקים
    bl = dedupe(sortdate(collect(data, "bills_and_laws"), "date"), lambda x: (x.get("name"), x.get("date")))
    out += ["## נספח ג׳: החוקים והצעות החוק", ""]
    rows = [[cell(b, "name"), KIND_HE.get(b.get("kind"), cell(b, "kind")), fdate(b.get("date")), cell(b, "knesset"),
             STATUS_HE.get(b.get("status"), cell(b, "status")), cell(b, "summary")] for b in bl]
    out.append(table(["שם", "סוג", "תאריך", "כנסת", "מצב", "תמצית"], rows, caption="טבלה נ-ג.1: חוקים, תיקונים, הצעות חוק, החלטות ומתווים"))

    # ד. הצבעות
    vt = dedupe(sortdate(collect(data, "votes"), "date"), lambda x: (x.get("date"), x.get("item"), x.get("stage")))
    out += ["## נספח ד׳: ההצבעות המשמעותיות", ""]
    rows = [[fdate(v.get("date")), cell(v, "knesset"), cell(v, "item"), cell(v, "stage"),
             f"{cell(v,'for','?')}–{cell(v,'against','?')}–{cell(v,'abstain','0')}", cell(v, "result"), cell(v, "faction_breakdown")] for v in vt]
    out.append(table(["תאריך", "כנסת", "נושא", "שלב", "בעד–נגד–נמנע", "תוצאה", "פילוח לפי סיעות / חריגים"], rows,
                     caption="טבלה נ-ד.1: הצבעות (בעד–נגד–נמנע)"))
    out.append("")

    # ה. מילון
    gl = {}
    for g in collect(data, "glossary"):
        t = (g.get("term") or "").strip()
        if t and t not in gl: gl[t] = g.get("definition") or ""
    out += ["## נספח ה׳: מילון מושגים פוליטיים ומשפטיים", ""]
    for t in sorted(gl):
        out.append(f"**{esc(t)}** — {esc(gl[t])}")
        out.append("")
    return "\n".join(out)


# ------------------------------------------------------- comparative tables
def build_comparative(data):
    out = ["<!-- נוצר אוטומטית ע״י research/tools/assemble.py — אל תערכו ידנית; ערכו את JSON או את assemble.py -->", ""]
    bl = dedupe(sortdate(collect(data, "bills_and_laws"), "date"), lambda x: (x.get("name"), x.get("date")))

    out += ["### טבלת החוקים והצעות החוק המרכזיות", ""]
    rows = [[fdate(b.get("date")), cell(b, "name"), KIND_HE.get(b.get("kind"), cell(b, "kind")), STATUS_HE.get(b.get("status"), cell(b, "status")),
             cell(b, "validity"), cell(b, "summary")] for b in bl]
    out.append(table(["תאריך", "שם", "סוג", "מצב", "תוקף", "תמצית"], rows, caption="טבלה 16.1: כל החוקים והצעות החוק המרכזיים"))

    out += ["::: landscape", "", "### השוואת מרכיבי ההסדרים", ""]
    hdr = ["הסדר", "אוכלוסיית יעד", "גיל גיוס / פטור", "תנאי דחייה", "יעדים / מכסות", "סנקציות פליליות", "סנקציות כלכליות", "תמריצים", "פיקוח"]
    rows = []
    for b in bl:
        if not any(b.get(k) for k in ("target_population", "targets", "quotas", "sanctions_criminal", "sanctions_economic")): continue
        rows.append([cell(b, "name") + " (" + fdate(b.get("date")) + ")", cell(b, "target_population"),
                     "; ".join(x for x in (cell(b, "service_age"), cell(b, "exemption_age")) if x),
                     cell(b, "deferral_conditions"), "; ".join(x for x in (cell(b, "targets"), cell(b, "quotas")) if x),
                     cell(b, "sanctions_criminal"), cell(b, "sanctions_economic"), cell(b, "incentives"), cell(b, "oversight")])
    out.append(table(hdr, rows, caption="טבלה 16.2: מרכיבי ההסדרים (נתון חסר = לא נמצא מקור או לא רלוונטי)"))
    out += [":::", ""]

    out += ["### יחסי הכוחות בכנסת", ""]
    comps = dedupe(sortdate(collect(data, "knesset_compositions"), "as_of"), lambda x: (x.get("as_of"), x.get("label")))
    rows = []
    for c in comps:
        co = c.get("coalition") or []
        op = c.get("opposition") or []
        ct = c.get("coalition_total") or (sum(int(x.get("seats", 0)) for x in co) if co else "")
        ot = c.get("opposition_total") or (sum(int(x.get("seats", 0)) for x in op) if op else "")
        rows.append([cell(c, "label"), cell(c, "knesset"), fdate(c.get("as_of")), cell(c, "pm"), cell(c, "defense_minister"), ct, ot,
                     "; ".join(f"{x.get('party')} {x.get('seats')}" for x in co)])
    out.append(table(["אירוע", "כנסת", "תאריך", "ראש ממשלה", "שר ביטחון", "קואליציה", "אופוזיציה", "סיעות הקואליציה"], rows,
                     caption="טבלה 16.3: הרכב הקואליציה והאופוזיציה בנקודות המפתח"))

    out += ["### משברים פוליטיים וחוק הגיוס", ""]
    cr = dedupe(sortdate(collect(data, "crises"), "date"), lambda x: (x.get("date"), x.get("title")))
    rows = [[fdate(c.get("date")), cell(c, "title"), ROLE_HE.get(c.get("draft_role"), cell(c, "draft_role")), cell(c, "basis"), cell(c, "outcome")] for c in cr]
    out.append(table(["תאריך", "משבר", "תפקיד חוק הגיוס", "ביסוס", "תוצאה"], rows, caption="טבלה 16.4: מיפוי המשברים הפוליטיים"))

    out += ["### נימוקי פסקי הדין", ""]
    rul = dedupe(sortdate(collect(data, "rulings"), "date"), lambda x: (x.get("case_no"), x.get("date")))
    rows = [[cell(r, "case_no") + " " + cell(r, "name"), fdate(r.get("date")), RTYPE_HE.get(r.get("type"), cell(r, "type")), cell(r, "defect"),
             cell(r, "grounds"), cell(r, "minority"), cell(r, "remedy")] for r in rul]
    out.append(table(["פסק דין", "תאריך", "סוג", "הפגם / הנימוק", "עילות", "דעת מיעוט", "סעד"], rows, caption="טבלה 16.5: השוואת הנימוקים המשפטיים"))

    out += ["### מפת הכישלונות", ""]
    fm = []
    for ch, d in data.items():
        for f in d.get("failure_map", []) or []:
            fm.append(f)
    mark = lambda v: "✔" if v else "–"
    rows = [[cell(f, "effort"), mark(f.get("political")), mark(f.get("legislative")), mark(f.get("implementation")), mark(f.get("legal")), cell(f, "documented_reason")] for f in fm]
    out.append(table(["ניסיון", "כשל פוליטי", "כשל חקיקתי", "כשל יישומי", "כשל משפטי", "הסיבה המתועדת"], rows, caption="טבלה 16.6: היכן נכשל כל ניסיון"))

    out += ["### עמדות המפלגות והגורמים לאורך השנים", ""]
    byactor = defaultdict(list)
    for p in collect(data, "party_positions"):
        byactor[p.get("actor")].append(p)
    for actor in sorted(byactor, key=lambda a: str(a)):
        out.append(f"#### {esc(actor)}")
        out.append("")
        for p in sorted(byactor[actor], key=lambda x: str(x.get("period"))):
            out.append(f"- **{esc(cell(p,'period'))}:** {esc(cell(p,'position'))}")
        out.append("")

    out += ["### נקודות מחלוקת חוזרות (כפי שזוהו בפרקים)", ""]
    seen = set()
    for ch, d in data.items():
        for x in d.get("recurring_disputes", []) or []:
            k = re.sub(r"\s+", "", str(x))
            if k in seen: continue
            seen.add(k); out.append(f"- {esc(x)}")
    out.append("")
    return "\n".join(out)


def check(data):
    issues = 0
    req = {"timeline": ["date", "type", "title"], "rulings": ["case_no", "name", "date"], "committees": ["name"],
           "bills_and_laws": ["name", "date", "status"], "votes": ["date", "item"], "crises": ["date", "title", "draft_role"],
           "knesset_compositions": ["knesset", "as_of", "coalition"], "party_positions": ["actor", "period", "position"]}
    for ch, d in data.items():
        for k, fields in req.items():
            for i, it in enumerate(d.get(k, []) or []):
                for f in fields:
                    if it.get(f) in (None, ""):
                        print(f"[{ch}] {k}[{i}] חסר '{f}'"); issues += 1
                if k == "bills_and_laws" and it.get("status") not in STATUS_HE:
                    print(f"[{ch}] bills_and_laws[{i}] status לא מוכר: {it.get('status')}"); issues += 1
                if k == "rulings" and it.get("type") not in RTYPE_HE:
                    print(f"[{ch}] rulings[{i}] type לא מוכר: {it.get('type')}"); issues += 1
                if k == "crises" and it.get("draft_role") not in ROLE_HE:
                    print(f"[{ch}] crises[{i}] draft_role לא מוכר: {it.get('draft_role')}"); issues += 1
                if k == "timeline" and it.get("type") not in TYPE_HE:
                    print(f"[{ch}] timeline[{i}] type לא מוכר: {it.get('type')}"); issues += 1
    print(f"נבדקו {len(data)} קבצים; {issues} בעיות.")
    return issues


if __name__ == "__main__":
    data = load()
    if "--check" in sys.argv:
        sys.exit(1 if check(data) else 0)
    open(os.path.join(CH, "00b-timeline.md"), "w", encoding="utf-8").write(build_timeline(data))
    open(os.path.join(CH, "17-appendices.md"), "w", encoding="utf-8").write(build_appendices(data))
    open(os.path.join(CH, "16a-comparative-tables.md"), "w", encoding="utf-8").write(build_comparative(data))
    print("נבנו: 00b-timeline.md, 17-appendices.md, 16a-comparative-tables.md מתוך", len(data), "קבצי נתונים")
