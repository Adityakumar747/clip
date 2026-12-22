const {test,afterEach}=require('node:test');
const assert=require('node:assert/strict');
const {JSDOM}=require('jsdom');
const dom=new JSDOM('<!DOCTYPE html><html><body></body></html>',{url:'http://localhost/'});
for(const key of ['window','document','localStorage','HTMLElement','HTMLVideoElement','Event','Node','MutationObserver','Element'])global[key]=dom.window[key];
window.matchMedia=()=>({matches:false,addEventListener(){},removeEventListener(){}});
window.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
window.HTMLDialogElement.prototype.close=function(){this.open=false;};
window.HTMLElement.prototype.scrollTo=()=>{};
window.HTMLMediaElement.prototype.pause=()=>{};
require.extensions['.css']=()=>{};
const React=require('react');
const {render,cleanup,fireEvent,screen,act}=require('@testing-library/react');
const Creator=require('../src/components/JobForm').default;
const Review=require('../src/components/PreRenderReview').default;
const packs=require('../src/components/editPacks.json');
const {compareWords,excerptSrt}=require('../src/components/speechComparison');
const upload={filename:'aaaaaaaa_test.mp4',duration:12,video_path:'/uploads/test.mp4',has_audio:true};
const caps={max_upload_mb:1024,free_bytes:1e10,rvm:false,local_whisper:true};
const reply=body=>({ok:true,json:async()=>body});
const calls=[];
let missing=false;
global.fetch=async(url,options={})=>{
  if(url.endsWith('/vision/providers'))return reply({providers:{groq:'vision-test',anthropic:'claude-test'}});
  if(url.endsWith('/capabilities'))return reply(caps);
  if(url.endsWith('/transfers'))return reply({offset:999,result:upload});
  if(url.includes('/upload-video'))return reply(upload);
  if(url.includes('/drafts/'))return reply({version:0,draft:null});
  if(options.method==='HEAD')return {ok:!missing};
  return {ok:false,status:404,json:async()=>({})};
};
afterEach(()=>{cleanup();calls.length=0;localStorage.clear();missing=false;});
const flush=async()=>act(async()=>{await new Promise(r=>setTimeout(r,6));});
async function mount(){
  render(React.createElement(Creator,{isLoading:false,onSubmit:v=>{calls.push(v);}}));
  await flush();
}
function named(label){
  const el=document.querySelector('[aria-label="'+label+'"]');
  assert.ok(el,'Missing '+label);
  return el;
}
const click=label=>fireEvent.click(named(label));
const text=label=>fireEvent.click(screen.getByText(label,{exact:true,selector:'button'}));
const write=(label,value)=>fireEvent.change(named(label),{target:{value}});
test('Vision API uses one-job opt-in and Local only clears that choice',async()=>{
  await mount();click('Choose video with Sky Portfolio');
  fireEvent.change(document.querySelector('input[hidden][type=file]'),{target:{files:[new File(['video'],'test.mp4',{type:'video/mp4'})]}});
  await flush();await flush();
  assert.equal(calls.at(-1).vision_provider,'offline');
  fireEvent.click(screen.getByLabelText('AI Creative Director'));
  const selector=named('Vision analysis');
  assert.equal(selector.value,'offline');
  assert.equal(selector.querySelector('[value="gemini"]').disabled,true);
  write('Vision analysis','groq');
  assert.match(document.getElementById('vision-note').textContent,/220 transcript characters/);
  text('Create video');await flush();
  assert.equal(calls.at(-1).vision_provider,'groq');
  assert.equal(selector.value,'offline');
  write('Vision analysis','anthropic');
  fireEvent.click(screen.getByLabelText('Local only'));
  assert.equal(selector.disabled,true);
  assert.equal(selector.value,'offline');
  text('Create video');await flush();
  assert.equal(calls.at(-1).vision_provider,'offline');
  fireEvent.click(screen.getByLabelText('Local only'));
  write('Vision analysis','anthropic');await flush();
  cleanup();await mount();await flush();
  assert.equal(named('Vision analysis').value,'offline');
});
test('Creative Director opts in, respects muted layers and restores original settings',async()=>{
  await mount();text('Use sample');
  const toggle=screen.getByLabelText('AI Creative Director');
  assert.equal(toggle.checked,false);
  const pack=packs.find(p=>p.roll==='off');
  click('Apply '+pack.name);
  text('Create video');await flush();
  assert.equal(calls.at(-1).creative_director,false);
  assert.equal(calls.at(-1).broll_intensity,'off');
  fireEvent.click(toggle);text('Create video');await flush();
  assert.equal(calls.at(-1).creative_director,true);
  assert.equal(calls.at(-1).broll_intensity,'balanced');
  assert.notEqual(calls.at(-1).sfx_intensity,'off');
  fireEvent.click(toggle);text('Create video');await flush();
  assert.equal(calls.at(-1).broll_intensity,'off');
  fireEvent.click(toggle);
  text('Edit layers');click('B-roll');click('Sound effects');click('Close settings');
  click('Edit sample with Sky Portfolio');await flush();
  assert.equal(calls.at(-1).broll_intensity,'off');
  assert.equal(calls.at(-1).sfx_intensity,'off');
});
test('C04 C05 C20 C22 manual opener, undo, lock, explicit off switches, no depth model',async()=>{
  await mount();text('Use sample');click('Apply Sky Portfolio');
  write('Opening title','The golden hour');
  click('Apply Crimson Founder');assert.equal(named('Opening title').value,'The golden hour');
  text('Undo style');assert.equal(named('Apply Sky Portfolio').getAttribute('aria-pressed'),'true');
  text('Edit layers');click('Lock titles across styles');click('Music');click('Close settings');
  click('Apply Evergreen Journal');text('Create video');await flush();
  const job=calls.at(-1);
  assert.equal(job.title_fx[0].text,'The golden hour');
  assert.equal(job.title_fx[0].auto_text,false);
  assert.equal(job.title_fx[0].behind,false);
  assert.equal(job.title_fx[0].background,'original');
  assert.equal(job.edit_pack.id,'sky');assert.equal(job.locks.titles,true);
  assert.equal(job.music_file,'none');assert.equal(job.beat_sync,false);
  text('Edit layers');click('Lock titles across styles');click('Titles');click('Close settings');
  click('Edit sample with Crimson Founder');await flush();
  assert.deepEqual(calls.at(-1).title_fx,[]);assert.equal(calls.at(-1).music_file,'none');
});
test('C05 muted title and music remain muted after reopening and changing styles',async()=>{
  await mount();text('Use sample');write('Opening title','Keep this');
  text('Edit layers');click('Titles');click('Music');click('Close settings');await flush();
  cleanup();await mount();
  click('Apply Crimson Founder');click('Apply Comment Pop');click('Edit sample with Evergreen Journal');await flush();
  assert.deepEqual(calls.at(-1).title_fx,[]);
  assert.equal(calls.at(-1).music_file,'none');
  text('Edit layers');click('Titles');click('Music');click('Close settings');
  assert.equal(named('Opening title').value,'Keep this');
  text('Create video');assert.equal(calls.at(-1).music_file,'studio_lofi');
});
test('C06 direct pack upload submits exactly once, restores draft and detects a missing upload',async()=>{
  await mount();click('Choose video with Sky Portfolio');
  fireEvent.change(document.querySelector('input[hidden][type=file]'),{target:{files:[new File(['video'],'test.mp4',{type:'video/mp4'})]}});
  await flush();await flush();
  assert.equal(calls.length,1);assert.equal(calls[0].edit_pack.id,'sky');assert.equal(calls[0].url,upload.video_path);
  write('Opening title','A restored draft');await flush();
  cleanup();missing=true;await mount();await flush();
  assert.equal(named('Opening title').value,'A restored draft');
  assert.match(document.body.textContent,/Relink file/);
  text('Create video');await flush();assert.equal(calls.length,1);
});
test('C07 one video ignores previous invalid clip limits',async()=>{
  await mount();text('Find clips');fireEvent.click(document.querySelector('button.config-row[aria-expanded]'));write('Minimum seconds','99');
  assert.match(screen.getByRole('alert').textContent,/Choose 1/);
  text('Auto Edit');text('Use sample');
  click('Edit sample with Crimson Founder');await flush();
  assert.equal(calls.length,1);assert.equal(calls[0].min_len,15);assert.equal(calls[0].clip_count,1);
});
test('C21 each gallery action submits its own settings, including editable sequence fields',async()=>{
  await mount();text('Use sample');
  for(const p of packs){
    click('Edit sample with '+p.name);await flush();
    assert.equal(calls.at(-1).edit_pack.id,p.id);
    assert.equal(calls.at(-1).subtitle_style,p.caption);
    assert.equal(calls.at(-1).title_fx.length,p.layers.length);
  }
  assert.equal(calls.length,packs.length);
  fireEvent.change(screen.getByLabelText('Sequence headline'),{target:{value:'Lens test'}});
  text('Create video');assert.equal(calls.at(-1).edit_pack.headline,'Lens test');
});
test('C21 rendered preview opens first and changing graphics invalidates it',async()=>{
  const candidate={clip_index:1,enabled:true,start:0,end:12,duration:12,keep_segments:[[0,12]],
    rendered_clip_url:'/edit.mp4',rendered_updated_at:9,title:'Clip',edit_plan:{layers:{titles:true},design:{id:'sky',cards:true,headline:'Art',keyword:'',handle:''}}};
  render(React.createElement(Review,{jobData:{job_id:'draft',review_candidates:[candidate],source_url:'/input.mp4',source_duration:12}}));
  await flush();
  assert.match(document.querySelector('video').src,/edit.mp4/);
  fireEvent.change(screen.getByLabelText('Sequence headline'),{target:{value:'New words'}});
  assert.match(document.querySelector('video').src,/input.mp4/);
  assert.equal(document.querySelector('a[download]'),null);
});
test('Reduced motion applies immediately to the active pack',async()=>{
  await mount();text('Use sample');
  fireEvent.click(screen.getByLabelText('Reduced motion'));
  click('Edit sample with Sky Portfolio');await flush();
  assert.equal(calls.at(-1).zoom_intensity,'off');
  assert.equal(calls.at(-1).sfx_intensity,'off');
  assert.ok(calls.at(-1).title_fx.every(fx=>fx.motion==='fade'));
  assert.equal(calls.at(-1).edit_pack.reduced,true);
});
test('C17 speech comparison preserves meaning-bearing numbers and exports timed text',()=>{
  assert.deepEqual(compareWords('मैं १२ रुपये','मैं 12 रुपये'),{edits:0,count:3});
  assert.equal(compareWords('I paid ₹1,200','I paid ₹200').edits,1);
  assert.match(excerptSrt([{start:.11,end:1.33,text:'Hi'}]),/00:00:00,110 --> 00:00:01,330/);
});

