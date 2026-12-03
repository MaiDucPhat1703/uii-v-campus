"""Fetch the public UII schedule and produce a contact-free analytics snapshot."""
import collections
import datetime as dt
import json
import pathlib
import re
import urllib.parse
import urllib.request
import unicodedata
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

ROOMS = ['V051', 'V052', 'V053', 'V054']
EXTRA_ROOMS = ['B1-305', 'B1-306', 'ISCM StudioLab']
NOW = dt.datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
THROUGH = min(NOW.date(), dt.date(2026, 12, 31))
URL = 'https://uiischedule.ueh.edu.vn/?' + urllib.parse.urlencode({
    'campus': 'V - 232/6 Vo Thi Sau', 'from': '01/01/2025',
    'to': '12/31/2026', 'type': 'week',
})
UNKNOWN = 'Chưa xác định'
GROUP_PATTERNS = [
    ('Beloved & Beyond (B&B)', r'\b(?:b\s*&\s*b|bb|beloved\s*&\s*beyond)\b'),
    ('Yobite', r'\byobite\b'), ('SSVN', r'\bssvn\b|\bky nang sinh ton\b'),
    ('STEAMax', r'\bstea?max\b'), ('Behalf', r'\bbehalf\b'),
    ('SIA & Partners', r'\bsia\b'), ('Affic AI', r'\baffic\s*ai\b'),
    ('bacsiOi', r'\bbacsioi\b'), ('EmerGeniZ', r'\bemergeniz\b|uiixemergeniz'),
    ('GoMeTap', r'\bgometap\b'), ('Vidimi', r'\bvidimi\b'),
    ('Edtronaut', r'\bedtronaut\b'), ('BioWraps / S2M', r'\b(?:biowraps|s2m)\b'),
    ('Holo Speak', r'\bholo\s*speak\b'), ('ISCM', r'\biscm\b'),
    ('SGA', r'\bsga\b'), ('UII / USI', r'\b(?:uii|usi|sandbox|sb2025)\b'),
]

def normalize(value):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD',value.lower()) if unicodedata.category(c) != 'Mn').split())

def identify(title, booker):
    text = normalize(title)
    matches = [name for name, pat in GROUP_PATTERNS if re.search(pat,text)]
    # Program organizer is not the startup if a specific startup is named.
    if len(matches)>1 and 'UII / USI' in matches:
        matches.remove('UII / USI')
    if not matches:
        # Only exact organization names or abbreviations in the booker field.
        matches = [name for name, pat in GROUP_PATTERNS if re.fullmatch(pat, normalize(booker))]
    return ' + '.join(matches) if matches else UNKNOWN

def purpose(title):
    t=normalize(title)
    for label, pattern in [
        ('Livestream / quay video', r'liv[e]?t?stream|quay|video|chup hinh|livestream'),
        ('Tuyển dụng / phỏng vấn', r'interview|phong van|tuyen dung'),
        ('Đào tạo / lớp học', r'training|classes|class\b|day hoc|dao tao|workshop'),
        ('Gặp khách hàng / đối tác', r'partner|doi tac|khach hang|client|investor|nha dau tu|don khach'),
        ('Growth / mentoring session', r'growth session|mentoring'),
        ('Marketing', r'\bmkt\b|marketing|smkt'), ('Vận hành', r'\bops\b'),
        ('Business development', r'\bbd\b'), ('Ban điều hành', r'\bbod\b|co dong'),
        ('Họp nội bộ / nhóm', r'internal|team meeting|hop noi bo|hop team|weekly meeting'),
        ('Họp / làm việc', r'meet|hop|working|work\b'),
    ]:
        if re.search(pattern,t): return label
    return 'Khác / chưa xác định'

def extract(html):
    doc = BeautifulSoup(html, 'html.parser')
    items = {}
    weeks = doc.select('.carousel-item')
    if len(weeks) < 100:
        raise ValueError('Incomplete two-year schedule; refusing to replace existing data.')
    for week in weeks:
        heading = week.select_one('h1')
        if not heading:
            continue
        start = dt.datetime.strptime(heading.get_text(strip=True).split(' - ')[0], '%a, %d %b %y').date()
        for room in week.select('.room-container'):
            name = room.find(recursive=False).get_text(strip=True)
            match = re.match(r'V05[1-4]|B1-30[56]|ISCM StudioLab', name, re.IGNORECASE)
            if not match:
                continue
            room_code = next((r for r in ROOMS+EXTRA_ROOMS if r.casefold()==match[0].casefold()), None)
            if not room_code:
                continue
            for i, day in enumerate(room.select(':scope > .schedule-session')[1:]):
                date = start + dt.timedelta(days=i)
                if not dt.date(2025, 1, 1) <= date <= THROUGH:
                    continue
                for booking in day.select('a[data-id]'):
                    a, b = booking.get('data-start'), booking.get('data-end')
                    if not a or not b:
                        continue
                    try:
                        minutes = lambda t: int(t.split(':')[0])*60+int(t.split(':')[1])
                        duration = minutes(b)-minutes(a)
                    except (ValueError, IndexError):
                        continue
                    if duration < 0:
                        continue
                    person = 'Chưa xác định'
                    for field in booking.select('.cd-schedule-modal__name > div'):
                        label, value = field.select_one('small'), field.select_one('div')
                        if label and value and label.get_text(strip=True) == 'BOOKER':
                            person = ' '.join(value.get_text(strip=True).split()) or person
                            break
                    title = booking.get('data-title','')
                    # Export organization label and generic meeting category only; no individual identity.
                    items[booking['data-id']] = (date.isoformat(), room_code, a, b, duration, identify(title,person), purpose(title))
    if not items:
        raise ValueError('No records; refusing to publish an empty snapshot.')
    return list(items.values())

def summarize(items):
    extra_slots = [list(x[:4]) for x in items if x[1] in EXTRA_ROOMS]
    items = [x for x in items if x[1] in ROOMS]
    summary, rankings = {}, {}
    for year in ('2025', '2026'):
        summary[year], rankings[year] = {}, {}
        for room in ROOMS:
            records = [x for x in items if x[0].startswith(year) and x[1] == room]
            counts = collections.defaultdict(lambda: [0,0])
            monthly = [0]*12
            for date, _, _, _, duration, group, _ in records:
                monthly[int(date[5:7])-1] += 1
                counts[group][0] += 1
                counts[group][1] += duration
            rank = sorted(counts.items(), key=lambda p: (-p[1][0], -p[1][1], p[0]))
            top = rank[0][1][0] if rank else 0
            names = ', '.join(name for name, values in rank if values[0] == top) or '—'
            total_minutes = sum(x[4] for x in records)
            summary[year][room] = [len(records), round(total_minutes/60, 4), names, top, monthly]
            rankings[year][room] = [[name, count, round(minutes/60, 4)] for name,(count,minutes) in rank]
    return {'updated': NOW.isoformat(), 'through': THROUGH.isoformat(), 'summary': summary,
            'rankings': rankings, 'slots': [list(x[:4])+list(x[5:]) for x in items], 'extra_slots':extra_slots, 'extra_rooms':EXTRA_ROOMS, 'schema': 2}

if __name__ == '__main__':
    req = urllib.request.Request(URL, headers={'User-Agent': 'UII Coworking Analytics (schedule summary)'})
    with urllib.request.urlopen(req, timeout=90) as res:
        payload = summarize(extract(res.read()))
    pathlib.Path('data.json').write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    print('Validated', len(payload['slots']), 'booking slots')
