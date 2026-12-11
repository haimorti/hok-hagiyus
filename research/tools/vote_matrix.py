#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""פילוח הצבעה לפי סיעות עם דפדוף מלא (השרת מגביל ל-100 לעמוד). שימוש:
  python3 research/tools/vote_matrix.py VOTE_ID [VOTE_ID ...] [--json]
"""
import sys, json, requests, collections
V = "https://knesset.gov.il/Odata/Votes.svc/"
UA = {"User-Agent": "Mozilla/5.0 (compatible; HebrewResearchBot/1.0; academic reading project)"}
NAMES = {0: "בוטל", 1: "בעד", 2: "נגד", 3: "נמנע", 4: "לא הצביע"}

def get(ent, flt):
    out, skip = [], 0
    while True:
        r = requests.get(V + ent, params={"$format": "json", "$filter": flt, "$top": 100, "$skip": skip}, headers=UA, timeout=40)
        r.raise_for_status()
        v = r.json().get("value", [])
        if not v: break
        out += v; skip += len(v)
        if len(v) < 100: break
    return out

def tally(vid):
    h = get("View_vote_rslts_hdr_Approved", f"vote_id eq {vid}")
    rows = get("vote_rslts_kmmbr_shadow", f"vote_id eq {vid}")
    by = collections.OrderedDict()
    for r in rows:
        by.setdefault(r["faction_name"], collections.Counter())[NAMES.get(r["vote_result"], "?")] += 1
    return (h[0] if h else {}), by, rows

if __name__ == "__main__":
    ids = [a for a in sys.argv[1:] if a.isdigit()]
    for vid in ids:
        h, by, rows = tally(vid)
        print(f"## {vid}: {h.get('sess_item_dscr','')[:80]} | {h.get('vote_item_dscr')} | {h.get('vote_date','')[:10]} | "
              f"בעד {h.get('total_for')} נגד {h.get('total_against')} נמנעו {h.get('total_abstain')} | rows={len(rows)}")
        for f, c in sorted(by.items()):
            print(f"- {f}: " + ", ".join(f"{k} {n}" for k, n in c.items()))