test('Story beats seek across a cut and speed change and expire after trimming',async()=>{
  const {emptyPlan,rebasePlan}=require('../src/components/editorTimeline');
  const keep_segments=[[2,6],[9,13]];
  const beats=[{role:'reason',start:4,end:6,text:'Because the orbit tilts.',keywords:['orbit']}];
  const edit_plan={...emptyPlan(keep_segments),story:{beats}};
  const candidate={clip_index:1,enabled:true,start:2,end:13,duration:4,speed:2,keep_segments,
    rendered_clip_url:'/edit.mp4',rendered_updated_at:9,title:'Clip',edit_plan};
  render(React.createElement(Review,{jobData:{job_id:'story',review_candidates:[candidate],source_url:'/input.mp4',source_duration:15}}));
  await flush();
  fireEvent.click(screen.getByText(beats[0].text));
  assert.equal(document.querySelector('video').currentTime,2);
  text('Show source');
  fireEvent.click(screen.getByText(beats[0].text));
  assert.equal(document.querySelector('video').currentTime,9);
  assert.deepEqual(rebasePlan(edit_plan,keep_segments,2,1).story.beats,beats);
  assert.equal(rebasePlan(edit_plan,[[3,6],[9,13]]).story.beats,undefined);
});

test('New gallery search and local story assembly hand off the selected template once',async()=>{
  const original=global.fetch;
  let created;
  global.fetch=async(url,options={})=>{
    if(url.endsWith('/api/stories')){
      if(options.method==='POST'){created=JSON.parse(options.body);return reply({id:'story1'});}
      return reply([]);
    }
    if(url.endsWith('/api/stories/story1'))return reply({id:'story1',name:'Demo',status:'done',version:1,
      shots:[],assets:{},history:[],result:{...upload,video_path:'/uploads/assembled.mp4'}});
    return original(url,options);
  };
  try{
    await mount();
    write('Search edit packs','Olive');
    assert.equal(document.querySelectorAll('.pack-grid article').length,1);
    click('Apply Olive Notes');
    fireEvent.click(screen.getByText('Multiple raw clips'));
    await flush();
    fireEvent.change(document.querySelector('dialog[aria-label="Build a story"] input[type=file]'),{
      target:{files:['a.mp4','b.mp4'].map(name=>new File(['video'],name,{type:'video/mp4'}))}});
    text('Build with Olive Notes →');
    await flush();await flush();
    assert.equal(created.auto_render,true);
    assert.equal(calls.length,1);
    assert.equal(calls[0].url,'/uploads/assembled.mp4');
    assert.equal(calls[0].local_only,true);
    assert.equal(calls[0].review_before_render,true);
    assert.equal(calls[0].edit_pack.id,'olive');
  }finally{global.fetch=original;}
});

