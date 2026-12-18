'use strict';
const $=id=>document.getElementById(id);
const e=v=>String(v??'').replace(/[<>"&']/g,x=>({'<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','&':'&amp;'}[x]));
const token=document.querySelector('meta[name=local-key]')?.content,live=!!token;
const choices=['Your work','Job preferences','Accounts','Daily routine','Review'];
const accessLabels={confirmed:'You confirmed access',blocked:'Blocked or paid',later:'Later',skipped:'Skipped'};
const listing=window.NU_DIRECTORY, order=['gig-upwork','gig-contra'];
const sites=listing.filter(r=>r.mode==='account').sort((a,b)=>(order.indexOf(a.id)+3)%3-(order.indexOf(b.id)+3)%3||a.name.localeCompare(b.name));
const auto=listing.filter(x=>x.mode==='auto').length;
const fields=$('fields'), actions=$('actions'), draftKey='next-up-v21:'+location.pathname;
let step=0,query=[],pointer=0,busy=false,preview='',session=null;
fields.addEventListener('input',()=>showError(''));
const defaults=()=>({version:1,account_mode:null,accounts:{},refresh:null,at:'08:00',
 profile:{name:'',roles:[],skills:[],exclude_titles:[],home_terms:[],timezone:Intl.DateTimeFormat().resolvedOptions().timeZone||'',hours_note:'',
 remote_only:true,prefer_async:true,allow_location_pitches:true,unpriced_jobs:'global',allow_unpriced_gigs:true,currency:'USD',
 minimum_annual:null,minimum_gig_hourly:null,proof:[],gig_queries:[],enabled_routes:null,extra_boards:[],gig_detail_limit:null}});
let cfg=defaults();
const list=s=>[...new Set(s.split(/[,\n]/).map(x=>x.trim()).filter(Boolean))];
const text=id=>$(id).value.trim(), tick=id=>$(id).checked, selected=id=>document.querySelector('input[name="'+id+'"]:checked')?.value;
function field(id,title,value='',hint='',type='text',more=''){
 return '<label>'+e(title)+'<input id="'+id+'" type="'+type+'" value="'+e(value)+'" autocomplete="off" '+more+'>'+ (hint?'<span class="help">'+e(hint)+'</span>':'')+'</label>'
}
function pick(id,title,note,yes,group='',v=''){
 return '<label class="pick"><input type="'+(group?'radio':'checkbox')+'" id="'+e(id)+'" '+(group?'name="'+group+'" value="'+e(v)+'" ':'')+(yes?'checked':'')+'><span><b>'+e(title)+'</b>'+(note?'<small>'+e(note)+'</small>':'')+'</span></label>'
}
const button=(id,label,cls='')=>'<button type="button" class="'+cls+'" id="'+id+'">'+e(label)+'</button>';
const box=(label,html)=>'<fieldset><legend>'+e(label)+'</legend><div class="stack">'+html+'</div></fieldset>';
const note=html=>'<div class="info">'+html+'</div>';
const stack=html=>'<div class="stack">'+html+'</div>';
const showError=msg=>{$('err').textContent=msg;if(msg)$('err').focus()};
function link(url,title,primary=false){
 try{const u=new URL(url);if(u.protocol!=='https:'||u.username||u.password)return ''}catch{return ''}
 return '<a class="linkBtn '+(primary?'strong':'')+'" href="'+e(url)+'" target="_blank" rel="noreferrer noopener">'+e(title)+' ↗</a>'
}
async function call(path,data={}){
 const r=await fetch('/'+path,{method:'POST',headers:{'X-Board-Key':token,'Content-Type':'application/json'},body:JSON.stringify(data)});
 const obj=await r.json().catch(()=>({}));
 if(!r.ok||!obj.ok)throw Error(obj.message||'Setup did not save. Check the local server, then try again.');
 return obj;
}
async function guard(fn){
 if(busy)return;
 busy=true;showError('');document.body.setAttribute('aria-busy','true');
 try{await fn()}catch(err){showError(err.message||'Check this step and try again.')}finally{busy=false;document.body.removeAttribute('aria-busy')}
}
async function persist(){
 if(live){await call('progress',cfg);$('saveInfo').textContent='Draft saved on this device'}
 else try{sessionStorage.setItem(draftKey,JSON.stringify(cfg));$('saveInfo').textContent='Draft in this tab'}catch{$('saveInfo').textContent='Keep this tab open'}
}
function shell(index,title,desc,body,aside,action='Continue'){
 step=index;showError('');
 $('steps').innerHTML=choices.map((n,i)=>'<li class="'+(i===index?'now':i<index?'done':'')+'" '+(i===index?'aria-current="step"':'')+'><b>'+(i<index?'✓':i+1)+'</b><span>'+n+'</span></li>').join('');
 $('asidecopy').innerHTML=aside;
 $('title').textContent=title;$('progress').textContent=index===5?'Setup complete':'Step '+(index+1)+' of 5';
 $('lead').textContent=desc;fields.innerHTML=body;
 actions.innerHTML=(index>0&&index<5?button('prevStep','← Back'):'')+(action?button('nextStep',action,'strong'):'');
 if($('prevStep'))$('prevStep').onclick=()=>guard(async()=>{if(index===3)captureTime(false);jump(index-1)});
 if(action)$('nextStep').onclick=()=>guard(next);
 $('title').focus({preventScroll:true});window.scrollTo(0,0);
}
function proofBlock(work={}){
 return '<div class="review stack sample">'+field('sampleLabel'+(++seq),'Project or portfolio name',work.label,'','text','class="workLabel" maxlength="199"')+
 field('sampleURL'+seq,'Public link',work.url,'Optional. Use a public HTTPS link only.','url','class="workURL"')+
 field('sampleTerms'+seq,'Show this for',work.terms?.join(', '),'Add keywords or leave blank to use your roles and skills.','text','class="workTerms"')+
 '<div><button type="button" class="remove smallbutton">Remove sample</button></div></div>'
}
let seq=0;
function work(){
 const p=cfg.profile;
 shell(0,'What would you like to do next?','Start with a couple of job titles or skills. You can change these at any time.',
 '<details id="cvBox"><summary>Suggest matches from my CV</summary><p>Paste only the work history or skills you want to use. The built-in English keyword lookup runs in this page. It discards the pasted text after you use it.</p>'+
 '<label><textarea id="cv" rows="5" maxlength="60000" autocomplete="off" spellcheck="false" placeholder="Paste a redacted excerpt here"></textarea></label><div class="btns">'+button('suggest','Suggest roles and skills')+'<small id="suggestResult" role="status"></small></div></details>'+
 field('roles','Target job titles',p.roles.join(', '),'Separate phrases with commas. For example, content lead, editor, creative director.')+
 field('skills','Skills and specialties',p.skills.join(', '),'Use wording employers might put in a brief.')+
 '<div class="grid2">'+field('name','First name or nickname',p.name,'Optional','text','maxlength="70"')+field('avoid','Titles to exclude',p.exclude_titles.join(', '),'Optional. For example, internship.')+'</div>'+
 '<div class="row"><h2>Work samples</h2>'+button('addProof','+ Add portfolio link','smallbutton')+'</div><div class="stack" id="samples">'+p.proof.map(proofBlock).join('')+'</div>'+
 '<details><summary>Custom freelance searches</summary>'+field('gigTerms','Search phrases',p.gig_queries.join(', '),'Leave blank to use suggested searches based on your roles and skills.')+'</details>',
 '<p>Make your own copy of the search. You can do every step without an AI assistant.</p><p>'+(live?'Continuing saves a draft in this folder. Your current board stays active until you review and save.':'File mode keeps a draft in this tab where supported. Download your setup at the end, or start the connected version with <code>python3 board.py setup</code>.')+'</p>');
 $('addProof').onclick=()=>{$('samples').insertAdjacentHTML('beforeend',proofBlock());$('samples').lastChild.querySelector('input').focus()};
 $('samples').onclick=ev=>{if(ev.target.matches('.remove'))ev.target.closest('.sample').remove()};
 $('suggest').onclick=()=>{
  const data=window.NUSuggest($('cv').value);$('cv').value='';
  for(const k of ['roles','skills']){
    const old=list(text(k));for(const v of data[k])if(!old.some(x=>x.toLowerCase()===v.toLowerCase()))old.push(v);
    $(k).value=old.join(', ');
  }
  $('suggestResult').textContent=(data.roles.length+data.skills.length)?'Review the suggestions below. Remove anything you don’t want.':'No familiar phrases found. Enter your own terms below.';
 }
}
function captureWork(){
 const roles=list(text('roles')),skills=list(text('skills'));
 if(!roles.length&&!skills.length)throw Error('Add a job title or a skill to get useful matches.');
 const proof=Array.from(document.querySelectorAll('.sample')).map(el=>{
  const v=k=>el.querySelector('.work'+k).value.trim();
  const url=v('URL'),label=v('Label'),terms=list(v('Terms'));
  if(!url&&!label&&!terms.length)return null;
  if(url){let valid=false;try{const u=new URL(url);valid=u.protocol==='https:'&&!u.username&&!u.password&&u.hostname.includes('.')&&!/(token|secret|signature|session|password|code|key)=/i.test(url)}catch{}
  if(!valid)throw Error('Use a public HTTPS portfolio link without private credentials.')}
  return {label:label||'Portfolio',url,terms:terms.length?terms:[...roles,...skills]};
 }).filter(Boolean);
 Object.assign(cfg.profile,{roles,skills,name:text('name'),exclude_titles:list(text('avoid')),proof,gig_queries:list(text('gigTerms'))})
}
const payOpts={global:'Only with a documented global pay policy',include:'Consider all unpriced jobs',exclude:'Only shortlist jobs with an amount'};
function fit(){
 const p=cfg.profile;
 shell(1,'Where and how you work','These preferences shape your picks. You can still search the other results.',
 '<div class="grid2">'+field('where','Hiring regions',p.home_terms.join(', '),'Countries and regions where you can work. Separate them with commas.')+field('zone','Time zone',p.timezone,'Used for your review day. The scheduler uses device time.')+'</div>'+
 field('hours','Hours and overlap',p.hours_note,'Optional note for your own review. For example, two hours of Europe overlap.')+
 stack(pick('remote','Remote work only','',p.remote_only)+pick('async','Prioritise async work','Give extra weight to evidence of written or asynchronous work.',p.prefer_async)+pick('pitches','Keep location exceptions separate','Show promising opportunities that would need the employer to agree to a different location.',p.allow_location_pitches))+
 box('What if a job leaves out pay?',Object.entries(payOpts).map(([v,n])=>pick('pay-'+v,n,v==='global'?'Confirm the applicable band and hiring country separately.':'',p.unpriced_jobs===v,'money',v)).join(''))+
 pick('unpriced','Include freelance briefs without a budget','',p.allow_unpriced_gigs)+
 '<div class="grid2">'+field('annual','Minimum annual pay',p.minimum_annual,'Optional','number','min="0.01" step="any"')+field('hourly','Minimum net gig rate per hour',p.minimum_gig_hourly,'Optional','number','min="0.01" step="any"')+'</div>'+
 field('currency','Currency',p.currency,'Three-letter code. Floors only apply to confirmed comparable terms.','text','maxlength="3"'),
 '<p>Location, pay and work style are independent checks. An async team can still have required meetings.</p><p>A published salary benchmark is a reference. Always check the terms for the specific role.</p>');
}
function captureFit(strict){
 const number=k=>{const input=$(k),n=text(k)===''?null:Number(text(k));if(strict&&(input.validity.badInput||n!==null&&!(n>0&&n<1e10)))throw Error('Use a positive minimum or leave the field blank.');return n};
 if(strict&&!/^[a-z]{3}$/i.test(text('currency')))throw Error('Use a three-letter currency code.');
 const zone=text('zone');if(zone&&strict){try{new Intl.DateTimeFormat('en',{timeZone:zone})}catch{throw Error('Use a time zone like Europe/London, or clear it to follow your device.')}}
 Object.assign(cfg.profile,{home_terms:list(text('where')),timezone:zone,hours_note:text('hours'),remote_only:tick('remote'),prefer_async:tick('async'),allow_location_pitches:tick('pitches'),allow_unpriced_gigs:tick('unpriced'),unpriced_jobs:selected('money'),currency:text('currency').toUpperCase(),minimum_annual:number('annual'),minimum_gig_hourly:number('hourly')})
}

function accounts(){
 const mode=cfg.account_mode;
 const choose=sites.map(r=>{
  const status=cfg.accounts[r.id];
  return pick('site-'+r.id,r.name,status&&status!=='skipped'?accessLabels[status]:r.id==='gig-upwork'?'Freelance jobs and saved searches':r.id==='gig-contra'?'Independent profile and opportunity feed':r.type==='gig'?'Freelance network':'Job board or subscription',mode==='choose'&&status!=='skipped')
 });
 shell(2,'Add accounts to your routine?','Some sites ask you to sign in, create a profile or join a paid plan. You can use the public search without any of them.',
 stack(pick('choose','Walk me through selected sites','One site at a time. You control each sign-in.',mode==='choose','access','choose')+
 pick('later','Choose accounts later','Start with public checks. Come back here whenever you’re ready.',mode==='later','access','later')+
 pick('skip','Use public sources only','Skip the account walkthrough.',mode==='skip','access','skip'))+
 '<div id="pickList" class="stack"><h2>Which sites?</h2><div class="grid2">'+choose.slice(0,2).join('')+'</div>'+
 '<details id="remaining"><summary>More job boards and networks ('+(sites.length-2)+')</summary><div class="grid2">'+choose.slice(2).join('')+'</div></details><small id="chosen"></small></div>',
 '<p><b>'+auto+' public sources</b> can refresh without a login.</p><p>Only use your own account. Enter passwords and verification codes directly on the official site. Next up records your choices and never reads your browser session.</p>');
 if(sites.slice(2).some(r=>tick('site-'+r.id)))$('remaining').open=true;
 function reveal(){
  const on=selected('access')==='choose';$('pickList').hidden=!on;
  const n=sites.filter(r=>tick('site-'+r.id)).length;$('chosen').textContent=n+' selected · You can stop or defer a site at any point.';
  $('nextStep').textContent=on?'Start walkthrough →':'Continue';
 }
 fields.onchange=reveal;reveal();
}
async function startAccounts(){
 const mode=selected('access');
 if(!mode)throw Error('Choose whether you want to set up any accounts.');
 if(mode==='choose'){
   query=sites.filter(r=>tick('site-'+r.id));
   if(!query.length)throw Error('Select at least one site, or choose the public option.');
   const outcomes={};
   for(const site of sites){
     if(!query.includes(site))outcomes[site.id]='skipped';
     else if(cfg.accounts[site.id]&&cfg.accounts[site.id]!=='skipped')outcomes[site.id]=cfg.accounts[site.id];
   }
   cfg.accounts=outcomes;
 }else cfg.accounts={};
 cfg.account_mode=mode;await persist();
 if(mode!=='choose')return jump(3);
 pointer=Math.max(0,query.findIndex(r=>!cfg.accounts[r.id]));
 visit();
}
function visit(){
 const r=query[pointer],id=r.id,g=window.NU_ACCOUNTS[id],sel=cfg.accounts[id],term=cfg.profile.gig_queries[0]||cfg.profile.roles[0]||cfg.profile.skills[0];
 fields.onchange=null;
 const links=link(g.signin,'Sign in',true)+link(g.signup,'Create account',!g.signin)+link(r.url,'Official site',!g.signin&&!g.signup);
 shell(2,r.name,'Site '+(pointer+1)+' of '+query.length+' · Open the provider in a new tab, then come back here. Keep your sign-in details on their site.',
 '<div class="provider"><div class="btns">'+links+'</div><ul>'+g.steps.map(s=>'<li>'+e(s)+'</li>').join('')+'</ul>'+
 '<p><b>Try searching for</b> · '+e(term)+'</p><p>'+e(g.cost)+'</p>'+(g.help?'<p><a target="_blank" rel="noreferrer noopener" href="'+e(g.help)+'">Provider guidance ↗</a></p>':'')+'</div>'+
 box('Where did you get to?',pick('confirm','I can see the listings','My own check only. The dashboard has no access to my account.',sel==='confirmed','outcome','confirmed')+
 pick('block','I hit a paywall or an access problem','Leave this source out of the search until I resolve it.',sel==='blocked','outcome','blocked')+
 pick('defer','I’ll do this later','Keep this site on my checklist.',sel==='later','outcome','later')+
 pick('omit','Skip this site','Remove it from my checklist.',sel==='skipped','outcome','skipped')),
 '<p>Only confirm access after you see the relevant results. Opening a link proves nothing about a login.</p><p>For account sources, save a public posting link or use a permitted read-only connection separately.</p>',pointer+1<query.length?'Save and continue':'Finish accounts');
 $('prevStep').onclick=()=>guard(async()=>{if(pointer>0){pointer--;visit()}else jump(2)});
 $('nextStep').onclick=()=>guard(async()=>{
   const outcome=selected('outcome');if(!outcome)throw Error('Choose an outcome, including Later if you need more time.');
   cfg.accounts[id]=outcome;
   if(pointer===query.length-1&&sites.every(x=>cfg.accounts[x.id]==='skipped')){cfg.account_mode='skip';cfg.accounts={}}
   await persist();
   if(++pointer<query.length)visit();else jump(3)
 });
}
function routine(){
 const liveCount=cfg.profile.enabled_routes?.length??(auto+cfg.profile.extra_boards.length);
 shell(3,'How often should it check?', 'Your computer can check '+liveCount+' public sources. Account sites remain separate. You decide when to make the first request.',
 stack(pick('manual','When I ask','Run a public check from the setup finish screen or use board.py refresh.',cfg.refresh==='manual','freq','manual')+
 pick('daily','Once a day','Choose a time below. You’ll review and enable the schedule separately.',cfg.refresh==='daily','freq','daily'))+
 '<div id="timebox">'+field('at','Daily check time',cfg.at,'Uses the local time on this device. Keep the computer awake, online and signed in.','time')+'</div>'+
 note('<p>Saving this preference does not install, change or remove an existing timer. For an existing timer, follow <a target="_blank" href="SCHEDULE.md">the schedule guide</a> before changing it.</p>'),
 '<p>The public check needs internet access and may take a few minutes. It uses the built-in collector with no model calls.</p><p>Login-only sites never run on this schedule.</p>');
 const visible=()=>{$('timebox').hidden=selected('freq')!=='daily'};
 fields.onchange=visible;visible();
}
function captureTime(strict){
 const val=selected('freq');
 if(strict&&!val)throw Error('Choose manual checks or a daily schedule.');
 if(strict&&val==='daily'&&!/^\d\d:\d\d$/.test(text('at')))throw Error('Choose the time for the daily check.');
 cfg.refresh=val||null;cfg.at=text('at')||'08:00';
}
function accessSummary(){
 if(cfg.account_mode!=='choose')return cfg.account_mode==='skip'?'Public sources only':'Set up accounts later';
 return sites.filter(r=>cfg.accounts[r.id]!=='skipped').map(r=>e(r.name)+' · '+e(accessLabels[cfg.accounts[r.id]]||'Unfinished')).join('<br>')
}
function review(){
 const p=cfg.profile;
 const item=(title,content,i)=>'<div class="review"><div class="pair"><h2>'+e(title)+'</h2><button class="link" data-jump="'+i+'">Edit</button></div><p>'+content+'</p></div>';
 shell(4,'Check your choices','Look over the search before you save. You can go back and edit any section.',
 item('Your work',e([...p.roles,...p.skills].join(', '))+(p.exclude_titles.length?'<br>Exclude · '+e(p.exclude_titles.join(', ')):'')+(p.proof.length?'<br>Samples · '+p.proof.map(w=>e(w.label)).join(', '):'')+(p.gig_queries.length?'<br>Gig searches · '+e(p.gig_queries.join(', ')):'')+(p.name?'<br>'+e(p.name):''),0)+
 item('Location and pay',e(p.home_terms.join(', ')||'Confirm region per listing')+' · '+e(p.timezone||'Device time')+'<br>'+[p.remote_only?'Remote only':'All locations',p.prefer_async?'Prefer async':'No async preference',p.allow_location_pitches?'Consider location pitches':'No location pitches'].join(' · ')+(p.hours_note?'<br>'+e(p.hours_note):'')+'<br>'+e(payOpts[p.unpriced_jobs])+'<br>'+(p.allow_unpriced_gigs?'Include':'Exclude')+' unpriced gigs<br>'+e(p.currency)+' · Annual minimum '+e(p.minimum_annual??'unset')+' · Hourly minimum '+e(p.minimum_gig_hourly??'unset'),1)+
 item('Account checklist',accessSummary()+'<br><small>No sign-in details stored. No automatic account access.</small>',2)+
 item('Public search',cfg.refresh==='daily'?'Daily at '+e(cfg.at)+' device time · Separate approval required':'Manual',3)+
 pick('reviewed','I’ve reviewed these choices',live?'Save this profile to my local folder and rebuild the board offline.':'Download a private setup file for my own copy.',false),
 '<p>Keep your personal files private. If you share the kit, use the original clean ZIP.</p>',live?'Save my setup':'Download setup');
 fields.querySelectorAll('[data-jump]').forEach(el=>el.onclick=()=>jump(+el.dataset.jump));
}
function download(){
 const blob=new Blob([JSON.stringify(cfg,null,2)],{type:'application/json'}),u=URL.createObjectURL(blob),a=document.createElement('a');
 a.href=u;a.download='next-up-setup.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),2000);
}
function complete(){
 let content='';
 if(live){
   content=note('<p><b>Profile saved on this device.</b> You can open the board offline now. Run a public check to fetch current listings.</p>')+
    '<div class="btns">'+button('fetchPublic','Check public sources now','strong')+'<a class="linkBtn" href="/">Open my board →</a></div>'+
    '<div id="result" role="status" class="info"></div>';
   if(cfg.refresh==='daily')content+='<div class="review stack"><h2>Optional daily schedule</h2><p>Requested time · '+e(cfg.at)+' on this computer. Nothing has been installed by this setup.</p>'+button('preview','Preview daily schedule')+'<div id="schedule"></div></div>';
   content+='<p>Bookmark <b>private/index.html</b> in the optional folder for offline use. To return here, run <code>python3 board.py setup</code> again.</p>';
 }else{
   content=note('<p>Keep <b>next-up-setup.json</b> private. Move it into the optional folder, then run the following commands there or ask your coding assistant to run them.</p>')+
   '<pre>python3 board.py apply-setup next-up-setup.json\npython3 board.py setup</pre><p>Use <code>py -3</code> on Windows. Review the loaded profile and choose Save to get the public check and optional scheduling controls. These commands make no external requests.</p>'+button('again','Download my file again')
 }
 shell(5,live?'Your board is ready':'Take your setup with you',live?'Choose your next action. The board can collect public listings without any account sign-ins.':'The browser can prepare your profile. Python applies it and runs the board.',content+
 '<div class="review"><h2>Account checklist</h2><p>'+accessSummary()+'</p><p class="help">Use your own saved searches and alerts. For independent account checks, see the <a target="_blank" href="GIGS.md">account guide</a>.</p></div>',
 '<p>Your profile is yours. Only public sources are eligible for the built-in timer.</p>','');
 actions.innerHTML=button('editAgain','Review settings');$('editAgain').onclick=()=>jump(4);
 $('saveInfo').textContent=live?'Saved to this device':'File mode';
 if(!live){$('again').onclick=download;return}
 $('fetchPublic').onclick=()=>guard(async()=>{
  const b=$('fetchPublic');b.disabled=true;$('result').textContent='Checking public sources. This may take a few minutes. Leave this window open.';
  try{
    const r=await call('refresh',{run:true});$('result').textContent=r.reports+(r.reports===1?' source reported · ':' sources reported · ')+r.warnings+' warnings · '+r.count+' listings on your board. Review Source status for gaps and cached results.';
  }catch(err){$('result').textContent='Refresh incomplete. Check Source status.';throw err}finally{b.disabled=false}
 });
 if($('preview'))$('preview').onclick=()=>guard(async()=>{
   const r=await call('preview');preview=r.approval;
   $('schedule').innerHTML='<pre>'+e(r.preview)+'</pre>'+pick('yesInstall','I want this computer to run the public check every day at '+cfg.at,'This registers a background task for my user account. Keep the folder in place.',false)+
    '<p>'+button('install','Enable daily refresh','strong')+'</p><a target="_blank" href="SCHEDULE.md">Stop or change the schedule</a>';
   $('install').onclick=()=>guard(async()=>{
    if(!tick('yesInstall'))throw Error('Review the preview and tick the box to enable the schedule.');
    const result=await call('enable',{confirm:true,approval:preview});$('schedule').innerHTML='<pre>'+e(result.result)+'</pre><p>Check the first run on your board. <a href="SCHEDULE.md" target="_blank">Manage this schedule</a></p>';
    $('preview').disabled=true;
   })
 })
}
function jump(i){fields.onchange=null;[work,fit,accounts,routine,review,complete][i]()}
async function next(){
 if(step===0)captureWork();
 if(step===1)captureFit(true);
 if(step===2)return startAccounts();
 if(step===3)captureTime(true);
 if(step===4){
   if(!tick('reviewed'))throw Error('Confirm your choices before finishing.');
   if(live)await call('complete',cfg);else download();
   if(!live)try{sessionStorage.removeItem(draftKey)}catch{}
   return jump(5)
 }
 await persist();jump(step+1);
}
async function start(){
 let resume=false;
 if(live){
   session=await call('begin');
   cfg=session.draft||session.saved||defaults();resume=!!session.draft;
 }else try{
  const saved=JSON.parse(sessionStorage.getItem(draftKey)||'null');if(saved&&saved.version===1){cfg=saved;resume=true}
 }catch{}
 if(resume&&cfg.account_mode==='choose'){
   query=sites.filter(r=>cfg.accounts[r.id]!=='skipped');pointer=query.findIndex(r=>!cfg.accounts[r.id]);
   if(pointer>=0){visit();$('saveInfo').textContent='Resumed your draft';return}
 }
 if(cfg.refresh&&cfg.account_mode){jump(4);$('saveInfo').textContent=resume?'Resumed your draft':'Saved preferences';return}
 jump(cfg.account_mode?3:0);
 $('saveInfo').textContent=resume?'Resumed your draft':live?'Local setup':'File mode';
}
guard(start);
