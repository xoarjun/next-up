"""Source salary adapters. Keep evidence and its currency, bounds and interval together."""
import json
import re
from dataclasses import asdict, replace

from .payparse import Band, currency_code, find_band, number


def first(row, *keys):
    return next((row[k] for k in keys if row.get(k) not in (None, '')), None)


def numeric(row, low_key, high_key, cur=None, unit=None, *, divisor=1, quote=None):
    low, high = number(row.get(low_key)), number(row.get(high_key))
    if low is None and high is None:
        return None
    if not quote:
        evidence = {k: row[k] for k in (low_key, high_key) if row.get(k) is not None}
        if cur:
            evidence['currency'] = cur
        if unit:
            evidence['period'] = unit
        quote = json.dumps(evidence, ensure_ascii=False)
    if divisor != 1:
        low = low / divisor if low else None
        high = high / divisor if high else None
    return Band(low, high, cur, unit, quote)


def packed(bands):
    if not bands:
        return None
    first_band = next((band for band in bands if not band.basis), bands[0])
    if len(bands) == 1 and not first_band.market:
        return first_band
    raw = json.dumps({'pay_components': [asdict(b) for b in bands]}, ensure_ascii=False)
    return replace(first_band, quote=raw)


def unpack(raw):
    if isinstance(raw, str) and raw.startswith('{"pay_components":'):
        return [Band(**p) for p in json.loads(raw)['pay_components']]
    return []


def ats_pay(kind, row):
    """Preserve individual numeric bounds and markets from each structured tier."""
    if kind == 'ashby' and isinstance(row.get('compensation'), dict):
        comp = row['compensation']
        tiers = comp.get('compensationTiers') or []
        bands = []
        for tier in tiers or [{'components': comp.get('summaryComponents') or []}]:
            for part in tier.get('components') or []:
                label = part.get('summary') or tier.get('tierSummary')
                band = numeric(part, 'minValue','maxValue', part.get('currencyCode'), part.get('interval'), quote=label)
                if band:
                    basis = None if part.get('compensationType') == 'Salary' else (part.get('compensationType') or 'variable').lower()
                    if re.search(r'\bOTE\b|on.target earnings', label or '', re.I):
                        basis = 'ote'
                    bands.append(replace(band, market=tier.get('title'), basis=basis))
        if bands:
            return packed(bands)
        if tiers and comp.get('summaryComponents'):
            return ats_pay(kind, dict(row, compensation=dict(comp, compensationTiers=[])))
        summary = first(comp, 'scrapeableCompensationSalarySummary', 'compensationTierSummary')
        return find_band(summary)
    if kind == 'greenhouse':
        bands = []
        for entry in row.get('pay_input_ranges') or []:
            band = numeric(entry, 'min_cents', 'max_cents', entry.get('currency_type'), entry.get('interval'), divisor=100,
                           quote=json.dumps(entry, ensure_ascii=False))
            if band:
                bands.append(replace(band, market=entry.get('title') or entry.get('location')))
        if bands:
            return packed(bands)
        meta = {str(m.get('name','')).lower(): m.get('value') for m in row.get('metadata') or []}
        labelled = {re.sub(r'[ _-]', '', k): v for k,v in meta.items() if 'salary' in k or 'pay' in k}
        band = numeric(labelled, 'salarymin','salarymax', labelled.get('salarycurrency'), labelled.get('salaryperiod'))
        if band:
            return band
        for name,value in meta.items():
            if re.search(r'salary|compensation|pay (?:range|band|rate)', name) and isinstance(value, str):
                band = find_band(value, currency=labelled.get('salarycurrency'), period=labelled.get('salaryperiod'))
                if band:
                    return band
    if isinstance(row.get('salaryRange'), dict):
        sal = row['salaryRange']
        return numeric(sal, 'min', 'max', sal.get('currency'), sal.get('interval'))
    for key in ('salary', 'compensation'):
        sal = row.get(key)
        if isinstance(sal, dict):
            for low, high in [('salary_from','salary_to'), ('min','max'), ('minValue','maxValue')]:
                band = numeric(sal, low, high, first(sal, 'salary_currency','currency','currencyCode'),
                               first(sal, 'salary_period','period','interval'))
                if band:
                    return band


