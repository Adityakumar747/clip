// Run against a local production build on port 37731. All non-local requests are intercepted.
const {chromium}=require('playwright'), assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--disable-gpu']});
 try{
 for(const width of [390,1440]){
 const p=await b.newPage({viewport:{width,height:900},hasTouch:width<500,isMobile:width<500});
 let sent;
 await p.route('**/*',r=>{
 const u=new URL(r.request().url());
 if(u.pathname==='/api/jobs' && r.request().method()==='POST'){sent=r.request().postDataJSON();return r.fulfill({json:{job_id:'test'},headers:{'Access-Control-Allow-Origin':'*'}})}
 if(u.origin==='http://127.0.0.1:37731')return r.continue();
 return r.abort()
 });
 p.setDefaultTimeout(5500);
 const btn=name=>p.getByRole('button',{name,exact:true});
 await p.goto('http://127.0.0.1:37731');
 await btn('Auto Edit').click();
 await btn('Find clips').click();
 assert.equal(await btn('Podcast').count(),0);
 await btn('Auto Edit').click();
 await btn('Orbit').click();
 assert(await p.getByLabel('3D tracking').isChecked());
 assert(await p.getByLabel('Avoid faces').isChecked());
 await p.getByText('Style library · 384 variations').click();
 await p.getByLabel('Search styles').fill('neon halo orbit ice');
 await p.getByRole('button',{name:/Neon halo.*Orbit.*Ice/}).click();
 await p.getByText('Style library · 384 variations').click();
 await btn('Behind person').click();
 await p.getByLabel('Title text').fill('CREATE');
 await p.getByLabel('Background behind subject').selectOption('blur');
 await btn('Add layer').click();
 await btn('RGB split').click();
 await p.getByLabel('Title text').fill('BIG');
 await btn('Podcast').click();
 await p.getByLabel('Preset name').fill('Creator A');
 await btn('Save').click();
 await btn('High energy').click();
 await p.reload();
 await btn('Auto Edit').click();
 await btn('Creator A').click();
 await p.getByLabel('Title text').waitFor();
 assert.equal(await p.getByLabel('Sound effects').inputValue(),'off');
 await p.waitForTimeout(400);
 assert.equal(await p.locator('section[aria-label="Creator presets"] [aria-pressed=true]').count(),1);
 await p.evaluate(()=>window.scrollTo(0,0));
 await p.screenshot({path:require('node:path').join(require('node:os').tmpdir(),'clipstudio-auto-'+width+'.png')});
 assert(await p.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
 p.on('dialog',d=>d.accept());
 await btn('Delete Creator A').click();
 await btn('Creator A').waitFor({state:'hidden'});
 await btn('High energy').click();
 await p.getByLabel("Video URL").fill('https://example.org/sample');
 await btn('Edit with this style').click();
 for(let i=0; !sent && i<50; i++) await p.waitForTimeout(100);
 assert.equal(sent.title_fx.length,2);
 assert(sent.title_fx[0].background==="blur" && sent.title_fx[0].behind && sent.title_fx[1].finish==='glitch' && sent.title_fx[1].text==='BIG');
 assert(sent.auto_edit && sent.detect_length && sent.clip_count===3 && sent.story_edit && sent.beat_sync && sent.music_file==='studio_lofi' && sent.zoom_intensity==='dynamic' && sent.sfx_intensity==='viral');
 console.log('passed',width);
 await p.close()
 }
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