test('Director edits title and timing locally, invalidating old proof', async()=>{
  const file=require.resolve('../src/components/Remotion/LiveReview');
  const mod=require(file);
  const Module=require('module');
  const before=Module._load;
  const seek=[];
  function Draft({clip,player}){
    React.useImperativeHandle(player,()=>({pause(){},seekTo:f=>seek.push(f)}));
    return React.createElement('output',{'data-testid':'live'},clip.edit_plan.title_fx[0].text);
  }
  const review=require.resolve('../src/components/PreRenderReview');
  const cache=require.cache[review];
  delete require.cache[review];
  Module._load=function(id,...args){return id==='./Remotion/LiveReview'?{...mod,LiveReview:Draft}:before.call(this,id,...args)};
  let Live;
  try { Live=require(review).default; } finally { Module._load=before;require.cache[review]=cache; }
  const candidate={clip_index:1,enabled:true,start:0,end:12,duration:12,keep_segments:[[0,12]],
    rendered_clip_url:'/edit.mp4',rendered_updated_at:9,title:'Clip',edit_plan:{layers:{titles:true},creative_director:{status:'offline'},title_fx:[{text:'Opening',start:0,seconds:2}]}};
  render(React.createElement(Live,{jobData:{job_id:'live',review_candidates:[candidate],source_url:'/input.mp4',source_duration:12}}));
  await flush();
  fireEvent.click(screen.getByText('Live draft'));
  fireEvent.change(screen.getByLabelText('Title 1'),{target:{value:'School'}});
  fireEvent.change(screen.getByLabelText('Title 1 start'),{target:{value:'4'}});
  assert.equal(screen.getByTestId('live').textContent,'School');
  assert.equal(seek.at(-1),Math.round(4.48*30));
  assert.equal(document.querySelector('a[download]'),null);
  assert.equal(screen.queryByText('Watch preview'),null);
  const {rebasePlan}=require('../src/components/editorTimeline');
  const trimmed=rebasePlan({...candidate.edit_plan,keep_segments:[[0,12]]},[[1,12]]);
  assert.deepEqual(trimmed.creative_director,{status:'timeline edited',scenes:[]});
});