def extract(kind, row, title, body, extra_text):
    data = row.get('_remote_impact') or row
    cur = first(data, 'salary_currency', 'salaryCurrency', 'currency')
    unit = first(data, 'salary_period', 'salaryPeriod')
    low = next((k for k in ('salary_min','salaryMin','minSalary','annualSalaryMin') if number(data.get(k))), 'salary_min')
    high = next((k for k in ('salary_max','salaryMax','maxSalary','annualSalaryMax') if number(data.get(k))), 'salary_max')
    if low == 'annualSalaryMin' or high == 'annualSalaryMax':
        unit = unit or 'annual'
    band = ats_pay(kind, row)
    if not band:
        band = numeric(data, low, high, cur, unit, divisor=100 if kind == '4dayweek' else 1)
    if band and kind == 'remote-ok':
        band = replace(band, currency=band.currency or 'USD', period=band.period or 'year')
    if band and kind == 'himalayas':
        band = replace(band, period=band.period or 'annual')

    posting = '\n'.join(dict.fromkeys(filter(None, [body, *extra_text])))
    field_band = None
    for key in ('salary', 'salary_description', 'salary_range', 'compensationTierSummary', 'compensation', 'salaryRange'):
        value = row.get(key)
        if isinstance(value, (str,int,float)) and value:
            field_band = find_band(str(value), currency=cur, period=unit, posting=posting)
            if field_band:
                if kind != 'github':
                    field_band = replace(field_band, quote=str(value))
                break
    band = band or field_band
    source_band = band
    # A title is always read in its original form, even when published as "Role at Employer (pay)".
    title_band = find_band(title, context='title', currency=cur, period=unit, posting=posting)
    if not band and title_band:
        band = title_band
    # Descriptions can label a structured range as OTE or quote the actual unit
    # behind an aggregator's estimated annual or hourly earnings.
    if (not band or not band.currency or not band.period or band.basis or kind == 'remotive' or
            re.search(r'\bOTE\b|on.target earnings|total cash compensation', posting, re.I)):
        text_band = find_band(posting, context='body', currency=cur, period=unit)
        explicit_rate = (kind == 'remotive' and text_band and text_band.period in
                         ('hour','hr','word','100 words','task','article') and not text_band.basis)
        # Job boards sometimes put the OTE in structured salary fields while
        # explicitly itemizing a smaller base in the posting.
        explicit_base = False
        if band and text_band and not text_band.basis:
            start = posting.find(text_band.quote)
            explicit_base = (re.search(r'\bbase (?:pay|salary)(?: range)?[^.;]{0,30}$',
                                       posting[max(0, start-70):start], re.I) and
                             re.search(r'\bOTE\b|on.target earnings', posting, re.I))
        if text_band and (not band or explicit_rate or explicit_base):
            band = text_band
        elif text_band and band:
            if (text_band.low, text_band.high) == (band.low, band.high):
                band = replace(band, currency=band.currency or text_band.currency, period=band.period or text_band.period,
                               basis=band.basis or text_band.basis,
                               quote=text_band.quote if not band.currency or text_band.basis else band.quote)
            elif (kind == 'really-remote' and text_band.period in ('mo','month','monthly') and
                  (text_band.low or 0)*12 == band.low and (text_band.high or 0)*12 == band.high):
                band = text_band
    if band:
        # Keep the original advertised terms as well when the posting qualifies
        # a board estimate or gives a different current regional band.
        if (source_band and source_band.quote != band.quote and
                (source_band.low, source_band.high, source_band.currency, source_band.period) !=
                (band.low, band.high, band.currency, band.period)):
            band = packed([band, *[replace(item, market='Board estimate') for item in (unpack(source_band.quote) or [source_band])]])
        currency = currency_code(band.currency, posting)
        band = replace(band, currency=currency)
    return band
