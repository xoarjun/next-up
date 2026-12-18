"""Validated, local setup choices. The caller holds board.lock() for either write.

A confirmation records the person's own report. Nothing in this module signs in,
requests access, refreshes a feed, or creates a background task.
"""
import ipaddress
import re
from urllib.parse import unquote, urlsplit

import board

_FIELDS = {'version', 'profile', 'account_mode', 'accounts', 'refresh', 'at'}
_CHOICES = ('confirmed', 'later', 'blocked', 'skipped')
_SECRET = re.compile(
    r'(?i)\b(?:password|passwd|passcode|pwd|secret|(?:api|access)[_-]?key|'
    r'(?:access[_-]?|refresh[_-]?|id[_-]?)?token|cookie|authorization|session(?:id)?)\s*[:=]'
    r'|\bbearer\s+\S{10,}|://[^/\s?#]*@'
)
_PRIVATE_LINK = re.compile(
    r'(?i)(?:[?&#;]|^)[^?&#;/=]*(?:auth|token|secret|sign(?:ature)?|sig|password|'
    r'credential|session|cookie|key|jwt|passcode|pwd|code)\s*=|/(?:token|password|session|auth)/'
)


def _text(item, label, limit=199, blank=False):
    if not isinstance(item, str) or len(item) > limit or (not blank and not item.strip()):
        raise ValueError('Check the text for ' + label + '.')
    if _SECRET.search(item) or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]', item):
        raise ValueError('Use plain text without credentials for ' + label + '.')
    return item.strip()


def _proof_url(value):
    value = _text(value, 'work link', 2048, blank=True)
    if not value:
        return ''
    message = 'Use a public HTTPS work link without sign-in details or private keys.'
    try:
        u = urlsplit(value)
        host = (u.hostname or '').lower().rstrip('.')
        port = u.port
    except ValueError:
        raise ValueError(message) from None
    if (not board.ranking.safe(value) or '@' in u.netloc or '%' in host or not host
            or port == 0 or host.endswith(('.local', '.internal', '.localhost'))):
        raise ValueError(message)
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if '.' not in host or host.rsplit('.', 1)[1].isdigit():
            raise ValueError(message)
    else:
        if not address.is_global:
            raise ValueError(message)
    decoded = unquote(unquote(value))
    if _PRIVATE_LINK.search(decoded) or _SECRET.search(decoded):
        raise ValueError(message)
    return value


def _phrases(items, label):
    if not isinstance(items, list):
        raise ValueError('Use a list of phrases for ' + label + '.')
    return [_text(t, label) for t in items]


def _profile(source):
    schema = board.get(board.ROOT / 'profile.example.json')
    if not isinstance(source, dict) or set(source) != set(schema):
        raise ValueError('Provide every profile field, using only fields from profile.example.json.')
    p = dict(source)
    for k, example in schema.items():
        if example is not None and type(p[k]) is not type(example):
            raise ValueError('Check profile field ' + k + '.')
    for k in ('name', 'hours_note', 'timezone', 'currency', 'unpriced_jobs'):
        p[k] = _text(p[k], k, 1000 if k == 'hours_note' else 199, blank=True)
    for k in ('roles', 'skills', 'home_terms', 'exclude_titles', 'gig_queries'):
        p[k] = _phrases(p[k], k)
    for k in ('minimum_annual', 'minimum_gig_hourly'):
        n = p[k]
        if n is not None and (type(n) not in (int, float) or not 0 < n < 1e10):
            raise ValueError('Use a positive number or null for ' + k + '.')
    if p['enabled_routes'] is not None:
        p['enabled_routes'] = _phrases(p['enabled_routes'], 'enabled_routes')
    p['proof'] = []
    for work in source['proof']:
        if (not isinstance(work, dict) or not {'label', 'terms'} <= set(work) <= {'label', 'terms', 'url'}
                or not work['terms']):
            raise ValueError('Work samples need a label, matching terms and an optional public link.')
        item = dict(label=_text(work['label'], 'work sample'), terms=_phrases(work['terms'], 'work sample terms'))
        if 'url' in work:
            item['url'] = _proof_url(work['url'])
        p['proof'].append(item)
    for extra in p['extra_boards']:
        if not isinstance(extra, dict) or not {'kind', 'slug'} <= set(extra) <= {'kind', 'slug', 'name'}:
            raise ValueError('Extra boards need a provider kind, slug and optional name.')
        for value in extra.values():
            _text(value, 'extra board')
    return board.profile(p)


