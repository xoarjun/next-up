"""Evidence-aware review. A ranking is not verified eligibility, an offer or a deadline."""
import hashlib, re
from datetime import date
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from collector.payparse import components

def norm(s):
    return ' '.join(str(s or '').casefold().split())

def ident(r):
    raw=str(r.get('url','')).strip()
    try:
        u=urlsplit(raw)
        if u.scheme in ('http','https') and u.hostname and not u.username:
            extra=urlencode(sorted((k,v) for k,v in parse_qsl(u.query) if not k.lower().startswith(('utm_','referrer','gh_src','tracking'))))
            raw=urlunsplit(('https',u.netloc.lower(),u.path.rstrip('/'),extra,u.fragment))
        else: raw=''
    except ValueError: raw=''
    if not raw: raw=' '.join(norm(r.get(k)) for k in ('title','company','location','source'))
    return hashlib.sha256(raw.encode()).hexdigest()[:12]

def firm(s):
    return re.sub(r'[^a-z0-9]+','',re.sub(r' (inc|llc|ltd|limited|corp|gmbh)\.?$','',norm(s)))

def safe(s):
    try:
        u=urlsplit(str(s or ''))
        return u.scheme=='https' and u.hostname and not u.username and not u.password and not re.search(r'[\s\\<>]',s)
    except ValueError:return False

def hits(phrases,s):
    return [v for v in phrases if re.search(r'(?<!\w)'+re.escape(norm(v))+r'(?!\w)',s)]
def number(n):
    try:
        n=float(n)
        return n if 0<n<1e10 else None
    except (ValueError,TypeError):return None
def verified_money(s):
    return bool(re.search(r'(?i)(?:[$£€₹¥]|(?:USD|NZD|GBP|EUR|ZAR|CAD|AUD|INR|SGD|CHF|DKK|NOK|BRL|JPY|MXN|PLN|SEK|PHP)\s*)\s*[\d.,]+|\d[\d.,]*\s*[kK]?\s*(?:USD|NZD|GBP|EUR|ZAR|CAD|AUD|INR|SGD|CHF|DKK|NOK|BRL|JPY|MXN|PLN|SEK|PHP)\b',s))

COMMISSION=re.compile(r'(?i)\b(?:brief|manage|hire|commission|source|coordinate|oversee|work with|partner with|lead|managing|commissioning|hiring|manages|commissions)\b.{0,75}?\b(?:freelanc(?:er|ers|e)|creative agencies|external (?:agencies|studios|contractors|partners|vendors)|agency partners|production partners|design agencies|outside agencies|video agencies)\b')
RISK=re.compile(r'(?i)\b(?:unpaid (?:trial|test|assignment)|free (?:sample|test project)|commission.only|no base pay|pay to apply|application fee|buy your own equipment|volunteer position|contact (?:me|us) (?:on|via) telegram)\b')
SYNC=re.compile(r'(?i)\b(?:(?:must|mandatory|required|minimum).{0,58}(?:overlap|office attendance|time zone|core hours)|[3-9]\+? (?:hours?|hrs?) (?:of )?overlap|fixed (?:shift|hours)|office (?:only|based))\b')
UNIVERSAL=r'(?:worldwide|work from anywhere|anywhere in the world|globally remote|remote worldwide|global remote)'

OFFICE_TEXT = re.compile(
    r'\b(?:no remote (?:work|option|positions?)|not (?:a |fully )?remote(?: role| position| job)?|'
    r'(?:fully |strictly |100% |is |requires? |must (?:work|be) )(?:on[ -]?site|in[ -]office|in[ -]person|hybrid)|'
    r'(?:on[ -]?site|in[ -]office|in[ -]person|hybrid) (?:role|position|job|only|required|work arrangement)|'
    r'(?:required|mandatory) office attendance|(?:must|required to|expected to) (?:come|go|report|return|commute|work) '
    r'(?:in|to|into|from|at) (?:our |the |an )?(?:[\w-]+ ){0,3}office|'
    r'hybrid (?:team|schedule|arrangement)|days? (?:a |per )?week (?:in|at) (?:the |our )?office)\b')
