'use strict';
const $=x=>document.getElementById(x), D=window.NU, C=window.NU_DIRECTORY, example=D.demo;
const e=x=>String(x??'').replace(/[&<>"']/g,a=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[a]));
const link=(url,name)=>/^https:\/\/[^\s<>\\]+$/i.test(url||'')&&!/^https:\/\/example\.org\//i.test(url)?'<a href="'+e(url)+'" target="_blank" rel="noopener noreferrer">'+e(name)+' ↗</a>':e(name);
const tag=(text,cls='')=>text?'<span class="tag '+cls+'">'+e(text)+'</span>':'';
const path=example?'':'../', key=document.querySelector('meta[name=local-key]')?.content;
const stashName='nu2:'+location.pathname, decision={}, states={new:'New',saved:'Saved',applied:'Applied',contacted:'Contacted',interview:'Interview',offer:'Offer',passed:'Passed',closed:'Closed'};
if(!key&&!example)try{Object.assign(decision,JSON.parse(localStorage.getItem(stashName)||'{}'));}catch{}
function state(r){return decision[r.id]||r.decision||'new'}
const kinds={employer:'Employers',board:'Job boards',gig:'Gig sources',directory:'Directories'};
const modes={auto:'Automatic',manual:'Manual',account:'Account',paused:'Paused',review:'Research lead'};
const tabs={jobs:'Jobs',gigs:'Gigs',directory:'Directory',tracker:'Tracker',sources:'Source status'};
const money={all:'All pay',posted:'Pay listed',global:'Global policy',unknown:'No pay found'};
const statuses={ok:'Checked',cached:'Cached',stale:'Saved copy',error:'Failed',partial:'Partial'};
const types={match:'Match',pitch:'Location pitch',hold:'Other result',check:'Verify details'};
const isAsync=r=>r.async_policy==='async'||/async/i.test(r.work_mode||'');
const held=r=>(r.checks||[]).includes('Safety review');
const pending=r=>!held(r)&&(r.checks||[]).includes('Details pending');
const policy=r=>({global:'Global pay policy',regional:'Regional pay',role:'Role-specific pay'})[r.policy||r.pay_policy]||'';
const time=x=>x&&!isNaN(new Date(x))?new Date(x).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'No refresh yet';
function options(map,k){return Object.entries(map).map(([id,n])=>'<option value="'+e(id)+'"'+(id===k?' selected':'')+'>'+e(n)+'</option>').join('')}
function filter(id,label,map){return '<select id="'+id+'" aria-label="'+label+'">'+options(map,'all')+'</select>'}
function stats(a){return '<div class="stats">'+a.map(([label,n])=>'<span><b>'+e(n.toLocaleString())+'</b>'+e(label)+'</span>').join('')+'</div>'}
function warn(s){$('message').textContent=s}
function dialog(title,body){$('dlgtitle').textContent=title;$('dlgbody').innerHTML=body;$('dialog').showModal()}
function setup(){
  if(key){location.href='/setup';return}
  const prompt='Start the Next up wizard in this folder with python3 board.py setup (py -3 board.py setup on Windows). Leave it running while I work. I will handle the CV, accounts, preferences, refresh and approval steps in the browser. Do not make choices for me.';
  dialog('Make this yours','<p>Unzip the whole folder. For a guided setup that saves directly on this computer, run this in the optional folder.</p><pre>python3 board.py setup</pre><p>On Windows use <code>py -3 board.py setup</code>. You can also ask Claude Code or Codex to start it.</p><div class="prompt" id="prompt">'+e(prompt)+'</div><p><button class="strong" id="copy">Copy setup message</button> <a href="'+path+'START.md" target="_blank">Read the guide</a></p><h2>Try it without Python</h2><p><a href="'+path+'Set-up.html" id="offlineSetup">Open the offline setup wizard →</a></p><p>You can prepare a private setup file and import it later. The offline page cannot read your existing board. Always sign in on providers’ own sites.</p>');
  $('copy').onclick=async()=>{try{await navigator.clipboard.writeText(prompt);$('copy').textContent='Copied'}catch{const s=window.getSelection();s.selectAllChildren($('prompt'));$('copy').textContent='Use Copy on the selection'}};
}
function card(r){
  const pay=r.pay?'<span class="money">'+e(r.pay)+'</span>':tag('Pay not mentioned','no');
  const company=r.company||'Company unlisted', p=policy(r), b=r.benchmark_ref;
  const reasons=r.checks?.join(' · '), fit=r.why?.join(' · ');
  const details=[
    r.summary?'<p class="excerpt">'+e(r.summary)+'</p>':'',
    r.policy_note?'<p>'+e(r.policy_note)+'</p>':'',r.async_url?'<p>'+link(r.async_url,'Working practices')+'</p>':'',
    r.client?'<p>Possible client signal · '+e(r.client)+'</p>':'',
    r.due?'<p>Deadline · '+e(r.due)+'</p>':'',
    r.published?'<p>Posted · '+e(r.published)+'</p>':'',
    '<p class="fine">'+e(r.id)+(r.first?' · First seen '+e(r.first):'')+(r.detail_checked?' · Last detail check '+e(r.detail_checked):'')+'</p>'
  ].join('');
  return '<article class="card"><div class="row"><div class="rowstart"><span aria-hidden="true" class="mark">'+e(company[0].toUpperCase())+'</span><span class="employer">'+e(company)+'</span></div>'+
    tag(held(r)?'Safety hold':pending(r)?'Pending details':types[r.category],r.category==='match'?'':'warn')+'</div><div><h2>'+e(r.title)+'</h2><p class="loc">'+e(r.location||'Check location')+'</p></div>'+
    '<div class="paybox">'+pay+(r.pay_market?'<small>'+e(r.pay_market)+'</small>':'')+
    (p?'<small>'+link(r.policy_url,p)+' · Verify role coverage</small>':!r.pay&&r.kind==='job'?'<small>Pay policy unconfirmed</small>':'')+
    (b?'<small>Comparison only · '+link(b.url,b.text)+'</small>':'')+
    (r.effective!=null?'<small>Estimated net · '+e(r.currency)+' '+e(r.effective)+'/hr before tax</small>':'')+'</div>'+
    '<div class="rowstart">'+tag(r.work_mode||'Check work style','soft')+(r.stale?tag('Recheck vacancy','warn'):'')+(r.due?tag('Due '+r.due):'')+'</div>'+
    '<div class="copy">'+(fit?'<p><b>Fit</b> · '+e(fit)+'</p>':'')+(r.proof||[]).map(i=>'<p>Show · '+link(i.url,i.label)+'</p>').join('')+
    (reasons?'<p class="fine">'+e(reasons)+'</p>':'<p class="fine">Confirm eligibility and terms.</p>')+'</div>'+
    '<details><summary>Read details</summary>'+details+'</details>'+
    '<div class="last"><div class="minor">'+(example?'Fictional example':link(r.credit_url,r.credit||r.source||'Original source'))+'</div>'+
    '<div class="btns"><select data-item="'+e(r.id)+'" aria-label="Track '+e(r.title)+'">'+options(states,state(r))+'</select>'+
    (example?'<small>Try the tracker</small>':r.url&&!held(r)?link(r.url,'View post'):'<small>Check source</small>')+'</div></div></article>'
}
function entry(r){
  const obs=D.checks?.[r.id], result=obs?({found:'Leads found',none:'No leads seen',partial:'Incomplete check',blocked:'Access blocked',inactive:'Inactive'})[obs.result]:'';
  const access=D.access?.[r.id], stateLabel=({confirmed:'You confirmed access · Manual only',blocked:'Access blocked',later:'Set up later'})[access];
  const record=stateLabel?'<div>'+tag(stateLabel,access==='confirmed'?'':'warn')+(access==='confirmed'&&key?'<p><button data-add="'+e(r.id)+'">Add a listing</button></p>':'')+'</div>':'';
  const last=obs?'<p><b>'+e(result)+'</b> · '+e(obs.day)+' '+e(obs.note)+'</p>':'';
  const refs=[r.evidence&&link(r.evidence,'Pay evidence'),r.async_url&&link(r.async_url,'Working practices'),r.terms_url&&link(r.terms_url,'Source terms'),r.source_url&&r.source_url!==r.url&&link(r.source_url,'Reference')].filter(Boolean);
  return '<article class="entry"><div><h2>'+link(r.url,r.name)+'</h2>'+tag(modes[r.mode],r.mode==='auto'?'':r.mode==='paused'?'warn':'soft')+'</div><div class="copy"><p>'+e(r.notes||kinds[r.type])+'</p>'+last+record+
  (r.async?'<p>'+e(r.async)+'</p>':'')+(r.pay?'<p>'+e(r.pay)+'</p>':'')+(refs.length?'<p class="minor">'+refs.join(' · ')+'</p>':'')+'</div><div class="btns">'+tag(policy(r))+tag(isAsync(r)?'Async':'')+(r.coverage?tag(r.coverage,'soft'):'')+(r.checked?'<small>Research · '+e(r.checked)+'</small>':'')+'</div></article>'
}
function report(r){return '<article class="entry"><h2>'+e(r.name)+'</h2><p>'+e(r.message||'No issues reported')+'<br><small>'+e(time(r.checked))+' · '+e(r.count)+' listings</small></p><div>'+tag(statuses[r.status]||r.status,['ok','cached'].includes(r.status)?'':'warn')+'</div></article>'}
function download(){
 dialog('Take the directory with you','<p>Open these files in any spreadsheet. Each includes the public links, research notes and access labels.</p>'+Object.entries(kinds).map(([k,v])=>'<p><a download href="'+path+'directory/'+(k==='directory'?'directories':k+'s')+'.csv">'+v+' · '+C.filter(x=>x.type===k).length+' entries ↓</a></p>').join('')+'<p>Research leads can include old vacancies and company homepages. Verify the current domain and policy before sharing personal information.</p>');
}
function save(){
 const a=document.createElement('a'), uri=URL.createObjectURL(new Blob([JSON.stringify(decision,null,2)],{type:'application/json'}));a.href=uri;a.download='choices.json';a.click();setTimeout(()=>URL.revokeObjectURL(uri),2000);
 warn('Import your choices with board.py decisions and the path to choices.json. Reload this page after import.');
}
let page='', lane='', limit=18, groups={}, base=[], renderer, notice='';
function build(){
 page=Object.hasOwnProperty.call(tabs,location.hash.slice(1))?location.hash.slice(1):'jobs';
 $('tabs').innerHTML=Object.entries(tabs).map(([k,n])=>'<a href="#'+k+'"'+(page===k?' aria-current="page"':'')+'>'+n+'</a>').join('');
 $('badge').textContent=example?'Preview':time(D.fresh);$('setup').textContent=example?'Set up':key?'My setup':'Setup guide';
 $('footer').textContent=example?'Sample listings · Real public directory':'Private board · Last built '+time(D.updated);
 const errors=D.reports.filter(x=>!['ok','cached'].includes(x.status)), auto=C.filter(x=>x.mode==='auto').length;
 const statsMain=[['sources',C.length],['auto checks',auto],['global policies',C.filter(x=>x.pay_policy==='global').length]];
 let kicker,title,sub,action='',filters='',hint='',extra='';
 renderer=card;limit=18;notice='';
 if(!example&&errors.length)notice=errors.length+' public sources need attention. See Source status for details.';
 if(!example&&!D.fresh)notice='No public refresh yet. Your agent can run board.py refresh after you approve it.';
 if(page==='directory'){
   kicker='Remote work research';title='The source library';sub='Explore employers, job boards and freelance opportunities. Research leads still need a check. Follow the evidence for pay and hours.';
   action='<button id="download" class="strong">Download lists ↓</button>';
   base=C.slice().sort((a,b)=>Object.keys(modes).indexOf(a.mode)-Object.keys(modes).indexOf(b.mode)||a.name.localeCompare(b.name));
   groups={all:['All sources',()=>true]};for(const [k,n] of Object.entries(kinds))groups[k]=[n,r=>r.type===k];
   filters=filter('mode','Access',{all:'All access types',...modes})+filter('policy','Research',{all:'All policies',global:'Global pay',async:'Async work',both:'Async + global pay',regional:'Regional pay'});
   renderer=entry;hint='Search by company, specialty or notes';
 }else if(page==='sources'){
   kicker='Coverage';title='Source status';sub=example?'Check the directory for every included source. After your first refresh, this page lists results and gaps for each enabled feed.':'Last public run · '+time(D.fresh)+'. A partial or failed check can miss openings. Today’s manual list rotates separately.';
   action=stats([['automatic',auto],['reported',D.reports.length],['warnings',errors.length]]);
   base=D.reports.concat(D.agenda);renderer=r=>r.mode?entry(r):report(r);
   groups={reports:['Public checks',r=>!!r.status],issues:['Warnings',r=>r.status&&!['ok','cached'].includes(r.status)],manual:['Manual list',r=>!!r.mode]};
   const seen=new Set(D.agenda.map(r=>r.id));
   base.push(...C.filter(r=>(D.checks?.[r.id]||D.access?.[r.id])&&!seen.has(r.id)));
   if(!example)groups.accounts=['My accounts',r=>!!D.access?.[r.id]];
   groups.manual[1]=r=>seen.has(r.id);groups.history=['Past checks',r=>!!D.checks?.[r.id]];
   hint='Find a source';if(!base.length)extra='Explore the <a href="#directory">full directory</a> or start setup.';
 }else{
   const gig=page==='gigs', tracker=page==='tracker';
   base=D.rows.filter(r=>tracker||r.kind===(gig?'gig':'job'));
   const current=r=>state(r)==='new';
   if(tracker){
     kicker='Follow up';title='Your tracker';sub=example?'Try saving a sample job or gig. This preview resets when you reload.':key?'Your choices are saved in this folder. Tracking a role here never sends an application.':'Changes stay in this browser. Export them and run board.py decisions with the saved file so the agent can use them.';
     groups={tracked:['Tracking',r=>['saved','applied','contacted','interview','offer'].includes(state(r))],archive:['Passed & closed',r=>['passed','closed'].includes(state(r))],all:['All decisions',r=>!current(r)]};
     if(!key&&!example)action='<button id="export" class="strong">Export changes ↓</button>';filters+=filter('state','Decision',{all:'All states',...states});
   }else{
     kicker=example?'A sample day':D.day+(D.profile.name?' · '+D.profile.name:'');title=gig?'Freelance work':'Jobs worth a look';
     sub=example?(gig?'Try a fixed fee, an hourly brief and a lead that still needs details.':'These jobs are fictional. The source directory is real. Explore it now or set up a board around your own work.'):(gig?'Check scope and effective pay. Account searches need your permission. Unchecked leads stay in Pending details.':'Review the strongest leads first. A location pitch needs an exception. Verify the working hours and applicable pay before applying.');
     action=stats(example?statsMain:[['listings',base.length],['async signals',base.filter(isAsync).length],['global policies',base.filter(r=>r.global_pay).length]]);
     groups={picks:['Today’s picks',r=>current(r)&&(example?['match','pitch'].includes(r.category):r.pick)],match:['Matches',r=>current(r)&&r.category==='match'],pitch:['Location pitches',r=>current(r)&&r.category==='pitch']};
     if(gig)groups.pending=['Pending details',r=>pending(r)&&['new','saved'].includes(state(r))];
     groups.check=['Needs review',r=>current(r)&&r.category==='check'];
     if(gig)groups.safety=['Held for safety',r=>held(r)];
     if(!gig)groups.client=['Potential clients',r=>!!r.client];
     groups.other=['Other results',r=>current(r)&&r.category==='hold'&&(!gig||(!pending(r)&&!held(r)))];groups.all=['All '+page,()=>true];
     if(!base.length)extra=!!gig?'Read <a href="'+path+'GIGS.md" target="_blank">the gig guide</a> to add briefs from your own alerts and searches.':'See <a href="#sources">source status</a>.';
   }
   filters+=filter('pay','Compensation',money)+filter('style','Work style',{all:'All work styles',async:'Async signals',hours:'Check hours'})+
     filter('source','Source',{all:'All sources',...Object.fromEntries([...new Set(base.map(x=>x.source).filter(Boolean))].sort().map(id=>[id,C.find(z=>z.route===id)?.name||id]))});
   hint='Search titles, companies or skills';
 }
 $('kicker').textContent=kicker;$('title').textContent=title;$('sub').textContent=sub;$('action').innerHTML=action;
 if($('download'))$('download').onclick=download;if($('export'))$('export').onclick=save;
 $('controls').innerHTML='<input type="search" id="search" placeholder="'+hint+'" aria-label="'+hint+'">'+filters;
 $('controls').oninput=()=>{limit=18;draw()};
 lane=Object.keys(groups)[0];
 if(!['sources','tracker','directory'].includes(page)&&base.length&&!base.some(groups[lane][1]))lane=page==='gigs'&&base.some(groups.pending[1])?'pending':'all';
 $('view').className=renderer===card?'cards':'';$('view').dataset.extra=extra;warn(notice);draw();
}

function draw(){
 const val=id=>$(id)?.value||'all', words=$('search').value.trim().toLowerCase().split(/\s+/);
 const pool=base.filter(r=>{
   if(val('mode')!=='all'&&val('mode')!==r.mode)return false;
   if(val('source')!=='all'&&r.source!==val('source'))return false;
   if(val('state')!=='all'&&state(r)!==val('state'))return false;
   if(val('pay')==='posted'&&!r.pay||val('pay')==='global'&&!r.global_pay||val('pay')==='unknown'&&r.pay)return false;
   if(val('style')==='async'&&!isAsync(r)||val('style')==='hours'&&!r.checks?.includes('Check required hours'))return false;
   if(val('policy')==='both'&&(!isAsync(r)||r.pay_policy!=='global')||val('policy')==='async'&&!isAsync(r)||['regional','global'].includes(val('policy'))&&r.pay_policy!==val('policy'))return false;
   const text=[r.id,r.title,r.summary,r.name,r.company,r.notes,r.async,r.pay,r.location,r.work_mode,r.source,r.why,r.url,r.message].join(' ').toLowerCase();
   return words.every(w=>text.includes(w));
 });
 $('switches').innerHTML='<div class="pills">'+Object.entries(groups).map(([k,[label,fn]])=>'<button data-lane="'+k+'" aria-pressed="'+(lane===k)+'">'+label+' <b>'+pool.filter(fn).length.toLocaleString()+'</b></button>').join('')+'</div>';
 const list=pool.filter(groups[lane][1]);
 $('count').textContent=list.length?('Showing '+Math.min(limit,list.length).toLocaleString()+' of '+list.length.toLocaleString()+(page==='directory'?' destinations':'')+(page==='jobs'&&lane==='client'?' · Hiring signals only. Confirm outsourcing interest.':'')):'';
 $('view').innerHTML=list.length?list.slice(0,limit).map(renderer).join(''):'<div class="none"><b>'+(lane==='accounts'?'Revisit setup to add account sites.':page==='tracker'?'No decisions in this view.':'Nothing in this view yet.')+'</b><p>'+($('view').dataset.extra||'Try another tab or clear the filters.')+'</p></div>';
 $('more').innerHTML=list.length>limit?'<button id="next">Show '+Math.min(36,list.length-limit)+' more ↓</button>':'';
 if($('next'))$('next').onclick=()=>{limit+=36;draw()};
}
$('switches').onclick=ev=>{const btn=ev.target.closest('button');if(btn){lane=btn.dataset.lane;limit=18;draw();$('switches').querySelector('[aria-pressed=true]').focus({preventScroll:true})}};
$('view').onclick=ev=>{
 const id=ev.target.dataset.add;if(!id||!key||D.access?.[id]!=='confirmed')return;
 const site=C.find(r=>r.id===id);
 const box=(k,title)=>'<label>'+e(title)+'<input id="item-'+k+'" autocomplete="off" maxlength="450"></label>';
 dialog('Save a listing from '+site.name,'<p>Copy only a public job link and brief facts you can keep. Leave out account links, access codes and private messages. This form never visits the link.</p><div class="leadForm">'+box('title','Title')+box('url','Public posting URL')+box('company','Company or buyer, if public')+box('pay','Advertised pay, if shown')+box('location','Location, if shown')+'<label>Type<select id="item-kind">'+options({gig:'Freelance brief',job:'Job'},site.type==='gig'?'gig':'job')+'</select></label><button class="strong" id="saveLead">Save for review</button><div role="status" id="leadResult"></div></div>');
 $('saveLead').onclick=async()=>{
  const btn=$('saveLead');btn.disabled=true;
  try{
   const item={id};for(const k of ['title','url','company','pay','location','kind'])item[k]=$('item-'+k).value.trim();
   const response=await fetch('/lead',{method:'POST',headers:{'X-Board-Key':key,'Content-Type':'application/json'},body:JSON.stringify(item)});
   const body=await response.json();if(!body.ok)throw Error(body.message||'Check the original posting link.');
   location.replace('/#'+(item.kind==='gig'?'gigs':'jobs'));location.reload()
  }catch(err){$('leadResult').textContent=err.message;btn.disabled=false}
 };
};
$('view').onchange=async ev=>{
 const el=ev.target,id=el.dataset.item;if(!id)return;
 const r=D.rows.find(x=>x.id===id),v=el.value;el.disabled=true;
 if(key){
  try{const res=await fetch('/choice',{method:'POST',headers:{'X-Board-Key':key,'Content-Type':'application/json'},body:JSON.stringify({[id]:v})});
    if(!res.ok)throw Error('save');r.decision=v;
  }catch{el.disabled=false;el.value=state(r);warn('Could not save. Check that the local server is still running and retry after the refresh.');return}
 }else{
  decision[id]=v;
  if(!example)try{localStorage.setItem(stashName,JSON.stringify(decision))}catch{warn('This browser can’t store choices. Export them in Tracker before you close this page.');draw();return}
 }
 warn(r.title+' · '+states[v]+(example?' in this preview.':key?' saved to this folder.':' in this browser. Export changes in Tracker for your agent.'));draw()
};
$('checks').onclick=()=>location.hash='sources';$('setup').onclick=$('guide').onclick=setup;$('close').onclick=()=>$('dialog').close();
window.addEventListener('hashchange',()=>{build();window.scrollTo(0,0)});
if(!example){
 for(const [k,v] of Object.entries(decision))if(D.tracker[k]===v)delete decision[k];
 if(!key)try{localStorage.setItem(stashName,JSON.stringify(decision))}catch{}
 setInterval(()=>{
  if(document.hidden||$('dialog').open||$('search')===document.activeElement)return;
  const probe=document.createElement('script');probe.src='stamp.js?t='+Date.now();probe.onload=()=>{probe.remove();if(window.NU_STAMP&&window.NU_STAMP!==D.updated)location.reload()};probe.onerror=()=>probe.remove();document.head.append(probe)
 },60000)
}
build();
