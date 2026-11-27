#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
כלי עזר למחקר (נגישות דרך הפרוקסי של הסביבה). שימוש:

  python3 research/tools/kt.py fetch URL [--grep REGEX] [-C 300] [--head 4000] [--all]
      מוריד עמוד/‏PDF, מנקה לטקסט, שומר ב-research/cache/ ומדפיס תחילת הטקסט (או הקשר סביב --grep).
  python3 research/tools/kt.py wiki "שם ערך" [--lang he|en] [--grep REGEX] [--wikitext]
      טקסט ערך ויקיפדיה (כולל רשימת מקורות כשמבקשים --wikitext).
  python3 research/tools/kt.py wsearch "שאילתה" [--lang he]
      חיפוש בוויקיפדיה (כותרות + קטעים).
  python3 research/tools/kt.py odata ENTITY [--filter F] [--select a,b] [--top N] [--skip N] [--orderby X]
      שאילתת OData על ParliamentInfo.svc של הכנסת. דוגמה:
      odata KNS_Bill --filter "substringof('שירות ביטחון',Name)" --select BillID,KnessetNum,Name,StatusID --top 20
  python3 research/tools/kt.py votes --text "חוק שירות ביטחון" [--from 2014-03-01 --to 2014-03-31]
      רשימת הצבעות (מ-Votes.svc; הכנסת ה-16 ואילך, 2003+) לפי תיאור סעיף.
  python3 research/tools/kt.py tally VOTE_ID
      פילוח הצבעה לפי סיעות (בעד/נגד/נמנע/לא הצביע) + שמות חריגים.
  python3 research/tools/kt.py factions KNESSET_NUM
      סיעות שנבחרו לכנסת (KNS_Faction) לפי מספר כנסת.

