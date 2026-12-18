"""Collect public listings locally, once per route per day. No credentials required."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sqlite3
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from . import feeds, transport


ROUTES = json.loads(Path(__file__).with_name('routes.json').read_text(encoding='utf-8'))
_DAY = 86400
_BOARDS = {
    'ashby': 'https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true',
    'greenhouse': 'https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true&pay_transparency=true',
    'lever': 'https://api.lever.co/v0/postings/{}?mode=json',
}
_HELD = {'canonical', 'mozilla', 'matcha', 'devitjobs', 'remote-first-jobs-content',
         'remote-first-jobs-writing', 'remote-rocketship', 'reliefweb-jobs'}


def custom_route(board):
    """Construct an endpoint from a public board slug. Ignore caller-supplied URLs and IDs."""
    if not isinstance(board, dict):
        raise ValueError('Enter a board type and slug.')
    kind = board.get('kind')
    slug = board.get('slug')
    if not isinstance(kind, str) or kind not in _BOARDS:
        raise ValueError('Choose Ashby, Greenhouse or Lever.')
    if not isinstance(slug, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}', slug):
        raise ValueError('Enter the public board slug, without a URL or path.')
    url = _BOARDS[kind].format(slug)
    if slug.lower() in _HELD:
        raise ValueError('That source is on hold.')
    if any(r['url'].casefold() == url.casefold() for r in ROUTES):
        raise ValueError('This board is already in the source list.')
    name = board.get('name') or slug
    if not isinstance(name, str) or not name.strip() or len(name) > 100 or not name.isprintable():
        raise ValueError('Use a short display name for this employer.')
    name = name.strip()
    return dict(id='custom-' + kind + '-' + slug.lower(), kind=kind, slug=slug, employer=name,
                name=name, url=url, attribution='via ' + name, store_body=True, coverage='inventory',
                terms_url=next(r['terms_url'] for r in ROUTES if r['kind'] == kind))


def _next_check(stamp, source):
    # Use local dates so small differences in the start time of a scheduled run
    # do not skip an entire day. Provider limits still apply across midnight.
    tomorrow = datetime.fromtimestamp(stamp).date() + timedelta(days=1)
    midnight = datetime.combine(tomorrow, datetime.min.time()).timestamp()
    return max(midnight, stamp + source.get('min_interval_seconds', 0))


def _iso(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat(timespec='seconds')


def _report(source, status, checked, rows, message):
    return dict(id=source['id'], name=source['name'], status=status, checked=checked,
                count=len(rows), message=message)


def _failed(source, saved, checked, message):
    rows = [dict(row, stale=True) for row in saved]
    if rows:
        message += ' Showing the last saved listings.'
    return rows, _report(source, 'stale' if rows else 'error', checked, rows, message)


def _inspect(source, old, checked, seconds):
    delay = 0
    host_failure = False
    try:
        with transport.request_budget(seconds):
            raw, headers = transport.fetch(source)
            rows, complete, errors = feeds.decode(source, raw, headers)
        for error in errors:
            default = 3600 if error.get('http_status') == 429 else 0
            delay = max(delay, error.get('retry_after_seconds', default))
        partial = bool(errors) or (not complete and source['coverage'] == 'inventory')
        if partial:
            seen = {feeds.canonical(row['url']) for row in rows}
            # An invalid entry in a rolling feed can persist for weeks. Carry
            # missing rows for one partial observation only, never an archive.
            rows += [dict(row, stale=True) for row in old
                     if not row.get('stale') and feeds.canonical(row['url']) not in seen]
            if errors:
                message = 'Skipped incomplete or invalid entries (%d).' % len(errors)
                if all(e.get('error') == 'InvalidLink' for e in errors):
                    message = 'Skipped invalid listing links (%d).' % len(errors)
            elif source['kind'] == 'html_careers' and not complete:
                message = 'No confirmed listings on this page. Check the careers site for openings.'
            else:
                message = 'Incomplete response. Check the source for additional listings.'
            if any(row['stale'] for row in rows):
                message += ' Previous listings are marked stale.'
        elif source['coverage'] == 'window':
            message = 'Latest feed entries only.'
        else:
            message = 'Checked the public listing.'
        status = 'partial' if partial else 'ok'
        return (rows, _report(source, status, checked, rows, message)), delay, False
    except HTTPError as exc:
        message = 'Provider returned HTTP %d.' % exc.code
        host_failure = exc.code in (502, 503, 504)
        if exc.code == 429:
            delay = 3600
        if exc.headers and exc.headers.get('Retry-After'):
            delay = transport.retry_delay(exc.headers['Retry-After'])
            message += ' Waiting before retrying.'
        if exc.fp is not None:
            exc.close()
    except (TimeoutError, URLError, OSError):
        host_failure = True
        message = 'Connection failed or timed out.'
    except Exception as exc:
        # A changed feed must not abort collection or expose an HTTP body in a log.
        message = 'Could not read this feed (%s).' % type(exc).__name__
    return _failed(source, old, checked, message), delay, host_failure


def _one(db, source, deadline, host_state):
    key = source['id']
    host = urlsplit(source['url']).hostname
    now = time.time()
    due = _next_check(now, source)
    checked = _iso(now)
    # Reserve the attempt before sending it. Two windows or an interrupted refresh
    # cannot cause a second request for the same route within its interval.
    with db:
        db.execute('BEGIN IMMEDIATE')
        cached = db.execute('SELECT due, rows, report FROM feeds WHERE id=?', (key,)).fetchone()
        old = json.loads(cached[1]) if cached else []
        if cached and now < cached[0]:
            report = json.loads(cached[2])
            if report['status'] == 'ok':
                report.update(status='cached', message='Using saved listings. ' + report['message'])
            return old, report
        backoff = db.execute('SELECT due FROM paused WHERE host=?', (host,)).fetchone()
        if backoff and now < backoff[0]:
            return _failed(source, old, checked, 'Checks paused for this provider. Try again later.')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return _failed(source, old, checked, 'Refresh time limit reached before this check.')
        pending, pending_report = _failed(source, old, checked, 'Refresh has not completed.')
        db.execute('INSERT OR REPLACE INTO feeds VALUES (?, ?, ?, ?)',
                   (key, due, json.dumps(pending), json.dumps(pending_report)))
    (rows, report), delay, host_failure = _inspect(source, old, checked, min(60, remaining))
    # One unavailable ATS host can serve dozens of boards. Avoid spending the
    # entire refresh on repeated connection timeouts. A single 404 stays local.
    host_state['failures'] = host_state['failures'] + 1 if host_failure else 0
    if host_state['failures'] >= 2:
        delay = max(delay, 300)
    if not math.isfinite(delay):
        delay = _DAY
    with db:
        if delay:
            db.execute('INSERT OR REPLACE INTO paused VALUES (?, ?)', (host, time.time() + delay))
        db.execute('UPDATE feeds SET due=?, rows=?, report=? WHERE id=?',
                   (max(due, time.time() + delay), json.dumps(rows, ensure_ascii=False), json.dumps(report), key))
    return rows, report


def collect(cache_dir: Path, enabled=None, extra=None):
    """Return (rows, reports). None selects all routes. An empty selection stays offline.

    Optional custom entries contain kind, slug and an optional name. For an explicit
    selection, include custom_route(entry)['id'] in enabled to poll that board.
    """
    allowed = None if enabled is None else set(enabled)
    if allowed is not None and not allowed:
        return [], []
    routes = {source['id']: source for source in ROUTES}
    invalid = []
    for index, board in enumerate(extra or []):
        try:
            source = custom_route(board)
        except ValueError as exc:
            invalid.append(dict(id='invalid-board-%d' % index, name='Custom board', status='error',
                                count=0, checked=_iso(time.time()), message=str(exc)))
            continue
        routes.setdefault(source['id'], source)
    groups = defaultdict(list)
    for key, source in routes.items():
        if allowed is None or key in allowed:
            groups[urlsplit(source['url']).hostname].append(source)
    if not groups:
        return [], invalid

    root = Path(cache_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / 'public-feeds.sqlite3'
    with closing(sqlite3.connect(path)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS feeds (id TEXT PRIMARY KEY, due REAL, rows TEXT, report TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS paused (host TEXT PRIMARY KEY, due REAL)')
    deadline = time.monotonic() + 180

    def read_host(group):
        observations = []
        host_state = {'failures': 0}
        with closing(sqlite3.connect(path, timeout=15)) as db:
            for route in group:
                try:
                    result = _one(db, route, deadline, host_state)
                except Exception:
                    result = _failed(route, [], _iso(time.time()), 'Could not update the local feed cache.')
                observations.append(result)
        return observations

    results = {}
    # Serialize all boards on a shared host, including custom boards.
    with ThreadPoolExecutor(max_workers=6) as pool:
        for batch in pool.map(read_host, groups.values()):
            for rows, report in batch:
                results[report['id']] = (rows, report)
    listings, reports = [], []
    for key in routes:
        if key in results:
            rows, report = results[key]
            listings.extend(rows)
            reports.append(report)
    return listings, reports + invalid
