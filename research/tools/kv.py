#!/usr/bin/env python3
"""knessetvotes.org ("איך הכנסת מצביעה") — מאגר משני להצבעות שמיות. התוצאה הרשמית אינה מתפרסמת שם.

  python3 -I research/tools/kv.py get 44210              # טקסט דף הצבעה (כותרת, תוצאה, סיעות)
  python3 -I research/tools/kv.py scan 44200 44260 'שירות ביטחון'   # סריקת טווח מזהים לפי מחרוזת

עובדות שנלמדו: המזהים כרונולוגיים בכנסת ה-25 (41123 = 24.6.2024, 44210 = 12.6.2025 03:48).
"היעדר רשומה" באתר אינו נמנע או נעדר ("המקור אינו מוסר דבר על חברי הכנסת האלה") — לא להשלים בניחוש.
הפילוח לפי סיעה מופיע כ-"<סיעה> קואליציה|אופוזיציה N בעד · M נגד". סיווג קואליציה/אופוזיציה הוא של האתר.
"""
import sys, re, subprocess, html
from concurrent.futures import ThreadPoolExecutor

def get(i):
    r = subprocess.run(['curl', '-s', '-A', 'Mozilla/5.0', '-m', '30', f'https://knessetvotes.org/he/votes/{i}'], capture_output=True)
    t = r.stdout.decode('utf8', 'ignore')
    t = re.sub(r'<script.*?</script>|<style.*?</style>', '', t, flags=re.S)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t)))

def scan(a, b, key):
    def f(i):
        try: return i, get(i)
        except Exception: return i, None
    with ThreadPoolExecutor(8) as ex:
        for i, t in ex.map(f, range(a, b + 1)):
            if t and key in t:
                m = re.search(r'\d+ ב\S+ 20\d\d, \d\d:\d\d', t); j = t.find('הצבעה מס')
                print(i, m.group(0) if m else '', t[j:j + 230])

if __name__ == '__main__':
    if sys.argv[1] == 'get': print(get(int(sys.argv[2])))
    elif sys.argv[1] == 'scan': scan(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