הערות: אתרי בית המשפט העליון, nevo, main.knesset.gov.il ו-fs.knesset.gov.il חוסמים גישה אוטומטית
(אל תנסו לעקוף חסימות). ה-OData של הכנסת פתוח. ויקיפדיה דורשת User-Agent מזהה (מוגדר כאן).
"""
import argparse, hashlib, json, os, re, subprocess, sys, time, urllib.parse
import requests
from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "cache")
os.makedirs(CACHE, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (compatible; HebrewResearchBot/1.0; academic reading project)",
      "Accept-Language": "he,en;q=0.8"}
ODATA = "https://knesset.gov.il/Odata/ParliamentInfo.svc/"
VODATA = "https://knesset.gov.il/Odata/Votes.svc/"


def get(url, params=None, tries=3, **kw):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=60, **kw)
            if r.status_code == 429:
                time.sleep(4 * (i + 1)); continue
            return r
        except requests.RequestException as e:
            last = e; time.sleep(2 * (i + 1))
    raise SystemExit(f"נכשל: {url}: {last}")


def html_to_text(raw: bytes, encoding=None) -> str:
    soup = BeautifulSoup(raw, "lxml")
    for t in soup(["script", "style", "noscript", "nav", "footer", "header", "form", "aside", "svg", "iframe"]):
        t.decompose()
    text = soup.get_text("\n")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def save_cache(url, text, note=""):
    h = hashlib.sha1(url.encode()).hexdigest()[:12]
    path = os.path.join(CACHE, f"{h}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"URL: {url}\nRETRIEVED: {time.strftime('%Y-%m-%d')}\n{note}\n\n{text}")
    return path


def show(text, a):
    if a.grep:
        rx = re.compile(a.grep)
        hits = [m.start() for m in rx.finditer(text)]
        if not hits:
            print("(אין התאמות ל-grep)"); return
        last = -10**9
        for pos in hits[: a.maxhits]:
            if pos - last < a.C: continue
            last = pos
            s, e = max(0, pos - a.C), min(len(text), pos + a.C)
            print("…" + text[s:e].replace("\n", " ") + "…\n----")
    elif a.all:
        print(text)
    else:
        print(text[: a.head])
        if len(text) > a.head:
            print(f"\n[... נחתך; סה״כ {len(text)} תווים. השתמשו ב---all או ב---grep]")


def cmd_fetch(a):
    r = get(a.url)
    ct = r.headers.get("content-type", "")
    if r.status_code >= 400:
        print(f"HTTP {r.status_code} עבור {a.url}"); return
    if "pdf" in ct or a.url.lower().endswith(".pdf"):
        tmp = os.path.join(CACHE, "_tmp.pdf"); open(tmp, "wb").write(r.content)
        text = subprocess.run(["pdftotext", "-layout", tmp, "-"], capture_output=True, text=True).stdout
    else:
        text = html_to_text(r.content)
    p = save_cache(a.url, text, f"HTTP {r.status_code} {ct}")
    print(f"[נשמר: {p} | {len(text)} תווים | HTTP {r.status_code}]")
    show(text, a)


def wiki_api(lang, **params):
    params.update(format="json")
    return get(f"https://{lang}.wikipedia.org/w/api.php", params=params).json()


def cmd_wiki(a):
    if a.wikitext:
        d = wiki_api(a.lang, action="query", prop="revisions", rvprop="content", rvslots="main", titles=a.title, redirects=1)
        pg = next(iter(d["query"]["pages"].values()))
        text = pg["revisions"][0]["slots"]["main"]["*"] if "revisions" in pg else "(לא נמצא)"
    else:
        d = wiki_api(a.lang, action="query", prop="extracts", explaintext=1, exsectionformat="wiki", titles=a.title, redirects=1)
        pg = next(iter(d["query"]["pages"].values()))
        text = pg.get("extract", "(לא נמצא)")
    p = save_cache(f"wiki:{a.lang}:{a.title}:{a.wikitext}", text)
    print(f"[נשמר: {p} | {len(text)} תווים]")
    show(text, a)


def cmd_wsearch(a):
    d = wiki_api(a.lang, action="query", list="search", srsearch=a.query, srlimit=a.limit)
    for h in d["query"]["search"]:
        sn = re.sub(r"<[^>]+>", "", h["snippet"])
        print(f"- {h['title']} :: {sn}")


def cmd_odata(a):
    params = {"$format": "json", "$top": a.top}
    if a.filter: params["$filter"] = a.filter
    if a.select: params["$select"] = a.select
    if a.skip: params["$skip"] = a.skip
    if a.orderby: params["$orderby"] = a.orderby
    r = get(ODATA + a.entity, params=params)
    try:
        d = r.json()
    except Exception:
        print(r.status_code, r.text[:500]); return
    for row in d.get("value", []):
        print(json.dumps(row, ensure_ascii=False))
    if "odata.error" in d: print(d)


def cmd_votes(a):
    flt = []
    if a.text: flt.append(f"substringof('{a.text}',sess_item_dscr)")
    if a.itemtext: flt.append(f"substringof('{a.itemtext}',vote_item_dscr)")
    if a.frm: flt.append(f"vote_date ge datetime'{a.frm}T00:00:00'")
    if a.to: flt.append(f"vote_date le datetime'{a.to}T23:59:59'")
    params = {"$format": "json", "$top": a.top, "$orderby": "vote_date asc"}
    if flt: params["$filter"] = " and ".join(flt)
    d = get(VODATA + "View_vote_rslts_hdr_Approved", params=params).json()
    for v in d.get("value", []):
        print(f"vote_id={v['vote_id']} | {v['vote_date'][:10]} {v['vote_time']} | כנסת {v['knesset_num']} | "
              f"{v['sess_item_dscr'][:90]} | {v.get('vote_item_dscr')} | בעד {v['total_for']} נגד {v['total_against']} נמנעו {v['total_abstain']} | "
              f"{'התקבל' if v['is_accepted'] else 'לא התקבל'}")


def cmd_tally(a):
    rows, skip = [], 0
    while True:
        d = get(VODATA + "vote_rslts_kmmbr_shadow", params={"$format": "json", "$filter": f"vote_id eq {a.vote_id}", "$top": 120, "$skip": skip}).json()
        v = d.get("value", [])
        rows += v
        if len(v) < 120: break
        skip += 120
    names = {0: "בוטל", 1: "בעד", 2: "נגד", 3: "נמנע", 4: "לא הצביע"}
    by = {}
    for r in rows:
        by.setdefault(r["faction_name"], {}).setdefault(names.get(r["vote_result"], str(r["vote_result"])), []).append(r["kmmbr_name"])
    h = get(VODATA + "View_vote_rslts_hdr_Approved", params={"$format": "json", "$filter": f"vote_id eq {a.vote_id}"}).json()["value"]
    if h:
        v = h[0]; print(f"הצבעה {a.vote_id}: {v['sess_item_dscr']} | {v.get('vote_item_dscr')} | {v['vote_date'][:10]} | בעד {v['total_for']} נגד {v['total_against']} נמנעו {v['total_abstain']}")
    for f, dd in sorted(by.items()):
        cnt = {k: len(x) for k, x in dd.items()}
        print(f"- {f}: " + ", ".join(f"{k} {n}" for k, n in cnt.items()))
        if a.names:
            for k, x in dd.items(): print(f"    {k}: {', '.join(x)}")


def cmd_factions(a):
    params = {"$format": "json", "$filter": f"KnessetNum eq {a.num}", "$top": 100}
    d = get(ODATA + "KNS_Faction", params=params).json()
    for r in d.get("value", []):
        print(json.dumps({k: r[k] for k in ("FactionID", "Name", "KnessetNum", "StartDate", "FinishDate", "IsCurrent") if k in r}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    def common(sp):
        sp.add_argument("--grep"); sp.add_argument("-C", type=int, default=300); sp.add_argument("--head", type=int, default=4000)
        sp.add_argument("--all", action="store_true"); sp.add_argument("--maxhits", type=int, default=12)
    s = sub.add_parser("fetch"); s.add_argument("url"); common(s); s.set_defaults(f=cmd_fetch)
    s = sub.add_parser("wiki"); s.add_argument("title"); s.add_argument("--lang", default="he"); s.add_argument("--wikitext", action="store_true"); common(s); s.set_defaults(f=cmd_wiki)
    s = sub.add_parser("wsearch"); s.add_argument("query"); s.add_argument("--lang", default="he"); s.add_argument("--limit", type=int, default=10); s.set_defaults(f=cmd_wsearch)
    s = sub.add_parser("odata"); s.add_argument("entity"); s.add_argument("--filter"); s.add_argument("--select"); s.add_argument("--top", type=int, default=10); s.add_argument("--skip", type=int); s.add_argument("--orderby"); s.set_defaults(f=cmd_odata)
    s = sub.add_parser("votes"); s.add_argument("--text"); s.add_argument("--itemtext"); s.add_argument("--from", dest="frm"); s.add_argument("--to"); s.add_argument("--top", type=int, default=30); s.set_defaults(f=cmd_votes)
    s = sub.add_parser("tally"); s.add_argument("vote_id", type=int); s.add_argument("--names", action="store_true"); s.set_defaults(f=cmd_tally)
    s = sub.add_parser("factions"); s.add_argument("num", type=int); s.set_defaults(f=cmd_factions)
    a = p.parse_args(); a.f(a)
