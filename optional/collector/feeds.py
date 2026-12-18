"""Decode public feeds. Retain positive sightings from incomplete observations."""
from contextlib import contextmanager
import http.client
import base64
import html
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree as ET

from . import transport, payfields
from . import conditions
from .payparse import find_band


def clean(value):
    if value is None:
        return ''
    if isinstance(value, list):
        return ', '.join(filter(None, (clean(x) for x in value)))
    if isinstance(value, dict):
        return clean(value.get('name') or value.get('text') or value.get('location'))
    s = html.unescape(str(value))
    s = re.sub(r'(?i)<(?:br\s*/?|/p|/li|/div)>', '\n', s)
    return re.sub(r'[ \t]+', ' ', html.unescape(re.sub(r'<[a-zA-Z/!][^>]*>', ' ', s))).strip()


class InvalidLink(ValueError):
    """The source did not provide a usable listing link."""


def http_url(url):
    if not isinstance(url, str):
        return ''
    if re.search(r'[\x00-\x20\\\x7f]', url.strip()):
        return ''
    u = urlsplit(url.strip())
    return url.strip() if u.scheme in ('https', 'http') and u.hostname and u.username is None else ''


def canonical(url):
    u = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
             if not k.lower().startswith('utm_') and k.lower() not in ('ref', 'referrer', 'gh_src', 'source')]
    # Fragments may identify different jobs on the same page.
    return urlunsplit(('https', u.netloc.lower(), u.path.rstrip('/'), urlencode(sorted(query)), u.fragment))