RESIDENCY = re.compile(
    r'\b(?:must (?:currently )?(?:live|reside|be (?:located|based|resident|a resident)) (?:in|within|of)|'
    r'(?:work|role|job) (?:must|can only) be (?:performed|done|based) (?:in|from)|'
    r'(?:can|will|are) only (?:hire|accept|consider|hiring) (?:\w+ ){0,3}(?:in|from)|'
    r'(?:open|available|restricted|limited) (?:only )?to (?:residents|applicants|candidates) (?:of|in|from)|'
    r'(?:applicants?|candidates?|residents?) (?:based |located )?(?:in|from) [^.;\n]{1,45} only|'
    r'(?:us|usa|united states|uk|canada|europe|india|u\.s\.)[ -]only|'
    r'citizens? only|citizenship (?:is )?required|must (?:be|hold|have) (?:a |an )?(?:[\w.-]+ ){0,3}(?:citizen|citizenship)|'
    r'(?:work (?:permit|authorization|authorisation)|right to work) (?:in|for))\b')
MARKET_TEXT = re.compile(r'\b(?:depends? on (?:your )?location|based on (?:your )?(?:geo(?:graphic)? )?location|'
                         r'location[- ]based (?:pay|salary|compensation)|varies by (?:location|region|country)|'
                         r'(?:salary|pay|compensation) (?:range )?(?:for|in) (?:the )?(?:us|u\.s\.|united states|canada|uk))\b')

def advertised_range(row, pay, currency, gig):
    """Read one explicit pay range. Bare dollars, blended bands and estimates need review."""
    if not pay or re.search(r'\b(?:ote|estimate[d]?|commission|on.target earnings|equity|bonus|total compensation)\b',pay,re.I):
        return None
    if '$' in pay and not re.search(r'\b(?:'+re.escape(currency)+r'\b|(?:US|CA|AU|NZ|HK|SG)\$)',pay,re.I):
        return None
    band = row.get('posted_band')
    if band is None:
        # Manual entries and older caches only carry the displayed salary.
        parts = components(pay)
        if len(parts)!=1 or parts[0].basis or parts[0].qualifier=='flexible':
            return None
        b=parts[0]
        band=dict(currency=b.currency, period=b.period, low=b.low, high=b.high)
    if not band or norm(band.get('currency'))!=currency.casefold():
        return None
    units=('hour','hours','hourly','hr','hrs') if gig else ('year','years','yearly','yr','yrs','annum','annual','annually')
    if norm(band.get('period')) not in units:
        return None
    low,high=number(band.get('low')),number(band.get('high'))
    if low and high and low>high:
        return None
    return low,high

def floor_check(r, p, pay, gig, effective, specific_market):
    """Only mark a floor met with comparable evidence. A gross rate cannot prove a net rate."""
    floor=number(p.get('minimum_gig_hourly' if gig else 'minimum_annual'))
    if not floor:
        return '', ''
    checked=effective if gig else number(r.get('annual_low'))
    if checked is not None and r.get('market_confirmed') is True and norm(r.get('currency'))==norm(p['currency']):
        return ('hold','Below chosen floor') if checked<floor else ('pass','')
    band=advertised_range(r,pay,p['currency'],gig)
    if not band or specific_market:
        return 'review','Verify net hourly pay' if gig else 'Verify annual pay, currency and market'
    low,high=band
    if high and high<floor:
        return 'hold','Below chosen floor'
    if gig:
        return 'review','Verify net hourly pay after fees and expenses'
    if not low or low<floor:
        return 'review','Confirm an offer at or above your minimum'
    return 'pass',''