def _validated(data, partial):
    if (not isinstance(data, dict) or set(data) != _FIELDS
            or type(data['version']) is not int or data['version'] != 1):
        raise ValueError('Provide a complete version 1 setup with only the requested fields.')
    profile = _profile(data['profile'])
    mode, account_map = data['account_mode'], data['accounts']
    if mode not in ('skip', 'later', 'choose') and not (partial and mode is None):
        raise ValueError('Choose whether to set up accounts now, later or skip them.')
    if not isinstance(account_map, dict) or (mode != 'choose' and account_map):
        raise ValueError('Only include account choices when selecting individual sources.')
    if mode == 'choose':
        ids = {r['id'] for r in board.public() if r['mode'] == 'account'}
        if not set(account_map) <= ids or any(x not in _CHOICES for x in account_map.values()):
            raise ValueError('Use only listed account sources and their allowed outcomes.')
        if not partial and (set(account_map) != ids or not any(x != 'skipped' for x in account_map.values())):
            raise ValueError('Finish each selected source, choose Later or skip all accounts.')
    refresh = data['refresh']
    if refresh not in ('daily', 'manual') and not (partial and refresh is None):
        raise ValueError('Choose a manual or daily refresh.')
    at = data['at']
    if partial and at is None:
        at = '08:00'
    if not isinstance(at, str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', at):
        raise ValueError('Use a local time in HH:MM format.')
    return dict(version=1, profile=profile, account_mode=mode, accounts=dict(account_map), refresh=refresh, at=at)


def validate(data):
    return _validated(data, partial=False)


def load():
    """Return final preferences, or an incomplete template for an existing profile."""
    profile = board.get(board.D / 'profile.json')
    if profile is None:
        return None
    choices = board.get(board.D / 'setup.json')
    if choices is None:
        return dict(version=1, profile=_profile(profile), account_mode=None,
                    accounts={}, refresh=None, at='08:00')
    if not isinstance(choices, dict) or set(choices) != _FIELDS - {'profile'}:
        raise ValueError('Check your saved setup choices.')
    return validate(dict(choices, profile=profile))


def _draft(data):
    """Remember navigation only in a draft. Existing drafts have no cursor."""
    if not isinstance(data, dict) or 'cursor' not in data:
        return _validated(data, partial=True)
    data = dict(data)
    cursor = data.pop('cursor')
    result = _validated(data, partial=True)
    if (not isinstance(cursor, dict) or set(cursor) not in ({'step'}, {'step', 'sites', 'active'})
            or type(cursor['step']) is not int or not 0 <= cursor['step'] < 5):
        raise ValueError('Check the saved setup step.')
    if 'active' in cursor:
        sites = cursor['sites']
        allowed = {r['id'] for r in board.public() if r['mode'] == 'account'}
        if (cursor['step'] != 2 or result['account_mode'] != 'choose'
                or not isinstance(sites, list) or len(sites) > len(allowed)
                or not all(isinstance(x, str) and x in allowed for x in sites)
                or len(sites) != len(set(sites)) or cursor['active'] not in sites):
            raise ValueError('Check the saved account walkthrough.')
    result['cursor'] = cursor
    return result


def draft():
    data = board.get(board.D / 'setup-draft.json')
    return None if data is None else _draft(data)


def progress(data):
    """A draft never replaces active settings or indicates completion."""
    board.put(board.D / 'setup-draft.json', _draft(data))
    return {'ok': True}


def save(data):
    """Apply a reviewed setup. Restore both settings files if rebuilding fails."""
    setup = validate(data)
    profile = setup.pop('profile')
    target, decisions = board.D / 'profile.json', board.D / 'setup.json'
    previous = {path:board.get(path) for path in (target, decisions)}
    board.init()
    try:
        board.put(target, profile)
        # The dashboard reads these outcomes during the local rebuild.
        board.put(decisions, setup)
        board.rebuild(False)
    except Exception:
        for path, old in previous.items():
            if old is None:
                path.unlink(missing_ok=True)
            else:
                board.put(path, old)
        raise
    (board.D / 'setup-draft.json').unlink(missing_ok=True)
    return dict(ok=True, confirmed=sum(v == 'confirmed' for v in setup['accounts'].values()),
                refresh=setup['refresh'], at=setup['at'])
