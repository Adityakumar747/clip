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