test('Connections keeps credentials out of storage, switches models, removes settings and checks the bridge',async t=>{
  const Connections=require('../src/components/Connections').default;
  const previous=global.fetch;
  t.after(()=>{global.fetch=previous});
  const provider={id:'groq',name:'Groq',model:'vision',models:['vision','beta'],configured:false,source:'none',verified:false};
  const assistant={id:'codex',name:'Codex',steps:'Setup guide',read:'read config',edit:'edit config'};
  const requests=[];
  global.fetch=async(url,init)=>{
    if(init.method==='GET')return reply({providers:[{...provider}],assistants:[assistant],tools:['start_edit']});
    assert.equal(init.headers['X-ClipStudio'],'connections');
    requests.push([url,init.method,JSON.parse(init.body||'{}')]);
    if(init.method==='PUT')Object.assign(provider,{source:'saved',configured:true,model:'beta'});
    if(init.method==='DELETE')Object.assign(provider,{source:'none',configured:false});
    return reply({ok:true,message:'Checked successfully'});
  };
  render(React.createElement(Connections));await flush();
  const click=async label=>{fireEvent.click(screen.getByRole('button',{name:label}));await flush()};
  const key=screen.getByLabelText('API key');
  assert.equal(key.type,'password');
  assert.ok(screen.getByRole('button',{name:'Save settings'}).disabled);
  fireEvent.change(key,{target:{value:'private-key-example'}});
  fireEvent.change(screen.getByLabelText('Vision model'),{target:{value:'beta'}});
  await click('Test connection');
  assert.match(requests[0][0],/groq\/test$/);
  await click('Save settings');
  assert.deepEqual(requests[1][2],{model:'beta',api_key:'private-key-example'});
  assert.equal(key.value,'');
  assert.equal(localStorage.length,0);
  await click('Remove settings');
  await click('Confirm removal');
  assert.equal(requests[2][1],'DELETE');
  await click('Editing assistants');
  assert.ok(screen.getByText('read config'));
  await click('Allow editing');
  assert.ok(screen.getByText('edit config'));
  await click('Check local bridge');
  assert.match(requests.at(-1)[0],/bridge\/check$/);
  assert.ok(screen.getByText('Checked successfully'));
});

