"""Read a quoted base or contract rate without treating benefits or revenue as pay."""
import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Band:
    low: Optional[float]
    high: Optional[float]
    currency: Optional[str]
    period: Optional[str]
    quote: str
    basis: Optional[str] = None
    market: Optional[str] = None
    qualifier: Optional[str] = None


SYMBOLS = {'$': 'USD', 'US$': 'USD', 'CA$': 'CAD', 'C$': 'CAD', 'A$': 'AUD', 'AU$': 'AUD',
           'NZ$': 'NZD', 'S$': 'SGD', 'SG$': 'SGD', 'HK$': 'HKD', 'MX$': 'MXN', 'R$': 'BRL',
           'NT$': 'TWD', 'B$': 'BND', 'J$': 'JMD', 'EC$': 'XCD', 'TT$': 'TTD', 'RD$': 'DOP',
           'ZŁ': 'PLN', '€': 'EUR', '£': 'GBP', '₹': 'INR', '₱': 'PHP', '₦': 'NGN'}
ISO = r'(?:zł|USD|CAD|AUD|NZD|SGD|HKD|MXN|BRL|TWD|BND|JMD|XCD|TTD|DOP|EUR|GBP|INR|CHF|SEK|NOK|DKK|PLN|CZK|RON|JPY|CNY|PHP|NGN|ZAR|AED|ILS|MYR|IDR|KES|HUF|THB|KRW|VND|ARS|COP|CLP|PEN)'
SYMBOL = '|'.join(map(re.escape, sorted(SYMBOLS, key=len, reverse=True)))
PREFIX = rf'(?:{ISO}[^\S\n]*\$?|{SYMBOL}|[A-Z]{{1,3}}\$)'
NUM = r'\d+(?:[,.]\d+)*'
SCALE = r'(?:[kK]\b|lakhs?\b|crores?\b)'
MONEY = re.compile(
    rf'(?<![\w.,])(?P<cur1>{PREFIX})?\s*(?P<low>{NUM})(?:[^\S\n]*(?P<s1>{SCALE}))?'
    rf'(?:[^\S\n]*(?P<iso1>{ISO})\b)?'
    rf'(?:\s*(?:[–—−-]|to\b|and\b)\s*(?P<cur2>{PREFIX})?\s*(?P<high>{NUM})'
    rf'(?:[^\S\n]*(?P<s2>{SCALE}))?(?:[^\S\n]*(?P<iso2>{ISO})\b)?)?', re.I)
UNIT = re.compile(r'\s*\+?\s*(?:gross\s+)?(?:[/,]\s*|per\s+|an?\s+|for each\s+|paid every\s+)?'
                  r'(?P<unit>hourly|hours?|hrs?|daily|days?|weekly|weeks?|other week|months?|monthly|mo|'
                  r'fortnights?|fortnightly|projects?|milestones?|sprints?|trips?|annum|annual(?:ly)?|years?|yearly|yrs?|retainer|(?:blog )?post|article|(?:100 )?words?|video|task|close)\b', re.I)
PAY = re.compile(r'\b(?:base|salary|salaries|compensation|comp|OTE|commission|pay(?:ing|s)?|paid|earn(?:ings)?|wage|rate|'
                 r'offer|remuneration|full[ -]time|the role|starting point|cash range)\b', re.I)
EXTRAS = re.compile(r'\b(?:bonus|stipend|budget|referral|rewards?|credit|expense|allowance|fund|funding|raised|investors?|revenue|'
                    r'reimbursement|equipment|donations?|spend|valuation|profit|savings?|save|assets|equity)\b', re.I)
AFTER_EXTRA = re.compile(r'\s*(?:(?:monthly|annual|yearly|in|of|as|a|an|for|office|wellness|work.from.home|'
                         r'work|remote|wfh|self.development|professional|education|travel|productivity|home|'
                         r'certification|referral|cash|training|stock|AI|tools?|team|lunch|one.time)\s+){0,5}'
                         r'(?:bonus|allowance|stipend|budget|equity|revenue|equipment|in funding)\b', re.I)
OTE = re.compile(r'\b(?:OTE|on[ -]target (?:cash )?earnings?)\b', re.I)
TOTAL = re.compile(r'\b(?:base(?: salary)?\s*\+\s*(?:bonus|variable)|total (?:cash earnings|(?:cash )?compensation)|'
                   r'inclusive of base and commission)\b', re.I)
CURRENCY_NAMES = {'Canadian dollars': 'CAD', 'Australian dollars': 'AUD', 'New Zealand dollars': 'NZD',
                  'Singapore dollars': 'SGD', 'Hong Kong dollars': 'HKD', 'US dollars': 'USD',
                  'Brazilian reais': 'BRL', 'Mexican pesos': 'MXN', 'euros': 'EUR', 'pounds sterling': 'GBP'}


