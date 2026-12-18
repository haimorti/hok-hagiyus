#!/usr/bin/env python3
"""בדיקת ציטוטים עבריים בפרק מול קבצי המקור.

שימוש (מתוך שורש המאגר, תמיד עם -I):
  python3 -I research/tools/qcheck.py booklet/chapters/14-....md 'research/sources/ch14/*.txt' 'research/sources/ch14/protocols/*.txt'

מה נבדק: כל ציטוט ״...״ (או "..." ASCII) באורך 10 אותיות ומעלה, מחוץ לבלוק ::: bib.
ההשוואה לפי נרמול (בלי רווחים, סימני bidi, מירכאות, גרשיים, מקפים, פיסוק). ציטוט עם … מפוצל לקטעים.
ציטוט שלא נמצא מודפס כ-NO. אסור להסיק מהצלחה שהייחוס לדובר נכון: את זה בודקים בנפרד
(ראו spk בקובץ fadc_protocols.py).
"""
import re, glob, sys

def norm(s):
    s = re.sub(r'[\u200e\u200f\u202a-\u202e\u2066-\u2069\u00ad]', '', s)
    return re.sub(r'[\s"\'׳״`´’‘“”„\-–—־.,;:()\[\]…?!]', '', s)

def main():
    chapter, patterns = sys.argv[1], sys.argv[2:]
    alltext = ''
    for pat in patterns:
        for f in glob.glob(pat):
            alltext += norm(open(f, encoding='utf8', errors='ignore').read())
    d = open(chapter, encoding='utf8').read().split('::: bib')[0]
    qs = []
    for m in re.finditer(r'(?<![א-ת\w])״(.+?)״(?![א-ת])', d, flags=re.S):
        if len(norm(m.group(1))) >= 10: qs.append(m.group(1))
    for m in re.finditer(r'(?<![א-ת\w])"([^"\n]{10,}?)"(?![א-ת\w])', d):
        qs.append(m.group(1))
    bad = 0
    for q in qs:
        parts = [p for p in re.split(r'…|\[\.\.\.\]|\.\.\.|\[…\]', q) if len(norm(p)) >= 8]
        if parts and not all(norm(p) in alltext for p in parts):
            bad += 1; print('NO:', q[:140].replace('\n', ' '))
    print(len(qs), 'quotes;', bad, 'unmatched')

if __name__ == '__main__':
    main()
