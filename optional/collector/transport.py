"""Public feed transport. One bounded attempt per request, no login or redirects."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import time
from functools import lru_cache
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.robotparser import RobotFileParser

MAX_BYTES = 48 * 1024 * 1024
USER_AGENT = 'NextUpJobFeedReader/2.0'


_deadline = ContextVar('source_deadline', default=None)
_last_board_request = {}


@contextmanager
def request_budget(seconds):
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


def remaining():
    end = _deadline.get()
    seconds = 18 if end is None else end - time.monotonic()
    if seconds <= 0:
        raise TimeoutError('source observation deadline reached')
    return seconds


class NoRedirect(HTTPRedirectHandler):
    # Do not follow a machine feed into an HTML login or challenge.
    def redirect_request(self, *args, **kwargs):
        return None


def retry_delay(header):
    if not header:
        return 2
    try:
        return max(1, int(header))
    except ValueError:
        try:
            return max(1, (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds() + 1)
        except (TypeError, ValueError):
            return float('inf')


@lru_cache(maxsize=32)
def robots_for(origin, hour):
    url = urljoin(origin, '/robots.txt')
    policy = RobotFileParser(url)
    try:
        body, _ = request_bytes({'kind': 'robots', 'url': url})
    except HTTPError as exc:
        if exc.code not in (404, 410):
            raise
        body = b''
    policy.parse(body.decode('utf-8-sig', errors='replace').splitlines())
    return policy


def fetch(source):
    if source['kind'] in ('ashby', 'greenhouse', 'lever'):
        # Hosts have one worker each. Limit starts to one per second so a long
        # list of employers cannot create a burst against one shared ATS.
        host = urlsplit(source['url']).hostname
        wait = _last_board_request.get(host, -1) + 1 - time.monotonic()
        if wait > 0:
            if wait >= remaining():
                raise TimeoutError('board interval exceeds request budget')
            time.sleep(wait)
        _last_board_request[host] = time.monotonic()
    if source['kind'] != 'html_careers':
        return request_bytes(source)
    url = source['url']
    origin = urlsplit(url)._replace(path='', query='', fragment='').geturl()
    policy = robots_for(origin, int(time.time() // 3600))
    if not policy.can_fetch(USER_AGENT, url):
        raise ValueError('careers URL disallowed by robots.txt')
    delay = policy.crawl_delay(USER_AGENT) or 0
    rate = policy.request_rate(USER_AGENT)
    if rate and rate.requests:
        delay = max(delay, rate.seconds / rate.requests)
    if delay:
        if delay > remaining():
            raise TimeoutError('crawl delay exceeds request budget')
        time.sleep(delay)
    try:
        return request_bytes(source)
    except HTTPError as exc:
        # Parabol sometimes points its index at its speculative application.
        dest = urljoin(url, exc.headers.get('Location', ''))
        if exc.code in (301, 302, 307, 308) and dest == source.get('listing_redirect'):
            return fetch(dict(source, url=dest, listing_redirect=None))
        raise


def read_body(response):
    if _deadline.get() is None:
        return response.read(MAX_BYTES + 1)
    body = bytearray()
    while len(body) <= MAX_BYTES:
        remaining()
        chunk = response.read1(min(65536, MAX_BYTES + 1 - len(body)))
        if not chunk:
            break
        body.extend(chunk)
    return bytes(body)


def request_bytes(source):
    if urlsplit(source['url']).scheme != 'https':
        raise ValueError('only HTTPS sources are supported')
    headers = {'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity',
               'Accept': 'application/json, application/rss+xml, application/atom+xml, application/xml, text/xml'}
    if source['kind'] == 'html_careers':
        headers['Accept'] = 'text/html, application/xhtml+xml, application/xml, text/xml'
    elif source['kind'] == 'robots':
        headers['Accept'] = 'text/plain'
    data = None
    if source['kind'] == 'remote-nomad-jobs':
        headers.update({'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'})
        data = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                           'params': {'name': 'search_jobs', 'arguments': {}}}).encode()
    request = Request(source['url'], headers=headers, data=data)
    opener = build_opener(NoRedirect)
    with opener.open(request, timeout=min(18, remaining())) as response:
        if response.status != 200 or response.headers.get('Content-Range'):
            raise ValueError('incomplete or unexpected HTTP response: %s' % response.status)
        length = response.headers.get('Content-Length')
        if length and int(length) > MAX_BYTES:
            raise ValueError('response exceeds size limit')
        body = read_body(response)
        if len(body) > MAX_BYTES or (length and int(length) != len(body)):
            raise ValueError('response incomplete or exceeds size limit')
        return body, response.headers