def prep(rows,p,catalog,now):
    companies={firm(r['name']):r for r in catalog if r['type']=='employer' and firm(r['name'])}
    byroute={r['route']:r for r in companies.values() if r.get('route')}
    previous={}
    for r in rows:
        if r.get('pay') and verified_money(str(r['pay'])) and not r.get('stale') and safe(r.get('url')) and r.get('company'):
            previous.setdefault((firm(r['company']),norm(r['title'])),[]).append(r)
    out=[]
    for orig in rows:
        r=dict(orig); r['id']=ident(r)
        title=norm(r['title']);company=firm(r.get('company'))
        matched=byroute.get(r.get('source')) or companies.get(company,{})
        review=r.get('review') if isinstance(r.get('review'),dict) else {}
        loc=norm(r.get('location'));desc=norm(r.get('summary'));full=title+' '+desc
        gig=r['kind']=='gig'
        proof=[]
        for x in p.get('proof',[]):
            if isinstance(x,dict) and x.get('label') and hits(x.get('terms',[]),full):
                proof.append(dict(label=x['label'],url=x.get('url') if safe(x.get('url')) else ''))
        roles=hits(p['roles'],title)
        skills=hits(p['skills'],full)
        avoid=hits(p['exclude_titles'],title)
        if any(norm(x) in ('intern','internship','internships','interns') for x in p['exclude_titles']) and re.search(r'\bintern(?:ship)?s?\b',title):
            avoid=['internship']
        location=hits(p['home_terms'],loc)
        globe=bool(re.search(UNIVERSAL,loc))
        excluded=any(re.search(r"\b(?:except(?: for)?|exclud(?:e|es|ing)|not (?:available |open |hiring )?(?:to |in |from )?|cannot hire (?:in |from )?|outside (?:of )?|no applicants (?:from )?)\b[^.;\n]{0,45}?(?<!\w)"+re.escape(norm(term))+r"(?!\w)",loc+' ; '+desc) or
                     re.search(r"(?<!\w)"+re.escape(norm(term))+r"(?!\w)(?: residents| applicants)? (?:are |is )?(?:excluded|ineligible|not (?:eligible|supported|accepted))\b",loc+' ; '+desc)
                     for term in p['home_terms'])
        if excluded:globe=False;location=[]
        remote=bool(globe or re.search(r'\b(remote|distributed|work from home|anywhere)\b',loc+' '+title))
        office=bool(re.search(r'\b(on.site|onsite|hybrid|in.office|in.person|not remote)\b',loc+' '+title))
        office_note=bool(OFFICE_TEXT.search(desc))
        residency=bool(RESIDENCY.search(desc))
        sync=bool(SYNC.search(full))
        async_role=bool(re.search(r'\basync(?:hronous(?:ly)?)?\b',full)) and not re.search(r'\b(?:non-|not |no )async',full)
        async_company=matched.get('async_policy')=='async'
        async_mode='Role mentions async' if async_role else 'Async employer' if async_company else ''
        pay=str(r.get('pay') or '').strip()
        if not verified_money(pay) and not (r.get('source')=='manual' and re.search(r'\d',pay)):pay=''
        market=str(r.get('pay_market') or '').strip()
        policy=matched.get('pay_policy','unknown')
        policy_url=matched.get('evidence','')
        if r.get('policy') in ('global','regional','role') and safe(r.get('policy_url')) and r.get('policy_note'):
            policy,policy_url=r['policy'],r['policy_url']
        global_pay=bool(policy=='global' and safe(policy_url))
        if policy=='global' and not global_pay:policy='unknown'
        reasons=[];holds=[]
        if norm(r.get('status')) in ('closed','expired','withdrawn','filled','hold','removed'):holds.append('Closed or on hold')
        if excluded:holds.append('Possible exclusion of your location')
        if avoid:holds.append('Excluded title')
        if r.get('stale') or r.get('gone'):holds.append('Check if still open')
        if r.get('status') in ('pending','partial','unverified') or r.get('needs_detail'):holds.append('Details pending')
        if not safe(r.get('url')):holds.append('Check original link')
        if RISK.search(full) or r.get('safety')=='hold':holds.append('Safety review')
        if p['remote_only'] and office:holds.append('Office requirement')
        if not office and office_note:reasons.append('Check office requirement in description')
        if residency:reasons.append('Check residency requirement in description')
        if p['remote_only'] and not remote and not office:reasons.append('Remote status unclear')
        if sync:reasons.append('Check required hours')
        if not globe and not location:reasons.append('Confirm hiring region')
        if not pay:
            reasons.append('Verify pay')
            if gig and not p['allow_unpriced_gigs']:holds.append('Unpriced gig')
            if not gig and (p['unpriced_jobs']=='exclude' or (p['unpriced_jobs']=='global' and not global_pay)):
                holds.append('Outside pay preferences')
        date_due=''
        if r.get('deadline') and r.get('deadline_verified') is True:
            try:
                dd=date.fromisoformat(r['deadline'])
                date_due=dd.isoformat()
                if date_due<now[:10]:holds.append('Deadline passed')
            except (TypeError,ValueError):pass
        effective=None
        if gig:
            fee=number(r.get('fee_total'));hours=number(r.get('total_hours'))
            costs=r.get('expenses');pc=r.get('fee_percent')
            try:
                if fee and hours and costs is not None and pc is not None and 0<=float(pc)<=100 and 0<=float(costs)<1e10:
                    effective=round((fee*(1-float(pc)/100)-float(costs))/hours,2)
            except (ValueError,TypeError):pass
        pay_state,reason=floor_check(r,p,pay,gig,effective,
            bool(market or policy=='regional' or MARKET_TEXT.search(desc+' '+norm(pay))))
        if reason:
            (holds if pay_state=='hold' else reasons).append(reason)
        skill_only=not p['roles'] and len(p['skills'])==1 and bool(skills)
        target=bool(roles or len(skills)>=2 or skill_only or r.get('source')=='manual' or r.get('relevant') is True)
        pitch=bool((r.get('location_exception') is True or re.search(r'\b(?:only|restricted to|must (?:live|be)|residents? of)\b',loc) and not location and p['home_terms']) and not office)
        if pitch and (not p['allow_location_pitches'] or sync or r.get('safety')=='hold'):holds.append('Location or schedule restriction')
        if office or sync:async_mode='Verify attendance' if office else 'Check hours'
        score=(6 if roles else 0)+min(len(skills),4)+int(bool(location or globe))*2+int(remote)+int(bool(pay))+int(global_pay)+int(p['prefer_async'] and (async_role or async_company))*2+int(bool(proof))*2-min(3,len(reasons))
        if not target:holds.append('Other duties')
        category='hold' if holds else 'pitch' if pitch else 'match'
        if category!='hold' and (pay_state=='review' or residency or (p['remote_only'] and office_note)):
            category='check'
        if category=='match' and p['remote_only'] and not remote and not r.get('remote_confirmed'):category='check'
        if category=='match' and (sync or (not globe and not location and p['home_terms'])):category='check'
        if pay_state=='pass':score+=2
        ref=None
        if not pay:
            if r.get('benchmark') and safe(r.get('benchmark_url')):
                ref=dict(text=r['benchmark'],url=r['benchmark_url'])
            elif company and (company,title) in previous:
                other=next((z for z in previous[company,title] if z['url']!=r.get('url')),None)
                if other: ref=dict(text='Same title elsewhere · '+str(other.get('location') or 'market unknown')+' · '+str(other['pay']),url=other['url'])
        client=''
        if not gig and not r.get('stale'):
            m=COMMISSION.search(str(r.get('summary') or '').replace('\n',' '))
            if m:client=m.group()
        r.update(category=category,score=score,why=list(dict.fromkeys(roles+skills))[:6],checks=holds+reasons,proof=proof[:2],
                 work_mode=async_mode or ('Remote' if remote else ''),global_pay=global_pay,policy=policy,
                 policy_url=policy_url,policy_note=r.get('policy_note') or matched.get('pay') or '',async_url=matched.get('async_url',''),
                 pay=pay,pay_market=market,effective=effective,benchmark_ref=ref,client=client,due=date_due)
        out.append(r)
    out.sort(key=lambda r:(-r['score'],r.get('due') or '9999',r.get('title','').lower()))
    return out