def currency_code(raw, posting=''):
    name = (raw or '').upper().strip()
    if name == '$':
        # A pay declaration elsewhere in the posting can qualify an unmarked dollar.
        # Unrelated currencies, such as an Austrian minimum alongside US pay, cannot.
        declaration = rf'\b(?:in|currency(?: is)?|amounts? (?:are )?in|paid in|denominated in)\s*[:=]?\s*({ISO})\b'
        salary_context = ' '.join(s for s in re.split(r'[;\n]|\.\s', posting) if not BENEFIT.search(s))
        hints = {hint.upper() for hint in re.findall(declaration, salary_context, re.I)}
        hints.update(code for phrase, code in CURRENCY_NAMES.items() if phrase.casefold() in salary_context.casefold())
        if re.search(r'\b(?:CAD/USD|USD/CAD)\b', posting, re.I):
            return None
        if hints:
            return next(iter(hints)) if len(hints) == 1 else None
    return SYMBOLS.get(name, name.rstrip('$').strip()) or None


def amount(raw, scale=None):
    if raw is None:
        return None
    raw = str(raw).strip()
    # Accept both 125,250.00 and 125.250,00. In k notation a short comma fraction is decimal.
    if not scale and not raw.startswith('0.') and re.fullmatch(r'\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?', raw):
        raw = raw.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'\d+,\d{1,2}', raw):
        raw = raw.replace(',', '.')
    else:
        raw = raw.replace(',', '')
    try:
        value = float(raw) * {'k': 1000, 'lakh': 100000, 'crore': 10000000}.get((scale or '').lower().rstrip('s'), 1)
        if 0 < value < 1e12:
            return int(value) if value.is_integer() else value
    except ValueError:
        pass
    return None


def number(value):
    if type(value) in (int, float):
        return value if 0 < value < 1e12 else None
    match = re.fullmatch(rf'({NUM})\s*({SCALE})?', str(value), re.I)
    return amount(*match.groups()) if match else None


FLEXIBLE = re.compile(r'anticipated|indicative|flexible (?:salary|range)|may be higher|additional flexibility|'
                      r'flexibility for exceptional|above (?:this|the) range', re.I)
BENEFIT = re.compile(r'401\s*\(?k\)?|pension match|retirement match|family[- ]building benefit|reimburs\w*|allowance|stipend', re.I)

