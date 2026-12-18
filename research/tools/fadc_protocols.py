#!/usr/bin/env python3
"""פרוטוקולי ועדת החוץ והביטחון (כנסת 25, CommitteeID 4190) מאתר הכנסת.

  python3 -I research/tools/fadc_protocols.py sessions 2025-05-01 2025-07-05 OUTDIR   # רשימת ישיבות (OData) → OUTDIR/fadc_sessions.json
  python3 -I research/tools/fadc_protocols.py docs OUTDIR        # מסמכי כל ישיבה → OUTDIR/fadc_docs.json
  python3 -I research/tools/fadc_protocols.py download OUTDIR    # מוריד פרוטוקולים (.doc = docx) ← OUTDIR/prot/<תאריך>_<מס׳>_<sid>.txt
  python3 -I research/tools/fadc_protocols.py speaker OUTDIR/prot DATE_NUM 'שם דובר' [מינימום-תווים] [regex]

חשוב:
- כתובת המסמך היא https://fs.knesset.gov.il/25/Committees/25_ptv_<מזהה-מסמך>.doc. מזהה המסמך שונה ממזהה הישיבה (sid)
  שבשם הקובץ. המיפוי sid → כתובת נמצא ב-fadc_docs.json (לפרק 14: research/sources/ch14/fadc_docs.json).
- OData (knesset.gov.il/Odata/ParliamentInfo.svc) עובד; Votes.svc חסום. השתמשו ב-User-Agent רגיל ובמקביליות נמוכה (3).
- בטקסט שחולץ: סימוני תפקיד << יור >>, << דובר >> שם (סיעה): << דובר >>, << אורח >>, << קריאה >>.
  לכן ייחוס ציטוט לדובר נעשה לפי התג האחרון לפני הציטוט (פונקציה speaker כאן), ולא לפי חיפוש חופשי.
- ישיבות חסויות אינן מתפרסמות.
"""
import json, os, re, sys, time, zipfile, html, concurrent.futures as cf
import requests
UA = {"User-Agent": "Mozilla/5.0 (compatible; HebrewResearchBot/1.0; academic reading project)"}
P = "https://knesset.gov.il/Odata/ParliamentInfo.svc/"

def odata(url, params):
    for i in range(8):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=90)
            if r.status_code == 200 and r.text.startswith("{"): return r.json()
        except Exception: pass
        time.sleep(4 * (i + 1))
    raise SystemExit("odata failed")

def sessions(frm, to, out):
    rows, skip = [], 0
    flt = f"CommitteeID eq 4190 and StartDate ge datetime'{frm}T00:00:00' and StartDate le datetime'{to}T23:59:59'"
    while True:
        v = odata(P + "KNS_CommitteeSession", {"$format": "json", "$top": 100, "$skip": skip, "$orderby": "StartDate asc", "$filter": flt})['value']
        rows += v
        if not v: break
        skip += 100
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(f"{out}/fadc_sessions.json", "w"), ensure_ascii=False)
    print(len(rows), "sessions")

def docs(out):
    sess = json.load(open(f"{out}/fadc_sessions.json"))
    def one(s):
        v = odata(P + "KNS_DocumentCommitteeSession", {"$format": "json", "$top": 30, "$filter": f"CommitteeSessionID eq {s['CommitteeSessionID']}"})['value']
        return {"sid": s['CommitteeSessionID'], "num": s['Number'], "date": s['StartDate'],
                "docs": [{"g": x.get('GroupTypeDesc'), "p": x.get('FilePath'), "a": x.get('ApplicationDesc')} for x in v]}
    with cf.ThreadPoolExecutor(3) as ex: res = list(ex.map(one, sess))
    json.dump(res, open(f"{out}/fadc_docs.json", "w"), ensure_ascii=False)
    print(len(res), "sessions with docs listed")

def d2t(path):
    x = zipfile.ZipFile(path).read('word/document.xml').decode('utf-8')
    x = re.sub(r'</w:p>', '\n', x); x = re.sub(r'<w:tab/>', '\t', x)
    return html.unescape(re.sub(r'<[^>]+>', '', x))

def download(out):
    os.makedirs(f"{out}/prot", exist_ok=True)
    todo = [(s['num'], s['date'][:10], s['sid'], d['p']) for s in json.load(open(f"{out}/fadc_docs.json"))
            for d in s['docs'] if d['g'] and 'פרוטוקול' in d['g'] and d['p']]
    def get(it):
        num, date, sid, url = it
        fn = f"{out}/prot/{date}_{num}_{sid}"
        if os.path.exists(fn + '.txt'): return it, True
        for i in range(6):
            try:
                r = requests.get(url, headers=UA, timeout=90)
                if r.status_code == 200 and r.content[:2] == b'PK':
                    open(fn + '.doc', 'wb').write(r.content)
                    open(fn + '.txt', 'w', encoding='utf-8').write(d2t(fn + '.doc'))
                    return it, True
            except Exception: pass
            time.sleep(4 * (i + 1))
        return it, False
    with cf.ThreadPoolExecutor(3) as ex:
        for it, ok in ex.map(get, todo): print(it[:3], ok, flush=True)

def stm(prot_dir, date_num, name):
    """כל הקטעים של דובר (לפי תג) בישיבה. date_num לדוגמה 2025-01-14_327"""
    import glob
    t = open(glob.glob(f"{prot_dir}/{date_num}_*.txt")[0], encoding='utf8').read()
    out = []
    for p in re.split(r'(?=<< (?:דובר|יור|דובר_המשך|קריאה|אורח) >> [^\n<]{2,70}?:)', t):
        m = re.match(r'<< (?:דובר|יור|דובר_המשך|אורח) >> ([^\n<]{2,70}?):', p)
        if m and name in m.group(1):
            out.append(re.sub(r'\s+', ' ', re.sub(r'<<[^>]*>>', '', p[m.end():])).strip())
    return out

if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'sessions': sessions(sys.argv[2], sys.argv[3], sys.argv[4])
    elif c == 'docs': docs(sys.argv[2])
    elif c == 'download': download(sys.argv[2])
    elif c == 'speaker':
        ml = int(sys.argv[5]) if len(sys.argv) > 5 else 300; kw = sys.argv[6] if len(sys.argv) > 6 else None
        for s in stm(sys.argv[2], sys.argv[3], sys.argv[4]):
            if len(s) >= ml and (not kw or re.search(kw, s)): print('##', len(s), s[:900], '\n')
