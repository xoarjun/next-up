"""Local setup actions, shared by the dashboard and the onboarding wizard."""
import secrets,subprocess,sys
import board,onboarding

PREVIEW={}
ENDPOINTS={'/lead','/review-gig','/begin','/progress','/complete','/refresh','/preview','/enable'}

def scheduler(action,at):
    p=subprocess.run([sys.executable,'-B',str(board.ROOT/'schedule_board.py'),action,'--at',at],
        cwd=board.ROOT,timeout=70,text=True,capture_output=True)
    if p.returncode:raise ValueError((p.stderr or p.stdout or 'Check SCHEDULE.md.')[-1100:])
    return p.stdout[:1100]

def finish_setup():
    saved=onboarding.load()
    if not saved or saved.get('refresh') is None:raise ValueError('Save your setup first.')
    return onboarding.validate(saved)

def action(path,data):
    # Caller verifies same-origin, local key and thread lock. No account network operations.
    if not isinstance(data,dict):raise ValueError('Check your setup file.')
    if path=='/begin' and not data:
        setup=onboarding.load()
        draft=onboarding.draft()
        preset=board.get(board.ROOT/'profile.example.json')
        if setup and setup.get('refresh') is None and setup['profile']==preset:
            setup=None
        return dict(ok=True,saved=setup,draft=draft,report=board.get(board.D/'last-run.json',{}))
    if path=='/progress':
        onboarding.progress(data)
        return dict(ok=True)
    if path=='/complete':
        PREVIEW.clear()
        return onboarding.save(data)
    if path in ('/lead','/review-gig'):
        review=path=='/review-gig'
        if review:
            data=data.copy()
            confirmed=data.pop('checked',None)
            terms=data.pop('terms',None)
            if data.get('id')!='manual' or type(confirmed)!=bool or not isinstance(terms,dict):
                raise ValueError('Review a public gig you added on this board.')
            if terms:
                if not confirmed or set(terms)!={'fee_total','total_hours','fee_percent','expenses','currency'}:
                    raise ValueError('Confirm the brief and fill in all five fields, or leave the estimate blank.')
                if not all(isinstance(v,str) and v.strip() for v in terms.values()):
                    raise ValueError('Enter all amounts, including zero fees or expenses, or clear the estimate.')
                terms['currency']=terms['currency'].upper()
                if len(terms['currency'])!=3 or not terms['currency'].isascii() or not terms['currency'].isalpha():
                    raise ValueError('Use a three-letter currency such as USD.')
        if set(data)!={'id','title','url','company','pay','location','kind'} or not all(isinstance(v,str) for v in data.values()):
            raise ValueError('Supply a listing and its source.')
        if data['id']=='manual':
            if data['kind']!='gig':raise ValueError('Use a public freelance posting.')
            site=dict(id='manual',name='Added by you',url='')
        else:
            cfg=finish_setup()
            if cfg['accounts'].get(data['id'])!='confirmed':raise ValueError('Check access to this site first.')
            site=next(r for r in board.public() if r['id']==data['id'])
        clean={k:onboarding._text(data[k],k,450,blank=True) for k in ('title','company','pay','location','kind')}
        if len(data['url'])>650:raise ValueError('Use a shorter public posting link without tracking parameters.')
        url=onboarding._proof_url(data['url'])
        if not url or not clean['title']:raise ValueError('Include the listing title and a public HTTPS link.')
        if not clean['kind'] in ('gig','job'):raise ValueError('Choose job or gig.')
        row=board.imported(dict(**clean,url=url,source=site['id'],credit=site['name'],credit_url=site['url'],
                                status='pending',needs_detail=True,relevant=True))
        records=board.get(board.D/'inbox.json',{})
        key=board.ranking.ident(row)
        prior=records.get(key)
        if data['id']=='manual':
            row['from_gig_form']=True
        if review:
            if not prior or not prior.get('from_gig_form') or prior.get('url')!=url or prior.get('source')!='manual':
                raise ValueError('Open the saved public gig again and keep its original link.')
            row['seen']=prior['seen']
            if confirmed:
                day=board.today(board.profile(board.get(board.D/'profile.json')))
                row.update(status='checked',needs_detail=False,detail_checked=day)
                if terms:
                    parsed=board.imported(dict(title=row['title'],kind='gig',**terms))
                    if not parsed['fee_total'] or not parsed['total_hours'] or parsed['fee_percent']>100:
                        raise ValueError('Enter a positive fee and hours, and a fee percentage between 0 and 100.')
                    row.update({k:parsed[k] for k in terms},market_confirmed=True)
        elif prior or any(k.get('id')==key for k in board.get(board.D/'review.json',[])):
            raise ValueError('This link is already on the board. Search All gigs or All jobs for its title.')
        records[key]=row
        board.put(board.D/'inbox.json',records)
        try:
            board.rebuild()
        except Exception:
            if prior:records[key]=prior
            else:del records[key]
            board.put(board.D/'inbox.json',records)
            raise
        return dict(ok=True,id=key)
    if path=='/refresh' and data=={'run':True}:
        cfg=finish_setup()
        if cfg['profile']['enabled_routes']==[]:raise ValueError('Public checks are disabled in this profile.')
        result=board.rebuild(True)
        return dict(ok=True,count=len(result['rows']),reports=len(result['reports']),
                    warnings=sum(r['status'] not in ('ok','cached') for r in result['reports']))
    if path=='/preview' and not data:
        cfg=finish_setup()
        if cfg['refresh']!='daily':raise ValueError('Select and save a daily time before previewing.')
        if not board.get(board.D/'last-run.json',{}).get('checked'):raise ValueError('Run a public check first.')
        proof=secrets.token_hex(24)
        message=scheduler('preview',cfg['at'])
        PREVIEW.clear()
        PREVIEW[proof]=cfg
        return dict(ok=True,preview=message,approval=proof)
    if path=='/enable' and set(data)=={'approval','confirm'} and data['confirm'] is True:
        cfg=finish_setup()
        if not isinstance(data['approval'],str) or PREVIEW.pop(data['approval'],None)!=cfg or cfg['refresh']!='daily':
            raise ValueError('Preview the exact schedule again before installing.')
        return dict(ok=True,result=scheduler('install',cfg['at']))
    raise ValueError('Unknown action or incomplete confirmation.')