def candidates(text, *, context='field', currency=None, period=None, posting=''):
    """Prefer a role's base figure to an explicitly variable-only amount."""
    if not text:
        return None
    # Remote OK includes UTF-8 punctuation decoded as Latin-1. Keep source offsets for quotes.
    repaired = text
    for char in '€£–—':
        broken = char.encode().decode('latin1')
        repaired = repaired.replace(broken, char + ' ' * (len(broken) - 1))
    for m in MONEY.finditer(repaired):
        markers = [m[k] for k in ('cur1', 'iso1', 'cur2', 'iso2') if m[k]]
        before = repaired[:m.start()].rstrip()
        near = before[-200:]
        tail = repaired[m.end():]
        unit = UNIT.match(tail)
        if not markers:
            # Keep bare numbers confined to an explicit numeric salary field or pay label.
            if not (context == 'field' and not before or re.search(r'\b(?:salary|pay|compensation)(?: range)?\s*[:=]\s*$', near, re.I)):
                continue
        if re.match(r'(?:[mbt]\b|\s*(?:million|billion|trillion)\b|[%/](?:[\d%]))', tail, re.I):
            continue
        explicit = {currency_code(x) for x in markers if x != '$'}
        if len(explicit) > 1:
            continue
        cur = next(iter(explicit), None) or currency_code(currency or ('$' if markers else ''), posting or text)
        parenthetical = re.match(rf'\s*\(({ISO})\)', tail, re.I)
        if parenthetical and not explicit:
            cur = currency_code(parenthetical[1])
        if re.match(rf'/(?:{ISO})\b', tail, re.I):
            cur = None  # A dual-currency range needs the applicable market.
        low, high = amount(m['low'], m['s1']), amount(m['high'], m['s2'])
        if not low:
            continue
        if high and not m['s1'] and low < 1000:
            if m['s2']:
                low = amount(m['low'], m['s2'])
            elif high >= 10000 and len(m['high'].split(',')[0]) <= 3:
                low *= 1000  # $55–65,000
        if high and high < low:
            continue
        # A neighboring percentage, bonus or budget can occur in a real pay paragraph.
        phrase = re.split(r'[;!?]|(?<!\d)\.\s|\n\s*\n', near)[-1]
        labels = list(PAY.finditer(near))
        exclusions = list(EXTRAS.finditer(near))
        pay_last = labels[-1].end() if labels else -1
        extra_last = exclusions[-1].end() if exclusions else -1
        suffix = re.split(r'[;!?\n]|(?<!\d)\.\s', tail, maxsplit=1)[0]
        # A nearby benefit can qualify its own amount, without swallowing a later base offer.
        benefit_prefix = BENEFIT.search(phrase)
        after_unit = tail[unit.end():] if unit else tail
        benefit = ((benefit_prefix and not PAY.search(phrase[benefit_prefix.end():])) or
                   re.match(r'\s*(?:as (?:a |an )?|(?:in|for) )?(?:401\s*\(?k\)?|travel reimbursement|pension match)', after_unit, re.I) or
                   AFTER_EXTRA.match(after_unit))
        if benefit and markers:
            basis = 'bonus' if re.match(r'\s*(?:annual |yearly )?(?:bonus|commission)\b', after_unit, re.I) else 'benefit'
            end = m.end() + (unit.end() if unit else 0)
            yield -1, Band(low, high or low, cur, unit['unit'] if unit else period,
                           text[max(0, len(before) - len(phrase)):end + len(after_unit.split('\n')[0][:60])].strip(), basis)
            continue
        if context == 'title' and re.search(r'\b(?:joining|referral|sign.on|sign.up) (?:rewards?|bonus)\b[^|]*$', near, re.I):
            continue
        if context == 'body':
            if extra_last > pay_last and extra_last > len(near) - 55 and not re.match(r'\s*(?:USD\s*)?base salary', tail, re.I):
                continue
            if not (high or unit or pay_last >= 0 or (low >= 10000 and not before and not tail.strip(' .)')) or re.match(r'\s*(?:base|cash|salary)\b', tail, re.I)):
                continue
            if re.match(r'\s*(?:in (?:ad spend|fees)|(?:per|a) (?:client|customer)|in cash directly)', tail, re.I):
                continue
        prefix_unit = re.search(r'\b(hourly|monthly|annual|weekly)\b[^.;\n]{0,35}$', near, re.I)
        unit_name = unit['unit'].lower() if unit else period or (prefix_unit[1].lower() if prefix_unit else None)
        unknown_unit = re.match(r'\s*(?:per\s+|/\s*)([a-z]+)\b', tail, re.I)
        if not unit_name and unknown_unit:
            unit_name = unknown_unit[1].lower()
        bound = re.search(r'\b(up to|maximum|max|at most|from|minimum(?: starting point for this role is)?|starting (?:at|with)|start(?:ing)? (?:base )?(?:salary|pay|rate)(?: (?:is|of|at))?|at least)\s*$', near, re.I)
        if high is None:
            if bound and bound[1].lower() in ('up to', 'maximum', 'max', 'at most'):
                low, high = None, low
            elif not bound and not re.match(r'\s*\+(?!\s*(?:equity|stock|bonus|commission|\$))', tail, re.I):
                high = low
        end = m.end() + (unit.end() if unit else 0)
        start = m.start() + len(m[0]) - len(m[0].lstrip())
        if bound:
            start = len(before) - len(bound[0])
        evidence = text[start:end].strip()
        basis = None
        preceding = before[-500:]
        ote_table = re.search(r'\bOTE\s*\([^)]*\) salary ranges?\s*:[^;!?]*$', preceding, re.I)
        ote_definition = re.search(r'the range provided is the role.s on.target earnings[^.]*\.\s*annual salary\s*:\s*$', preceding, re.I)
        if OTE.search(phrase) or ote_table or ote_definition or re.match(r'\s*[(]?OTE\b', tail, re.I):
            basis = 'ote'
        total_definition = re.search(r'amount listed below is the total target cash compensation', before, re.I)
        if not basis and (total_definition or TOTAL.search(near) or TOTAL.match(tail.lstrip(' ,'))):
            basis = 'total'
        if re.search(r'\bcommission\b\W*$', near, re.I) or re.match(r'\s*per close\b', tail, re.I):
            basis = 'commission'
        if (re.search(r'\bbase(?: pay| salary)?(?: range)?\s*[:=]?\s*$', phrase, re.I) or
                re.match(r'\s*base\b', tail, re.I)):
            basis = None
        # Prefer the contractual unit to an illustrative hourly equivalent.
        exact_rate = bool(re.search(r'\b(?:rate of pay is|initial compensation is(?: up to)?)\s*$', near, re.I))
        base_label = re.search(r'\bbase (?:salary|pay)\b[^.;]{0,40}$', phrase, re.I)
        rank = (8 * int(exact_rate) + (0 if basis else 10) + int(bool(unit))
                + 2 * int(bool(labels)) + 4 * int(bool(base_label)))
        if unit and unit_name == 'close' and basis == 'commission':
            rank += 12
        # Copy the original qualifier as evidence. It never increases the numeric base.
        qualifier = re.match(r'\s*(?:\+\s*(?:equity|stock(?: options)?)|OTE\b|base\b)', tail[(unit.end() if unit else 0):], re.I)
        if qualifier:
            evidence = text[start:end + qualifier.end()].strip()
        qualifier = 'flexible' if FLEXIBLE.search(phrase + ' ' + suffix[:100]) else None
        if bound and low is not None and high is None:
            qualifier = 'starting'
        yield rank, Band(low, high, cur, unit_name, evidence, basis, None, qualifier)


def find_band(text, **kwargs):
    return max(((r, b) for r, b in candidates(text, **kwargs) if r >= 0),
               default=(None, None), key=lambda pair: pair[0])[1]


def components(text, **kwargs):
    return [b for _, b in candidates(text, **kwargs)]