test('Local reference template can be saved, reused, adjusted and removed',async t=>{
  const old=global.fetch;
  t.after(()=>{global.fetch=old});
  const style={accent:'#aabbcc',background:'#121212',pace:2.2,contrast:'dark',type_position:'upper',energy:.8,family:'noir',samples:18,cuts:4};
  let uploads=0;
  global.fetch=async(url,init)=>{
    if(!url.endsWith('/api/reference-style'))return old(url,init);
    uploads++;
    assert.equal(init.method,'POST');
    assert.equal(init.body.get('file').name,'reference.mp4');
    return reply({...style,source:'private'});
  };
  await mount();click('Choose video with Sky Portfolio');
  fireEvent.change(document.querySelector('input[hidden][type=file]'),{target:{files:[new File(['video'],'test.mp4',{type:'video/mp4'})]}});
  await flush();await flush();
  fireEvent.click(screen.getByLabelText('AI Creative Director'));
  fireEvent.click(screen.getByLabelText('Local only'));
  const uploadRef=file=>fireEvent.change(named('Style reference file'),{target:{files:[file]}});
  uploadRef(new File(['x'],'invalid.txt'));
  assert.ok(screen.getByText(/Choose a non-empty/));
  uploadRef(new File(['abc'],'reference.mp4',{type:'video/mp4'}));await flush();
  write('Reference style name','My look');
  fireEvent.click(screen.getByRole('button',{name:'Save style'}));
  text('Remove style');
  text('Create video');await flush();
  assert.equal(calls.at(-1).reference_style,undefined);
  write('Saved reference styles','My look');
  write('Reference pace','3');
  text('Create video');await flush();
  assert.deepEqual(calls.at(-1).reference_style,{...style,pace:3});
  assert.equal(calls.at(-1).local_only,true);
  assert.equal(uploads,1);
  click('Delete saved style');text('Delete style');
  assert.equal(document.querySelector('[aria-label="Saved reference styles"]'),null);
  fireEvent.click(screen.getByLabelText('AI Creative Director'));
  text('Create video');await flush();
  assert.equal(calls.at(-1).reference_style,undefined);
});
