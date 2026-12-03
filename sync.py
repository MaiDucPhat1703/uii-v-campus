"""Fetch the public UII schedule and produce a contact-free analytics snapshot."""
import collections
import datetime as dt
import json
import pathlib
import re
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

ROOMS = ['V051', 'V052', 'V053', 'V054']
NOW = dt.datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
THROUGH = min(NOW.date(), dt.date(2026, 12, 31))
URL = 'https://uiischedule.ueh.edu.vn/?' + urllib.parse.urlencode({
    'campus': 'V - 232/6 Vo Thi Sau', 'from': '01/01/2025',
    'to': '12/31/2026', 'type': 'week',
})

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
            match = re.match(r'V05[1-4]', name)
            if not match:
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
                    # Only name in aggregate rankings; no email, phone, title or description.
                    items[booking['data-id']] = (date.isoformat(), match[0], a, b, duration, person)
    if not items:
        raise ValueError('No records; refusing to publish an empty snapshot.')
    return list(items.values())

def summarize(items):
    summary, rankings = {}, {}
    for year in ('2025', '2026'):
        summary[year], rankings[year] = {}, {}
        counts_by_person = collections.Counter(x[5] for x in items if x[0].startswith(year))
        # Anonymous labels are assigned anew in each year's snapshot, not hashes or IDs.
        labels = {person: f'Người đặt #{i+1}' for i, (person, _) in enumerate(counts_by_person.most_common())}
        for room in ROOMS:
            records = [x for x in items if x[0].startswith(year) and x[1] == room]
            counts = collections.defaultdict(lambda: [0,0])
            monthly = [0]*12
            for date, _, _, _, duration, person in records:
                monthly[int(date[5:7])-1] += 1
                counts[labels[person]][0] += 1
                counts[labels[person]][1] += duration
            rank = sorted(counts.items(), key=lambda p: (-p[1][0], -p[1][1], p[0]))
            top = rank[0][1][0] if rank else 0
            names = ', '.join(name for name, values in rank if values[0] == top) or '—'
            total_minutes = sum(x[4] for x in records)
            summary[year][room] = [len(records), round(total_minutes/60, 4), names, top, monthly]
            rankings[year][room] = [[name, count, round(minutes/60, 4)] for name,(count,minutes) in rank]
    return {'updated': NOW.isoformat(), 'through': THROUGH.isoformat(), 'summary': summary,
            'rankings': rankings, 'slots': [list(x[:4]) for x in items]}

if __name__ == '__main__':
    req = urllib.request.Request(URL, headers={'User-Agent': 'UII Coworking Analytics (schedule summary)'})
    with urllib.request.urlopen(req, timeout=90) as res:
        payload = summarize(extract(res.read()))
    pathlib.Path('data.json').write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    print('Validated', len(payload['slots']), 'booking slots')
