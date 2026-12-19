#!/usr/bin/env python3
"""ניתוח פרוטוקולי ועדה (טקסט שחולץ ע״י fadc_protocols.py) לפי תגי הדוברים.

  python3 -I research/tools/fadc_digest.py speak DIR [--skip 252,296]       # ישיבות/תורות/מילים לכל דובר, וחלוקה לפי סיעה
  python3 -I research/tools/fadc_digest.py find DIR 'REGEX' [WHO] [WIDTH]    # מציאת ביטוי + הדובר לפי התג (WHO = תת-מחרוזת בשם)

DIR = תיקיית קבצי `תאריך_מספר_sid.txt` (לפרק 14: research/sources/ch14/protocols).
חשוב:
- המנתח קורא שורה-שורה: תג `<< דובר >> שם (סיעה):` פותח דובר; `<< דובר_המשך >>` ממשיך את הקודם. הפרסר הישן (רגקס) שיבש ישיבות 361/362.
- ספירת מילים = לפי התגים; תיוג אורחים כיו״ר/דובר בחילוץ עלול לעוות (למשל דברי הורה שכול בישיבה 233). אין להסיק מכך על השפעה.
- נוכחות: רשימת ״נכחו״ בראש הפרוטוקול איננה אמינה לספירה (מחליפים, ״חברי הכנסת״ מול ״חברי הוועדה״); לדיווח על נוכחות יש לציין זאת.
- ציטוט שמוכנס לפרק: קודם `qcheck.py` (קיום המחרוזת), ואז `find` (הדובר).
"""
import re, sys, glob, os, collections

LINE = re.compile(r'^\s*<<\s*(\S+)\s*>>\s*(.*?)\s*(?:<<\s*\1\s*>>)?\s*$')
ROLES = ('יור', 'דובר', 'אורח', 'דובר_המשך', 'קריאה', 'הפסקה', 'סיום', 'נושא', 'מנהל', 'הצח')


def parse(path):
    segs, cur, started = [], None, False
    for line in open(path, encoding='utf8').read().split('\n'):
        m = LINE.match(line)
        if m and m.group(1) in ROLES:
            role, name = m.group(1), m.group(2).strip().rstrip(':').strip()
            if role in ('נושא', 'הצח') and not started:
                started = started or role == 'נושא'
                continue
            cur = [role, name, []]
            segs.append(cur)
            started = True
        elif cur is not None and started:
            cur[2].append(line)
    return [(r, n, '\n'.join(b).strip()) for r, n, b in segs]


def sessinfo(path):
    d, n, _ = os.path.basename(path)[:-4].split('_')
    return d, int(n)


def norm(n):
    return re.sub(r'\s*\(.*?\)', '', n).replace('היו"ר ', '').strip()


def byname(path):
    out, last = [], None
    for role, name, body in parse(path):
        if role in ('דובר', 'יור', 'אורח'):
            out.append([role, name, body]); last = out[-1]
        elif role == 'דובר_המשך' and last:
            last[2] += '\n' + body
        elif role == 'קריאה':
            out.append([role, name, body])
    return out


def files(d, skip=()):
    return [f for f in sorted(glob.glob(os.path.join(d, '*.txt'))) if sessinfo(f)[1] not in skip]


def speak(d, skip):
    S = collections.defaultdict(set); W = collections.Counter(); T = collections.Counter(); party = {}; chairs = set()
    P = collections.Counter(); PM = collections.defaultdict(set)
    fs = files(d, skip)
    for f in fs:
        n = sessinfo(f)[1]
        for role, name, body in byname(f):
            if role not in ('דובר', 'יור'):
                continue
            nm = norm(name); w = len(body.split())
            mp = re.search(r'\((.*?)\)', name)
            if mp:
                party[nm] = mp.group(1)
                if role == 'דובר':
                    P[mp.group(1)] += w; PM[mp.group(1)].add(nm)
            if role == 'יור':
                chairs.add(nm)
            S[nm].add(n); W[nm] += w; T[nm] += 1
    print(f'{len(fs)} ישיבות')
    for w, k in sorted(((W[k], k) for k in W if party.get(k) or k in chairs), reverse=True)[:45]:
        print(f'{k} ({party.get(k, "-")}): ישיבות {len(S[k])}, תורות {T[k]}, מילים {w}')
    tot = sum(P.values())
    print('--- לפי סיעה (חברי כנסת עם תג סיעה, בלי יו״ר/אורחים)')
    for k, v in P.most_common():
        print(f'{k}: {v} ({100 * v / tot:.1f}%), חברי כנסת שונים {len(PM[k])}')


def find(d, pat, who=None, width=220):
    rx = re.compile(pat)
    for f in files(d):
        dt, n = sessinfo(f)
        for role, name, body in byname(f):
            if who and who not in name:
                continue
            t = body.replace('\n', ' ')
            for m in rx.finditer(t):
                s, e = max(0, m.start() - width), min(len(t), m.end() + width)
                print(f'[{dt} #{n}] {name}: …{t[s:e]}…\n')


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'speak':
        skip = ()
        if '--skip' in a:
            skip = tuple(int(x) for x in a[a.index('--skip') + 1].split(','))
        speak(a[1], skip)
    elif len(a) >= 3 and a[0] == 'find':
        find(a[1], a[2], a[3] if len(a) > 3 else None, int(a[4]) if len(a) > 4 else 220)
    else:
        print(__doc__)