def date(value):
    if not value:
        return None
    if isinstance(value, (float, int)) or str(value).isdigit():
        ts = float(value)
        dt = datetime.fromtimestamp(ts / 1000 if ts > 10**11 else ts, timezone.utc)
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        except ValueError:
            try:
                dt = parsedate_to_datetime(str(value))
            except (ValueError, TypeError, OverflowError):
                return None
    return dt.replace(tzinfo=dt.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat(timespec='seconds')


FLAGS = re.IGNORECASE
JOB_SEEKER_FIELDS = re.compile(
    r'\b(?:willing to relocate\s*:|technologies\s*:|(?:resume|résumé|cv)\s*/?\s*(?:cv)?\s*:)', FLAGS)


def hn_job_seeker(title, company, body):
    """Identify personal candidate posts in HN's hiring feed, not employer vacancies."""
    title, company, body = (str(value or '').strip() for value in (title, company, body))
    text = '\n'.join((title, company, body))
    personal_fields = bool(JOB_SEEKER_FIELDS.search(text))
    has_location_remote = bool(re.search(
        r'\bLocation\s*:\s*[^\n]{1,100}\bRemote\s*:\s*(?:Yes|No)\b', text, FLAGS))
    profile_title = bool(re.match(r'https?://\S+', title, FLAGS))
    return (personal_fields and has_location_remote) or (profile_title and company.casefold().startswith('location:'))


def rss_rows(raw, source):
    if isinstance(raw, str):
        raw = raw.encode()
    if b'<!ENTITY' in raw or b'<!DOCTYPE' in raw:
        raise ValueError('unsupported document type')
    root = ET.fromstring(raw)
    local = lambda tag: tag.split('}')[-1]
    if root.tag == 'rss' and root.find('channel/title') is not None:
        elements = root.findall('channel/item')
    elif root.tag == '{http://www.w3.org/2005/Atom}feed' and root.find('{*}title') is not None:
        elements = root.findall('{*}entry')
    elif local(root.tag) == 'RDF' and root.find('{*}channel') is not None:
        elements = root.findall('{*}item')
    else:
        raise ValueError('expected RSS or Atom feed with channel metadata')
    rows = []
    for item in elements:
        fields = {local(x.tag): ''.join(x.itertext()).strip() for x in item}
        for link in item.findall('{*}link'):
            if link.get('href') and link.get('rel', 'alternate') == 'alternate':
                fields['link'] = link.get('href')
        title = clean(fields.get('title'))
        raw_title = title
        band = find_band(raw_title, context='title')
        # Remove a trailing salary parenthesis before splitting the employer out.
        suffix = re.search(r'\s*\(([^()]*)\)\s*$', title)
        if source['store_body'] and band and suffix and band.quote in suffix[1]:
            title = title[:suffix.start()].rstrip()
        company = fields.get('company') or fields.get('company_name') or fields.get('companyName')
        body = fields.get('encoded') or fields.get('description') or fields.get('content') or fields.get('summary')
        if source['id'] in ('we-work-remotely', 'authentic-jobs') and ': ' in title:
            company, title = title.split(': ', 1)
        elif ' @ ' in title and not company:
            title, company = title.rsplit(' @ ', 1)
        elif ' at ' in title and not company:
            title, company = title.rsplit(' at ', 1)
        elif source['id'] == 'hn-who-is-hiring' and '|' in clean(body):
            heading = clean(body).splitlines()[0].split('|')
            company, title = heading[0].strip(), ' | '.join(heading[1:]).strip() or title
        if source['id'] == 'hn-who-is-hiring' and hn_job_seeker(title, company, clean(body)):
            continue
        rows.append(dict(title=title, raw_title=raw_title, company=company,
                         pay_texts=[fields.get(k) for k in ('description','encoded','content','summary')],
                         url=fields.get('link') or fields.get('guid'),
                         id=fields.get('guid') or fields.get('id'), description=body,
                         location=fields.get('region') or fields.get('location') or fields.get('job_location'),
                         apply_url=fields.get('apply_url') or fields.get('application_url'), salary=fields.get('salary'),
                         salary_min=fields.get('salary_min'), salary_max=fields.get('salary_max'),
                         salary_currency=fields.get('salary_currency'), salary_period=fields.get('salary_period'),
                         employment_type=fields.get('employment_type') or fields.get('job_type'),
                         posted_at=fields.get('pubDate') or fields.get('published') or fields.get('date') or fields.get('updated')))
    return rows


@contextmanager
def row_guard(errors, row):
    """Record a row position and error category without retaining provider text."""
    try:
        yield
    except (ValueError, TypeError, AttributeError, IndexError, KeyError, OSError, OverflowError,
            http.client.HTTPException, ET.ParseError) as exc:
        if errors is None:
            raise
        error = dict(row=row, error=type(exc).__name__)
        if isinstance(exc, HTTPError):
            error['http_status'] = exc.code
            if exc.headers and exc.headers.get('Retry-After'):
                delay = transport.retry_delay(exc.headers['Retry-After'])
                if delay < float('inf'):
                    error['retry_after_seconds'] = delay
        errors.append(error)


def github_roles(doc, errors=None):
    if doc.get('name') != 'README.md' or doc.get('encoding') != 'base64':
        raise ValueError('expected repository README contents')
    raw = base64.b64decode(doc['content'])
    if 'size' in doc and len(raw) != doc['size']:
        raise ValueError('incomplete GitHub file')
    md = raw.decode()
    section = re.search(r'^## Open Roles\s*\n(.*?)(?=^## |\Z)', md, re.M | re.S)
    if not section:
        raise ValueError('missing Open Roles section')
    rows = []
    empty = False
    for index, line in enumerate(section[1].strip().splitlines()):
        with row_guard(errors, index):
            if not line.strip():
                continue
            match = re.search(r'^[-*]\s+\**\[([^\]]+)\]\(([^)]+)\)', line)
            if not match:
                if re.search(r'no (?:open roles|openings|positions)|not (?:currently )?hiring', line, re.I):
                    empty = True
                    continue
                raise ValueError('unrecognized Open Roles entry')
            link = urljoin(doc['html_url'].rsplit('/', 1)[0]+'/', match[2])
            rows.append(dict(title=match[1], url=link, description=line, salary=line))
    return rows, bool(rows or empty)


class CareersPage(HTMLParser):
    """Keep visible text boundaries and link/heading positions in document order."""
    hidden = {'head', 'script', 'style', 'template', 'svg', 'nav', 'footer', 'form', 'noscript'}
    blocks = {'div', 'li', 'ul', 'p', 'br', 'section', 'dt', 'dd', 'article', 'tr'}
    heading_tags = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
    currency_icons = {'fa-dollar-sign': '$', 'fa-euro-sign': '€', 'fa-pound-sign': '£',
                      'fa-indian-rupee-sign': '₹', 'fa-rupee-sign': '₹'}

    def __init__(self, raw):
        super().__init__()
        self.parts = []
        self.scripts = []
        self.in_script = False
        self.links = []
        self.headings = []
        self.hidden_tag = None
        self.heading = None
        self.feed(raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == 'script':
            self.in_script = True
        if self.hidden_tag:
            return
        if tag in self.hidden:
            self.hidden_tag = tag
        elif tag in self.heading_tags:
            self.parts.append('\n')
            self.heading = (tag, len(self.parts))
        elif tag in self.blocks:
            self.parts.append('\n')
        elif tag in ('i', 'span'):
            for cls in (dict(attrs).get('class') or '').split():
                if cls in self.currency_icons:
                    self.parts.append(self.currency_icons[cls])
                    break
        elif tag == 'a':
            href = dict(attrs).get('href')
            if href:
                self.links.append((len(self.parts), href))

    def handle_endtag(self, tag):
        if tag == 'script':
            self.in_script = False
        if self.hidden_tag:
            if tag == self.hidden_tag:
                self.hidden_tag = None
        elif self.heading and self.heading[0] == tag:
            start = self.heading[1]
            self.headings.append((tag, start, self.text(start)))
            self.heading = None
            self.parts.append('\n')
        elif tag in self.blocks:
            self.parts.append('\n')

    def handle_data(self, data):
        if self.in_script:
            self.scripts.append(data)
        elif not self.hidden_tag:
            self.parts.append(re.sub(r'\s+', ' ', data))

    def text(self, start=0, end=None):
        lines = ''.join(self.parts[start:end]).splitlines()
        return '\n'.join(re.sub(r'([$€£₹]) +(?=\d)', r'\1', ' '.join(line.split()))
                         for line in lines if line.strip())


def career_detail(source, url, title, body):
    if not body or body == title:
        raise ValueError('missing job detail text')
    stop = source.get('detail_end')
    if stop:
        body = re.split(stop, body, maxsplit=1, flags=re.I | re.M)[0].strip()
    location = re.search(source['location_pattern'], body, re.I | re.M)
    return dict(url=url, title=title, description=body, location=location[1].strip() if location else None)


def inline_vacancies(source, page, errors=None):
    # Information is Beautiful publishes the job itself under a dated heading.
    # Section headings inside that posting have no publisher/date line.
    postings = []
    for tag, start, title in page.headings:
        if tag != 'h2':
            continue
        prefix = page.text(start).removeprefix(title).lstrip()
        if re.match(r'Information is Beautiful,\s+\d', prefix, re.I):
            postings.append((start, title))
    rows = []
    for i, (start, title) in enumerate(postings):
        if re.match(r'(?:closed|filled|update)\b', title, re.I):
            continue
        end = postings[i + 1][0] if i + 1 < len(postings) else None
        url = source['url'] + '#:~:text=' + quote(title, safe='')
        with row_guard(errors, i):
            rows.append(career_detail(source, url, title, page.text(start, end)))
    return rows


def ashby_page_data(raw):
    markup = raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw
    match = re.search(r'<script\b[^>]*>\s*window\.__appData\s*=\s*', markup, re.I)
    if not match:
        raise ValueError('missing Ashby hosted board data')
    return json.JSONDecoder().raw_decode(markup, match.end())[0]


def ashby_hosted_jobs(source, raw, errors=None):
    postings = ashby_page_data(raw)['jobBoard']['jobPostings']
    if not isinstance(postings, list):
        raise ValueError('missing Ashby posting list')
    rows = []
    for index, summary in enumerate(postings):
        if errors and (errors[-1].get('retry_after_seconds') or errors[-1].get('http_status') in (401, 403, 429)):
            break
        if index >= 40:
            errors.append(dict(row=index, error='detail limit'))
            break
        with row_guard(errors, index):
            job_id = summary['id']
            if not re.fullmatch(r'[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}', job_id, re.I | re.ASCII):
                raise ValueError('invalid Ashby posting ID')
            url = source['url'].rstrip('/') + '/' + job_id
            detail_raw, _ = transport.fetch(dict(source, url=url))
            detail = ashby_page_data(detail_raw)['posting']
            body = detail.get('descriptionPlainText') or detail.get('descriptionHtml')
            if detail['id'] != job_id or not clean(body):
                raise ValueError('mismatched or incomplete Ashby posting')
            rows.append(dict(id=job_id, url=url, title=detail['title'], description=body,
                             location=[detail.get('locationName')] + (detail.get('secondaryLocationNames') or []),
                             employmentType=detail.get('employmentType'), workplaceType=detail.get('workplaceType'),
                             posted_at=summary.get('publishedDate'),
                             salary=detail.get('compensationTierSummary') if detail.get('shouldDisplayCompensation') else None))
    return rows


def embedded_jobs(source, page, errors=None):
    variable = source['embedded_jobs_var']
    assignment = re.compile(r'\s*const\s+' + re.escape(variable) + r'\s*=\s*')
    for script in page.scripts:
        match = assignment.match(script)
        if match:
            jobs, _ = json.JSONDecoder().raw_decode(script, match.end())
            break
    else:
        raise ValueError(f'missing embedded jobs variable {variable}')
    if not isinstance(jobs, list):
        raise ValueError(f'expected a list in {variable}')
    host = urlsplit(source['url']).netloc.lower()
    rows = []
    for index, job in enumerate(jobs):
        with row_guard(errors, index):
            url = http_url(job['href'])
            parts = urlsplit(url)
            if parts.scheme != 'https' or parts.netloc.lower() != host:
                raise ValueError('expected a same-host HTTPS job URL')
            rows.append(dict(id=job['id'], url=url, title=job['title'],
                             description=html.unescape(job['content']), location='Remote'))
    return rows


def html_careers(source, raw, errors=None):
    if source.get('ashby_hosted_board'):
        return ashby_hosted_jobs(source, raw, errors)
    page = CareersPage(raw)
    if not re.search(source['listing_marker'], page.text(), re.I | re.M):
        raise ValueError('unrecognized careers listing')
    if source.get('embedded_jobs_var'):
        return embedded_jobs(source, page, errors)
    if source.get('inline_vacancies'):
        return inline_vacancies(source, page, errors)
    links = page.links
    if source.get('listing_section'):
        # Only vacancies, excluding old hiring articles elsewhere on the page.
        for tag, start, heading in page.headings:
            if heading.casefold() == source['listing_section'].casefold():
                end = next((offset for other, offset, _ in page.headings
                            if offset > start and other <= tag), len(page.parts))
                links = [(pos, href) for pos, href in links if start <= pos < end]
                break
        else:
            if re.search(r'no (?:current |open )?(?:vacancies|openings|positions)', page.text(), re.I):
                return []
            raise ValueError('missing vacancy section')
    hrefs = [href for _, href in links]
    urls = {}
    for href in hrefs:
        url = urljoin(source['url'], href)
        parts = urlsplit(url)
        if (parts.netloc == urlsplit(source['url']).netloc and parts.scheme == 'https'
                and re.fullmatch(source['job_path'], parts.path, re.I)):
            url = parts._replace(fragment='').geturl()
            urls.setdefault(canonical(url), url)
    rows = []
    for index, url in enumerate(urls.values()):
        if errors and (errors[-1].get('retry_after_seconds') or errors[-1].get('http_status') in (401, 403, 429)):
            break
        if index >= 40:
            errors.append(dict(row=index, error='detail limit'))
            break
        with row_guard(errors, index):
            raw_detail, _ = transport.fetch(dict(source, url=url, listing_redirect=None))
            detail = CareersPage(raw_detail)
            heading = next(((start, title) for tag, start, title in detail.headings
                            if tag == 'h1' and title), None)
            if not heading:
                raise ValueError('missing job detail heading')
            start, title = heading
            if not re.match(r'(?:closed|filled)\b', title, re.I):
                rows.append(career_detail(source, url, title, detail.text(start)))
    return rows


def rows_for(source, raw, errors=None):
    kind = source['kind']
    if kind == 'rss':
        return rss_rows(raw, source), source['coverage'] == 'inventory'
    if kind == 'html_careers':
        rows = html_careers(source, raw, errors)
        # A heading on an unrendered HTML page is not evidence of zero vacancies.
        complete = bool(rows or source.get('ashby_hosted_board') or source.get('embedded_jobs_var'))
        if not complete:
            visible = CareersPage(raw).text()
            complete = bool(re.search(r'(?im)^no (?:current |open )?(?:vacancies|openings|positions)\b|^we (?:are not|are not currently) hiring\b', visible))
        return rows, complete
    if kind == 'remote-nomad-jobs' and raw.lstrip().startswith((b'data:', b'event:')):
        raw = next(x[5:].strip() for x in raw.splitlines() if x.startswith(b'data:'))
    doc = json.loads(raw)
    if isinstance(doc, dict) and (doc.get('error') or doc.get('errors') or doc.get('success') is False):
        raise ValueError('endpoint reported an application error')
    if kind == 'github':
        return github_roles(doc, errors)
    if kind == 'remote-nomad-jobs':
        result = doc['result']
        if result.get('isError'):
            raise ValueError('search_jobs returned an error')
        doc = result.get('structuredContent') or json.loads(result['content'][0]['text'])
    keys = {'4dayweek':'data', 'remote-impact':'items', 'really-remote':'jobs', 'remote-nomad-jobs':'jobs',
            'himalayas':'jobs', 'remotive':'jobs', 'jobicy':'jobs', 'ashby':'jobs', 'greenhouse':'jobs', 'workable':'jobs',
            'pinpoint':'data', 'bamboohr':'result'}
    if kind in keys and not (kind in ('really-remote','remote-nomad-jobs') and isinstance(doc,list)):
        if not isinstance(doc, dict) or keys[kind] not in doc:
            raise ValueError('missing expected jobs envelope')
        rows = doc[keys[kind]]
    else:
        rows = doc
    if not isinstance(rows, list):
        raise ValueError('expected a list of job records')
    if kind == 'remote-ok' and rows and isinstance(rows[0], dict) and 'legal' in rows[0] and 'position' not in rows[0]:
        rows = rows[1:]
    complete = source['coverage'] == 'inventory'
    if isinstance(doc, dict):
        meta = doc.get('meta') or {}
        paging = doc.get('paging') or doc.get('pagination') or {}
        total = meta.get('total', doc.get('total', doc.get('job-count', doc.get('jobCount'))))
        if kind == 'bamboohr':
            total = meta.get('totalCount', total)
        if (total is not None and int(total) != len(rows)) or any(
                obj.get(k) for obj in (doc, meta, paging) for k in ('next','next_page','nextCursor','has_more','hasMore','partial','truncated','nextPage','next_cursor','nextPageToken')):
            complete = False
    return rows, complete


def normalize(source, r):
    kind = source['kind']
    title = clean(r.get('title') or r.get('job_title') or r.get('jobTitle') or r.get('position') or r.get('text') or r.get('name'))
    raw_title = r.get('raw_title') or title
    company = clean(source.get('employer') or r.get('companyName') or r.get('company_name') or r.get('company') or r.get('organization'))
    link = http_url(r.get('url') or r.get('jobUrl') or r.get('absolute_url') or r.get('hostedUrl') or r.get('guid'))
    loc = clean(r.get('location') or r.get('location_text') or r.get('jobGeo') or r.get('candidate_required_location') or r.get('locationRestrictions'))
    body = clean(r.get('descriptionPlain') or r.get('descriptionPlainText') or r.get('description') or r.get('jobDescription') or r.get('content') or r.get('summary') or r.get('excerpt') or r.get('content_text') or r.get('content_html') or r.get('jobExcerpt'))
    employment = clean(r.get('employmentType') or r.get('employment_type') or r.get('job_type') or r.get('jobType') or r.get('contract_type') or r.get('employment'))
    posted = date(r.get('posted_at') or r.get('published_at') or r.get('published_on') or r.get('publishedAt') or r.get('published') or r.get('first_published') or r.get('createdAt') or r.get('pubDate') or r.get('date_published') or r.get('publication_date') or r.get('date') or r.get('created_at') or r.get('pub_date'))
    workplace = clean(r.get('workplaceType') or r.get('work_arrangement') or r.get('workplace_type'))
    if kind == 'ashby':
        if r.get('isListed') is False:
            return None
        loc = clean([loc] + [s.get('location') for s in r.get('secondaryLocations') or []])
    elif kind == 'lever':
        categories = r.get('categories') or {}
        loc = clean(categories.get('allLocations') or categories.get('location'))
        employment = clean(categories.get('commitment'))
        body = clean([body] + [x.get('content') for x in r.get('lists', [])] + [r.get('additionalPlain')])
    elif kind == 'workable':
        place = r.get('location') or {}
        if isinstance(place, dict):
            loc = clean([place.get(k) for k in ('city','region','country')]) or clean(place.get('location_str'))
            workplace = workplace or clean(place.get('workplace_type'))
        loc = loc or clean([r.get(k) for k in ('city', 'state', 'country')])
        if r.get('telecommuting') is True and not workplace:
            workplace = 'remote'
        loc = clean([loc] + [x.get('country_name') for x in r.get('locations') or []])
        link = http_url(r.get('url') or r.get('shortlink') or r.get('application_url'))
        body = clean([body, r.get('requirements'), r.get('benefits')])
    elif kind == 'pinpoint':
        body = '\n'.join(filter(None, (body, clean(r.get('key_responsibilities')),
                                      clean(r.get('skills_knowledge_expertise')), clean(r.get('benefits')))))
        if r.get('compensation_visible') is not False:
            r = dict(r, salary_min=r.get('compensation_minimum'), salary_max=r.get('compensation_maximum'),
                     salary_currency=r.get('compensation_currency'), salary_period=r.get('compensation_frequency'))
        else:
            r = dict(r, compensation=None)
        posted = date(r.get('advertised_at')) or posted
    elif kind == 'bamboohr':
        title = clean(r['jobOpeningName'])
        raw_title = title
        link = http_url(r.get('jobOpeningShareUrl')) or urljoin(source['url'], str(int(r['id'])))
        place = r.get('location') or {}
        ats_place = r.get('atsLocation') or {}
        loc = clean([place.get(k) or ats_place.get(k) for k in ('city', 'state', 'country')])
        mode = clean(r.get('locationType'))
        if mode == '1' or r.get('isRemote') is True:
            workplace = 'remote'
        elif not mode.isdigit():
            workplace = mode
        employment = clean(r.get('employmentStatusLabel'))
    elif kind == 'breezy':
        place = r.get('location')
        if isinstance(place, dict):
            loc = clean(place.get('name') or [place.get(k) for k in ('city', 'state', 'country')])
            if place.get('is_remote'):
                workplace = 'remote'
        employment = clean(r.get('type')) or employment
        link = http_url(r.get('friendly_url') or link)
    elif kind == 'remote-impact':
        details = r['_remote_impact']
        company = clean(details.get('organization'))
        loc = clean(details.get('location') or details.get('country'))
        employment = clean(details.get('job_type'))
        if company and title.endswith(' at ' + company):
            title = title[:-len(company)-4]
    elif kind == '4dayweek':
        loc = clean([x.get('country') or x.get('continent') for x in r.get('locations', [])])
    elif kind == 'working-nomads':
        loc = clean(r.get('location') or r.get('location_text'))
    if source['store_body'] and not link:
        link = http_url(r.get('applicationLink') or r.get('applyUrl') or r.get('apply_url') or r.get('application_url'))
    if not link:
        raise InvalidLink
    if not title:
        raise ValueError('job missing a title')
    if kind == 'remote-impact':
        verification = r['_remote_impact'].get('verification') or {}
        status = verification.get('status') if isinstance(verification, dict) else verification
        if str(status).lower() in ('closed', 'inactive', 'expired', 'filled', 'verified_closed', 'confirmed_closed'):
            return None
    expiry = date(r.get('expiryDate') or r.get('expires_at'))
    if expiry and datetime.fromisoformat(expiry) < datetime.now(timezone.utc):
        return None

    # Metadata-only feeds never contribute an excerpt, location, or inferred pay.
    pay, summary, posted_band = '', '', None
    flags = {}
    if source['store_body']:
        extras = [clean(v) for v in r.get('pay_texts', [])]
        extras.extend(clean(r.get(k)) for k in ('summary', 'excerpt', 'jobExcerpt', 'descriptionHtml', 'content_text'))
        if source.get('excerpt_chars'):
            body = body[:source['excerpt_chars']]
            extras = []
        # Preserve warning flags rather than storing the full posting. Respect
        # provider restrictions on body access and excerpt length above.
        context = ' '.join(' '.join([body, *extras, clean(r.get('salary')), clean(r.get('salary_description'))]).casefold().split())
        if conditions.RESIDENCY.search(context):
            flags['residency_note'] = True
        if conditions.OFFICE_TEXT.search(context):
            flags['office_note'] = True
        if conditions.MARKET_TEXT.search(context):
            flags['market_note'] = True
        try:
            band = payfields.extract(kind, r, raw_title, body[:40000], [x[:30000] for x in extras])
            pay = pay_text(band)
            if pay and ('market_note' in flags or conditions.multiple_rates(context[:60000])):
                flags['market_note'] = True
                flags['pay_market'] = 'Check which published rate applies to your location'
            if pay and band:
                # Keep a single base range with its original unit. Never collapse
                # multiple markets, an estimate or a bonus into guaranteed pay.
                base = [b for b in payfields.unpack(band.quote) or [band] if not b.basis]
                posted_band = {}
                if len(base) == 1 and not base[0].market and base[0].qualifier != 'flexible':
                    b = base[0]
                    posted_band = dict(low=b.low, high=b.high, currency=b.currency, period=b.period)
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            # Missing or malformed salary metadata should not drop the posting.
            pass
        if workplace and workplace.casefold() not in loc.casefold():
            loc = clean([loc, workplace])
        if kind == 'himalayas' and r.get('timezoneRestrictions'):
            loc = clean([loc, 'Time zones ' + clean(r['timezoneRestrictions'])])
        summary = ' '.join(body.split())[:source.get('excerpt_chars', 1200)]
    else:
        loc = employment = ''
    contract = re.search(r'\b(freelanc(?:e|er|ing)|contract(?:or)?|project[ -]based|short[ -]term|fixed[ -]term)\b',
                         ' '.join((employment, title)), re.I)
    return dict(title=title[:300], company=company[:200], location=loc[:400], url=link,
                summary=summary, kind='gig' if contract else 'job', published=posted or '', pay=pay,
                source=source['id'], stale=False, credit=source['attribution'], posted_band=posted_band,
                credit_url=source.get('attribution_url') or link, **flags)


def pay_text(band):
    """Format published amounts without converting currencies, rates or regions."""
    if not band:
        return ''
    labels = []
    for value in sorted(payfields.unpack(band.quote) or [band],key=lambda b: bool(b.basis)):
        if value.basis in ('benefit', 'bonus'):
            continue
        if value.quote and not value.quote.lstrip().startswith('{'):
            label = ' '.join(clean(value.quote).split())
        else:
            low = format(value.low, ',.2f').rstrip('0').rstrip('.') if value.low else ''
            high = format(value.high, ',.2f').rstrip('0').rstrip('.') if value.high else ''
            if not low:
                amount = 'up to ' + high
            elif not high:
                amount = 'from ' + low
            else:
                amount = low if low == high else low + '–' + high
            label = ' '.join(filter(None, [value.currency, amount, value.period]))
        label = re.sub(r'\s*\{"salaryMin".*\}$', '', label)
        for char in '€£–—':
            label = label.replace(char.encode().decode('latin1'), char)
        if value.market:
            label = clean(value.market) + ' · ' + label
        basis={'equitycashvalue':'equity','equitypercentage':'equity'}.get(value.basis,value.basis)
        if basis and basis.casefold() not in label.casefold():
            label += ' (' + basis.upper() + ')'
        if label not in labels:
            labels.append(label)
    return ' · '.join(labels)[:500]


def decode(source, raw, headers):
    """Return independent listings, completeness, and error categories only."""
    errors = []
    rows, complete = rows_for(source, raw, errors)
    if re.search(r'rel="?next', headers.get('Link', ''), re.I):
        complete = False
    records = {}
    for index, row in enumerate(rows):
        with row_guard(errors, index):
            item = normalize(source, row)
            if item:
                records.setdefault(canonical(item['url']), item)
    return list(records.values()), complete and not errors, errors
