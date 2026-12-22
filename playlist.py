"""CSV and schedule logic. Times are local wall-clock times."""
import csv
import io
import re
import logging
from datetime import datetime, timedelta, time
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

DAYS = 'monday tuesday wednesday thursday friday saturday sunday'.split()
DAY = {key: i for i, name in enumerate(DAYS) for key in (name, name[:3])}
ONE = timedelta(days=1)


def sheet_url(sheet, tab):
    match = re.fullmatch(r'(?:https://docs\.google\.com/spreadsheets/d/)?([\w-]+)(?:[/?#].*)?', sheet)
    if not match or not tab:
        raise ValueError('Provide a Google Sheet edit URL or ID and a tab name')
    query = urlencode(dict(sheet=tab, headers=1, tqx='out:csv'))
    return f'https://docs.google.com/spreadsheets/d/{match[1]}/gviz/tq?{query}'


def bound(value, end=False):
    if not value:
        return None
    value = value.upper().replace('T', ' ')
    for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%m/%d/%y', ''):
        for clock in ('', '%H:%M', '%H:%M:%S', '%I:%M %p', '%I:%M:%S %p'):
            try:
                dt = datetime.strptime(value, (fmt + ' ' + clock).strip())
            except ValueError:
                continue
            if not fmt:
                return dt.time()
            return dt + ONE if end and not clock else dt
    raise ValueError('unrecognized date or time ' + value)


@dataclass(frozen=True)
class Slide:
    url: str
    seconds: int
    start: datetime | time | None
    end: datetime | time | None
    days: frozenset

    def active(self, now):
        a, b = self.start, self.end
        if isinstance(a, datetime) and now < a:
            return False
        if isinstance(b, datetime) and now >= b:
            return False
        t, day = now.time(), now.weekday()
        if isinstance(a, time) and isinstance(b, time) and b < a:
            if t < b:
                day = (day - 1) % 7  # after midnight belongs to yesterday
            elif t < a:
                return False
        elif (isinstance(a, time) and t < a) or (isinstance(b, time) and t >= b):
            return False
        return not self.days or day in self.days


def parse(data):
    rows = csv.reader(io.StringIO(data.decode('utf-8-sig')), strict=True)
    headers = [h.strip().lower() for h in next(rows, [])]
    known = [h for h in headers if h in {'url','seconds','days','enabled','start','end'}]
    if 'url' not in known or len(set(known)) != len(known):
        raise ValueError('Missing URL or duplicate headings')
    slides = []
    for n, row in enumerate(rows, 2):
        fields = dict(zip(headers, (v.strip() for v in row)))
        url = fields.get('url', '')
        flag = fields.get('enabled', '').lower()
        if not url or flag in ('false', '0', 'no', 'off'):
            continue
        try:
            if flag not in ('', 'true', '1', 'yes', 'on'):
                raise ValueError('bad Enabled')
            link = urlsplit(url)
            if link.scheme not in ('http', 'https') or not link.hostname:
                raise ValueError('need an HTTP(S) URL')
            seconds = int(fields.get('seconds') or 15)
            if seconds <= 0:
                raise ValueError('Seconds must be positive')
            days = frozenset(DAY[d] for d in re.split(r'[,;\s]+', fields.get('days','').lower()) if d)
            a = bound(fields.get('start'))
            b = bound(fields.get('end'), True)
            if a is not None and type(a) is type(b) and (a == b or isinstance(a, datetime) and a > b):
                raise ValueError('empty or reversed interval')
            slides.append(Slide(url, seconds, a, b, days))
        except (ValueError, KeyError, OverflowError) as exc:
            logging.warning('Skipping row %d: %s', n, exc)
    return slides
