"""Next up • local daily collector, review and dashboard. Python 3.9+."""
import csv, datetime as dt, html, json, os, re, sys, time, tempfile, webbrowser, shutil
from pathlib import Path
from contextlib import contextmanager
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import collector, ranking, gig_plan

ROOT=Path(__file__).resolve().parent
D=ROOT/'private'
def get(p,default=None):
    return json.loads(p.read_text(encoding='utf-8-sig')) if p.is_file() else default
def dump(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<','\\u003c').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,encoding='utf-8',delete=False) as f:
        f.write(data if isinstance(data,str) else json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    os.replace(f.name,path)
def now():
    return dt.datetime.now().astimezone().isoformat(timespec='seconds')
def today(p):
    try:
        if p.get('timezone'):return dt.datetime.now(ZoneInfo(p['timezone'])).date().isoformat()
    except (ZoneInfoNotFoundError,ValueError):pass
    return dt.date.today().isoformat()
@contextmanager
def lock():
    D.mkdir(mode=0o700,exist_ok=True)
    f=open(D/'run.lock','a+b')
    f.seek(0)
    try:
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise ValueError('A run is active. Please wait for it to finish.')
    try:yield
    finally:f.close()
def init():
    D.mkdir(mode=0o700,exist_ok=True)
    if not (D/'profile.json').exists():put(D/'profile.json',get(ROOT/'profile.example.json'))
    if not (D/'gigs.csv').exists():put(D/'gigs.csv','title,company,location,url,pay,summary\n')
def profile(v):
    sample=get(ROOT/'profile.example.json')
    if not isinstance(v,dict) or not set(v)<=set(sample):raise ValueError('Use only fields in profile.example.json.')
    p={**sample, **v}
    for field in ['roles','skills','home_terms','exclude_titles','gig_queries']:
        if not isinstance(p[field],list) or not all(isinstance(x,str) and x.strip() and len(x)<200 for x in p[field]):raise ValueError('Use a list of short phrases for '+field)
        p[field]=list(dict.fromkeys(x.strip() for x in p[field]))
    if not p['roles'] and not p['skills']:raise ValueError('Provide at least one role or skill.')
    if p['unpriced_jobs'] not in ('global','include','exclude'):raise ValueError('unpriced_jobs needs global, include or exclude.')
    for f,x in sample.items():
        if x is not None and type(p[f])!=type(x):raise ValueError('Check profile field '+f)
    p['currency']=p['currency'].strip().upper()
    if not re.fullmatch('[A-Z]{3}',p['currency']):raise ValueError('Use a three-letter currency.')
    for k in ('minimum_annual','minimum_gig_hourly'):
        if p[k] is not None:
            p[k]=ranking.number(p[k])
            if not p[k]:raise ValueError('Supply a positive minimum or null.')
    cap=p.get('gig_detail_limit')
    if cap is not None and (type(cap)!=int or cap<0):raise ValueError('Use a whole number or null for gig_detail_limit.')
    for proof in p['proof']:
        if not isinstance(proof,dict) or not proof.get('label') or not isinstance(proof.get('terms'),list) or not all(isinstance(t,str) and t for t in proof['terms']) or (proof.get('url') and not ranking.safe(proof['url'])):raise ValueError('Proof needs label, terms and an optional public HTTPS URL.')
    if len(p['extra_boards'])>60:raise ValueError('Add up to 60 extra boards.')
    known={v['id'] for v in collector.ROUTES}
    for b in p['extra_boards']:known.add(collector.custom_route(b)['id'])
    if p['enabled_routes'] is not None and (not isinstance(p['enabled_routes'],list) or any(x not in known for x in p['enabled_routes'])):raise ValueError('Check enabled_routes against collector/routes.json and any custom IDs.')
    return p

def sampledata():
    p=profile(get(ROOT/'profile.example.json'))
    p.update(home_terms=['europe','uk'],name='Sample',currency='USD')
    def ex(i,title,company,loc,pay,text,**kw):
        return dict(title=title,company=company,location=loc,url='https://example.org/demo/'+str(i),pay=pay,summary=text,
                    source='sample',kind='job' if i<5 else 'gig',published='',**kw)
    rows=[
      ex(1,'Content strategy lead','Canopy Works','Worldwide · remote','USD 105,000–124,000 year','Lead the editorial programme, own positioning and manage external studios. Written, asynchronous reviews.'),
      ex(2,'Head of marketing','Teak Studio','Remote · Europe','','Own brand strategy and storytelling. Weekly team meeting. Check the applicable pay band.',policy='global',policy_note='Illustrative location-independent policy. Confirm role coverage.',policy_url='https://example.org/sample-policy'),
      ex(3,'Creative director','North Pier','US only · Remote','USD 125,000 year','Lead brand strategy across campaigns. Confirm the exception process.',pay_market='US only',location_exception=True),
      ex(4,'Technical writer','Signal Works','Remote','','Turn product research into launch documentation and video production.'),
      ex(5,'Video producer','Studio Nine','Remote · Worldwide','$2,100 fixed','An explainer, captions and cutdowns. Confirm scope and licensing. Sample estimate includes fees and 24 hours.',total_hours=24,fee_percent=10,expenses=30,currency='USD',fee_total=2100,market_confirmed=True),
      ex(6,'Editorial workflow redesign','Pine & Finch','Worldwide · remote','USD 65–85 hourly','Content strategy and automation for a publication. Ask who owns the handoff.'),
      ex(7,'Brand strategist','Orbit Paper','Remote','','Series of three planning workshops. Request the full brief.',needs_detail=True)]
    return dict(demo=True,version='2.2',updated='',profile=p,rows=ranking.prep(rows,p,[],now()),reports=[],tracker={},agenda=[],fresh='',day='')
def public():
    return get(ROOT/'directory/catalog.json',[])
def prep_demo():
    if not public():raise ValueError('Missing directory/catalog.json.')
    put(ROOT/'assets/catalog.js','window.NU_DIRECTORY='+dump(public())+';\n')
    put(ROOT/'assets/example.js','window.NU='+dump(sampledata())+';\n')
    print(ROOT/'Sample.html')
def imported(r):
    if not isinstance(r,dict):raise ValueError('Each listing needs an object.')
    fields='title company location url pay summary kind source published credit credit_url pay_market policy policy_url policy_note benchmark benchmark_url currency status safety deadline detail_checked'.split()
    x={k:str(r.get(k) or '').strip()[:(3600 if k=='summary' else 650)] for k in fields}
    if x['kind'] not in ('job','gig') or not x['title']:raise ValueError('Each listing needs kind (job or gig) and title.')
    if x['url'] and not ranking.safe(x['url']):raise ValueError('Only use a public https link or leave it blank.')
    if 'upwork.com' in x['url'].lower() and not x['detail_checked']:x['needs_detail']=True
    if x['detail_checked']:
        day=today(profile(get(D/'profile.json')))
        if dt.date.fromisoformat(x['detail_checked'])>dt.date.fromisoformat(day):raise ValueError('A detail check cannot be in the future.')
    for k in ('market_confirmed','remote_confirmed','deadline_verified','relevant','needs_detail','location_exception'):
        if type(r.get(k))==bool:x[k]=r[k]
    for k in ('fee_percent','expenses','total_hours','annual_low','fee_total'):
        if k in r and r[k] is not None:
            try:n=float(r[k])
            except (TypeError,ValueError):raise ValueError('Use a number for '+k)
            if not 0<=n<1e10:raise ValueError('Check '+k)
            x[k]=n
    x['source']=x['source'] or 'manual'
    x['imported']=True
    x['seen']=now()
    return x
def decisions(changes):
    saved=get(D/'decisions.json',{})
    if not isinstance(changes,dict):raise ValueError('Use an ID to state mapping.')
    for k,v in changes.items():
        if not re.fullmatch('[a-f0-9]{12}',k) or v not in ('saved','applied','passed','contacted','interview','closed','new','offer'):raise ValueError('Check ID and status.')
        saved[k]=v
    put(D/'decisions.json',saved)

def observations(batch):
    records=get(D/'checks.json',{})
    known={r['id'] for r in public() if r['mode'] not in ('auto','paused')}
    day=today(profile(get(D/'profile.json')))
    if not isinstance(batch,list):raise ValueError('Supply a JSON list of manual source checks.')
    for x in batch:
        if not isinstance(x,dict) or x.get('id') not in known or x.get('result') not in ('found','none','partial','blocked','inactive'):
            raise ValueError('Use an enabled manual source ID and a result from DAILY.md.')
        note=x.get('note','')
        if not isinstance(note,str) or len(note)>200:raise ValueError('Keep the check note under 200 characters.')
        records[x['id']]=dict(day=day,result=x['result'],note=note.strip())
    put(D/'checks.json',records)

def plan(p,rows,cat,day):
    ordinal=dt.date.fromisoformat(day).toordinal()
    records=get(D/'checks.json',{})
    def rotate(lst,c):
        if not lst:return []
        offset=(ordinal*c)%len(lst)
        # Unvisited first, prioritise manual sources and preserve today's worklist.
        order=lst[offset:]+lst[:offset]
        order.sort(key=lambda r:(records.get(r['id'],{}).get('day',''),r['mode']=='review'))
        return order[:c]
    pool=[r for r in cat if r['type']=='employer' and r['mode'] in ('review','manual')]
    dirs=[r for r in cat if r['type']=='directory' and r['mode'] in ('review','manual')]
    boards=[r for r in cat if r['type'] in ('gig','board') and r['mode'] in ('review','manual')]
    previous=get(D/'plan.json',{})
    todo=rotate(pool,6)+rotate(dirs,1)+rotate(boards,3)
    if previous.get('day')==day:
        byid={r['id']:r for r in cat if r['mode'] in ('review','manual')}
        existing=[byid[r['id']] for r in previous.get('manual_checks',[]) if r['id'] in byid]
        if len(existing)==len(todo):todo=existing
    agenda=[{**{k:r.get(k,'') for k in ('name','id','type','url','mode','notes')},'last_check':records.get(r['id'])} for r in todo]
    return dict(day=day,manual_checks=agenda,gigs=gig_plan.build(p,rows,day))

def rebuild(refresh=False):
    p=profile(get(D/'profile.json'))
    day=today(p)
    cat=public()
    if not cat:raise ValueError('Missing directory.')
    data=get(D/'snapshot.json',{'rows':[],'reports':[],'updated':''})
    if refresh:
        public_rows,reports=collector.collect(D/'cache',p['enabled_routes'],p['extra_boards'])
        if not reports and p['enabled_routes']!=[]:raise ValueError('No source reports. Check your plan.')
        data=dict(rows=public_rows,reports=reports,updated=now())
        put(D/'snapshot.json',data)
    choices=get(D/'decisions.json',{})
    history=get(D/'history.json',{})
    rows={}
    for r in data['rows']:
        k=ranking.ident(r)
        if k not in rows or (rows[k].get('stale') and not r.get('stale')):rows[k]=dict(r)
        elif not r.get('stale'):
            if r.get('pay') and not rows[k].get('pay'):
                rows[k]['pay']=r['pay']
                rows[k]['posted_band']=r.get('posted_band')
    with (D/'gigs.csv').open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!='title company location url pay summary'.split():raise ValueError('Check gigs.csv header.')
        for line,r in enumerate(reader,2):
            if None in r or None in r.values():raise ValueError('Check gigs.csv row '+str(line))
            x=imported(dict(r,kind='gig'));rows[ranking.ident(x)]=x
    for k,r in get(D/'inbox.json',{}).items():
        merged=rows.get(k,{}).copy()
        if r.get('pay') or r.get('pay_rechecked'):
            merged.pop('posted_band',None)
        # Never inherit an old market estimate as a posted salary.
        for field,value in r.items():
            if value!='' or field not in merged:merged[field]=value
        if r.get('pay_rechecked') and not r.get('pay'):merged['pay']=''
        rows[k]=merged
    for k,r in get(D/'kept.json',{}).items():
        if choices.get(k,'new')!='new' and k not in rows:
            rows[k]=dict(r,gone=True,stale=True)
    for k,r in rows.items():
        history.setdefault(k,day)
        r['first']=history[k]
        r['decision']=choices.get(k,'new')
        if r.get('imported') and ('upwork.com' in r.get('url','').lower() or r.get('source')=='upwork') and r.get('detail_checked')!=day:
            r['needs_detail']=True
        if r.get('imported') and str(r.get('detail_checked') or r.get('first',''))[:10]<str(dt.date.fromisoformat(day)-dt.timedelta(days=7)):
            r['stale']=True
    ranked=ranking.prep(list(rows.values()),p,cat,day)
    action=plan(p,ranked,cat,day)
    kept={k:r for k,r in rows.items() if choices.get(k,'new')!='new'}
    put(D/'history.json',history)
    put(D/'kept.json',kept)
    put(D/'plan.json',action)
    put(D/'review.json',ranked)
    first=[]
    for k in ['job','gig']:
        available=[r for r in ranked if r['kind']==k and r['decision']=='new' and r['category'] in ('match','pitch')]
        matches=[r for r in available if r['category']=='match'][:3]
        pitches=[r for r in available if r['category']=='pitch']
        if pitches: matches=matches[:2]+pitches[:1]
        first+=matches
    for r in ranked:
        r['pick']=r in first
    setup=get(D/'setup.json',{})
    access={x['id']:setup.get('accounts',{}).get(x['id']) for x in cat if x['mode']=='account' and setup.get('accounts',{}).get(x['id']) in ('confirmed','later','blocked')}
    front=dict(access=access,version='2.2',demo=False,profile={'name':p['name']},updated=now(),fresh=data['updated'],day=day,rows=ranked,reports=data['reports'],
               gig_queries=action['gigs']['queries'],configured=bool(setup and setup.get('refresh') is not None),
               tracker=choices,checks=get(D/'checks.json',{}),agenda=action['manual_checks'],quick=[r['id'] for r in first],pending=len(action['gigs']['pending']))
    issue=[r['id'] for r in data['reports'] if r['status'] not in ('ok','cached')]
    summary=[day+' · Local shortlist','',str(len(rows))+' unique listings. Source warnings: '+(', '.join(issue) or 'none recorded')+'.',
             'Last public run: '+(data['updated'] or 'not run')+'. Check each source timestamp. Confirm live availability and terms.']
    for r in first:
        summary+=['',r['kind'].upper()+' · '+r['id']+' · '+r['title']+' · '+r.get('company',''),r.get('url',''),
                  ('Location exception unconfirmed. ' if r['category']=='pitch' else '')+str(r.get('location',''))+' · '+(r.get('pay') or 'Pay unconfirmed'),
                  'Matches: '+', '.join(r['why'])+'. Verify: '+', '.join(r['checks'] or ['current terms'])+'.']
    for k in ('job','gig'):
        pending=[r for r in ranked if r['kind']==k and r['decision']=='new' and r['category']=='check']
        if pending:
            summary+=['',str(len(pending))+' '+k+' leads need review. Check pay, location and hours on the original listings.']
            for r in pending[:3]:
                summary+=[r['title']+' · '+r['id']+' · '+', '.join(r['checks']),r.get('url','')]
    put(D/'shortlist.txt','\n'.join(summary)+'\n')
    put(D/'index.html',(ROOT/'Sample.html').read_text(encoding='utf-8').replace('assets/example.js','latest.js').replace('"assets/','"../assets/'))
    put(D/'latest.js','window.NU='+dump(front)+';\n')
    put(D/'stamp.js','window.NU_STAMP='+dump(front['updated'])+';\n')
    put(D/'last-run.json',dict(day=day,updated=front['updated'],checked=front['fresh'],sources=len(data['reports']),warnings=issue,listings=len(ranked),picks=front['quick']))
    if refresh:put(D/'runs'/(day+'.json'),get(D/'last-run.json'))
    print(str(len(ranked))+' listings · '+str(len(first))+' picks · '+str(len(data['reports']))+' sources · warnings: '+(', '.join(issue) or 'none recorded'))
    print(D/'index.html')
    return front

def main(argv):
    cmd=argv[0] if argv else 'help'
    if cmd=='demo':return prep_demo()
    if cmd=='open':
        return webbrowser.open(((D/'index.html') if (D/'index.html').exists() else (ROOT.parent/'Open.html')).as_uri())
    if cmd=='apply-setup':
        if len(argv)!=2:raise ValueError('Use apply-setup setup.json')
        import onboarding
        with lock():
            payload=get(Path(argv[1]).expanduser())
            onboarding.validate(payload)
            init()
            onboarding.save(payload)
            print('Profile saved. No account access or schedule enabled. Use board.py setup to review settings.')
        return
    if cmd in ('serve','setup'):
        import desk
        return desk.serve(cmd=='setup')
    if cmd=='status':
        print(json.dumps(get(D/'last-run.json',{'status':'Run init and refresh first'}),indent=2))
        return
    if cmd not in ('init','configure','refresh','local','mark','decisions','intake','reviewed'):
        print('Use board.py setup | apply-setup FILE | init | configure FILE | refresh | local | open | serve | intake FILE | reviewed FILE | decisions FILE | mark ID STATE | status')
        return
    with lock():
        init()
        if cmd=='init':
            print(D/'profile.json')
            if (D/'index.html').exists():return
        if cmd=='configure':
            if len(argv)!=2:raise ValueError('Use configure profile-file.json')
            v=get(Path(argv[1]).expanduser())
            if not isinstance(v,dict) or 'roles' not in v:raise ValueError('Supply a profile with roles.')
            put(D/'profile.json',profile(v))
        if cmd=='mark':
            if len(argv)!=3:raise ValueError('Use mark ID STATE.')
            decisions({argv[1]:argv[2]})
        if cmd=='decisions':
            if len(argv)!=2:raise ValueError('Use decisions choices.json')
            decisions(get(Path(argv[1]).expanduser()))
        if cmd=='reviewed':
            if len(argv)!=2:raise ValueError('Use reviewed checks-file.json')
            observations(get(Path(argv[1]).expanduser()))
        if cmd=='intake':
            if len(argv)!=2:raise ValueError('Use intake opportunities.json')
            batch=get(Path(argv[1]).expanduser())
            if not isinstance(batch,list):raise ValueError('Supply a JSON list of listings.')
            existing=get(D/'inbox.json',{})
            for obj in batch:
                x=imported(obj)
                key=ranking.ident(x)
                prior=existing.get(key,{})
                if prior and prior.get('detail_checked')==today(profile(get(D/'profile.json'))) and (x.get('needs_detail') or x.get('status') in ('partial','pending','unverified')):
                    if x.get('safety')=='hold':prior['safety']='hold'
                    continue
                if x['status']=='checked' and x['detail_checked'] and obj.get('needs_detail') is None:x['needs_detail']=False
                if x['status']=='checked' and x['detail_checked'] and 'pay' in obj and not x['pay']:
                    prior={k:v for k,v in prior.items() if k not in ('pay','pay_market','annual_low','fee_total','market_confirmed')}
                    x['pay_rechecked']=True
                elif x.get('pay'):
                    if x['pay']!=prior.get('pay'):
                        prior={k:v for k,v in prior.items() if k not in ('annual_low','currency','fee_total','pay_market','market_confirmed')}
                    x['pay_rechecked']=False
                existing[key]={**prior,**{k:v for k,v in x.items() if v!='' or k not in prior}}
                existing[key].pop('from_gig_form',None)
            put(D/'inbox.json',existing)
        rebuild(cmd=='refresh')

if __name__=='__main__':
    try:main(sys.argv[1:])
    except (OSError,ValueError,TypeError,KeyError,csv.Error) as err:
        sys.exit('Could not complete the run. '+str(err)+' See START.md.')
