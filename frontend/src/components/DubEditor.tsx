'use client';

import { useEffect, useState } from 'react';
import { Download, FileAudio2, Languages, Plus, Scissors, Trash2 } from 'lucide-react';
import { API_BASE_URL } from '@/lib/constants';

type Props = {path:string; transcript:string; localOnly:boolean; onSaved:()=>void};
type Language='hi'|'en';
type Cue = {start:number; end:number; text:string; speaker:'A'|'B'; language?:Language};
type Voices=Record<Language,Record<'A'|'B',{name:string;installed:boolean}>>;
type Info = {duration:number; can_recompose:boolean; lines:Cue[]; voices:Voices; music:boolean; sfx:boolean};
type Export = {url:string; srt_url?:string; warning?:string};

async function call<T>(url:string, body?:object, signal?:AbortSignal):Promise<T> {
  const response=await fetch(API_BASE_URL+url,{
    method:body?'POST':'GET', signal, cache:'no-store',
    headers:body?{'Content-Type':'application/json'}:undefined, body:JSON.stringify(body)
  });
  const result=await response.json();
  if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'Check the text and timing for each line.');
  return result;
}

const round=(n:number)=>Math.round(n*1000)/1000;

export default function DubEditor({path,transcript,localOnly,onSaved}:Props){
  const [info,setInfo]=useState<Info>();
  const [language,setLanguage]=useState<Language>('hi');
  const [music,setMusic]=useState(true);
  const [sfx,setSfx]=useState(true);
  const [legacy,setLegacy]=useState(false);
  const [script,setScript]=useState<string>();
  const [timed,setTimed]=useState(false);
  const [lines,setLines]=useState<Cue[]>([]);
  const [burn,setBurn]=useState(true);
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const [output,setOutput]=useState<Export>();
  const words=script??transcript;

  useEffect(()=>{
    const request=new AbortController();
    call<Info>(path+'/dub-lines',undefined,request.signal)
      .then(state=>{setInfo(state);setLines(state.lines)})
      .catch(e=>{if(!request.signal.aborted)setError(e.message)});
    return ()=>request.abort();
  },[path]);

  function change(index:number,patch:Partial<Cue>){
    setLines(old=>old.map((line,i)=>i===index?{...line,...patch}:line));
  }
  function add(){
    if(!info)return;
    const start=lines.at(-1)?.end??0;
    setLines([...lines,{start,end:round(Math.min(start+4, info.duration)),text:'',speaker:'A'}]);
  }
  function split(index:number){
    const line=lines[index];
    const middle=round((line.start+line.end)/2);
    const tokens=line.text.trim().split(/\s+/);
    const second=tokens.splice(Math.ceil(tokens.length/2));
    setLines([...lines.slice(0,index),
      {...line,end:middle,text:tokens.join(' ')},
      {...line,start:middle,text:second.join(' '),speaker:line.speaker==='A'?'B':'A'},
      ...lines.slice(index+1)]);
  }
  async function run(action: 'clean'|'dub'|'translate', index?:number){
    if(busy||!info)return;
    setBusy(action);
    setError('');
    try{
      if(action==='translate'){
        if(localOnly)throw Error('Local only is on. Enter a translation manually.');
        const text=index===undefined?words:lines[index].text;
        const out=await call<{text:string}>(path+'/translate',{language:index===undefined?language:lines[index].language||language,text});
        if(index===undefined)setScript(out.text);
        else change(index,{text:out.text});
      }else{
        setOutput(undefined);
        const result=await call<Export>(path+'/'+action,action==='clean'?{}:{
          language,burn:info.can_recompose&&burn,music,sfx,allow_existing_text:!info.can_recompose&&legacy,
          ...(timed?{lines}:{text:words})
        });
        setOutput(result);
        onSaved();
      }
    }catch(e){
      setError(e instanceof Error?e.message:'Could not finish this export.');
    }finally{setBusy('')}
  }

  const bad=lines.findIndex((l,i)=>!l.text.trim()||!Number.isFinite(l.start)||!Number.isFinite(l.end)||
    l.start<0||l.end-l.start<.15||l.end>(info?.duration??0)+.05||(i>0&&l.start<lines[i-1].end));
  const chars=timed?lines.reduce((n,l)=>n+l.text.length,0):words.length;
  const invalid=timed?(!lines.length||bad>=0):!words.trim();
  const usesHindi=timed?lines.some(l=>(l.language||language)==='hi'):language==='hi';
  const missingB=timed&&info&&lines.some(l=>l.speaker==='B'&&!info.voices[l.language||language].B.installed);
  return <section className="cs-tools min-w-0">
    <div className="cs-row"><h3>Dub a copy</h3><span className="cs-small">{info?info.duration.toFixed(2)+' s · On-device voice':'Reading clip…'}</span></div>
    <fieldset disabled={!!busy||!info} className="cs-tools min-w-0">
      <div className="cs-flex">
        <select aria-label="Voice language" value={language} onChange={e=>setLanguage(e.target.value as Language)}>
          <option value="hi">Hindi</option><option value="en">English</option>
        </select>
        <div className="cs-mode">
          <button aria-pressed={!timed} onClick={()=>setTimed(false)}>Script</button>
          <button aria-pressed={timed} onClick={()=>{if(!lines.length&&info)setLines([{start:0,end:info.duration,text:words,speaker:'A'}]);setTimed(true)}}>Timed lines</button>
        </div>
      </div>
      {timed?<><p className="cs-small">Choose a language and voice for each line. Start and end are in seconds.</p>
        {lines.some(l=>l.speaker==='B'&&(l.language||language)==='hi')&&<p className="cs-small">Before publishing, check the Pratham model and dataset terms in the local voice setup guide.</p>}
        {missingB&&<p className="cs-small">Voice B is missing for a selected language. It will use a lower pitch of A. Install the second voices from the backend folder with <code>python -m app.voice --install-secondary</code>.</p>}
        <div className="cs-tools max-h-96 overflow-y-auto pr-1">
          {lines.map((line,i)=><div className="cs-card cs-tools" key={i}>
            <div className="cs-row">
              <span className="cs-small">Line {i+1}</span>
              <div className="cs-flex">
                <button aria-label={'Split line '+(i+1)} title="Split line" disabled={lines.length>=48||line.end-line.start<.31} onClick={()=>split(i)}><Scissors size={15}/></button>
                <button aria-label={'Remove line '+(i+1)} onClick={()=>setLines(lines.filter((_,j)=>i!==j))}><Trash2 size={15}/></button>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label>Language<select value={line.language||''} onChange={e=>change(i,{language:e.target.value as Language||undefined})}>
                <option value="">Default</option><option value="hi">Hindi</option><option value="en">English</option>
              </select></label>
              <label>Voice<select value={line.speaker} onChange={e=>change(i,{speaker:e.target.value==='B'?'B':'A'})}>
                {(['A','B'] as const).map(id=>{
                  const voice=info?.voices[line.language||language][id];
                  return <option key={id} value={id}>{id} · {voice?.installed?voice.name:id==='A'?'Missing':'Lower A'}</option>;
                })}
              </select></label>
              {(['start','end'] as const).map(field=><label key={field}>{field==='start'?'Start':'End'}
                <input type="number" step=".001" min={0} max={info?.duration} value={Number.isFinite(line[field])?line[field]:''}
                  onChange={e=>change(i,{[field]:e.target.valueAsNumber})}/>
              </label>)}
            </div>
            <textarea aria-label={'Line '+(i+1)} rows={2} maxLength={6000} value={line.text} onChange={e=>change(i,{text:e.target.value})}/>
            {!localOnly&&<button disabled={!line.text.trim()} onClick={()=>run('translate',i)}><Languages size={15}/> Translate line</button>}
          </div>)}
        </div>
        <button disabled={lines.length>=48||(info?.duration??0)-(lines.at(-1)?.end??0)<.15} onClick={add}><Plus size={15}/> Add line</button>
        {bad>=0&&<p className="cs-small">Check line {bad+1}. Give each line text and at least 0.15 seconds without overlapping the next one.</p>}
      </>:<>
        <label>Voiceover script<textarea rows={4} maxLength={6000} value={words} onChange={e=>setScript(e.target.value)} placeholder="Write your voiceover or translate the transcript"/></label>
        {!localOnly&&<button disabled={!words.trim()} onClick={()=>run('translate')}><Languages size={15}/> Translate script</button>}
      </>}
      <div className="cs-row">
        <span className={chars>6000?'cs-error':'cs-small'}>{chars.toLocaleString()} / 6,000 characters</span>
        <button onClick={()=>timed?setLines(info?.lines||[]):setScript(undefined)}>Reset {timed?'lines':'script'}</button>
      </div>
      <p className="cs-small">{localOnly?'Local only is on. Enter the translated text yourself.':'Translation sends the selected text to a configured Groq or Gemini account. Check names and numbers before exporting.'}</p>
      {usesHindi&&<p className="cs-small">Both Hindi voices list CC BY-NC-SA 4.0 training data. Review usage terms before commercial use.</p>}
      {info?.can_recompose?<><label className="cs-flex"><input type="checkbox" checked={burn} onChange={e=>setBurn(e.target.checked)}/> Burn translated captions into MP4</label>
        {info.music&&<label className="cs-flex"><input type="checkbox" checked={music} onChange={e=>setMusic(e.target.checked)}/> Keep music</label>}
        {info.sfx&&<label className="cs-flex"><input type="checkbox" checked={sfx} onChange={e=>setSfx(e.target.checked)}/> Keep sound effects</label>}
        <p className="cs-small">Rebuild from source without the original title or captions. The SRT follows the synthesized phrases.</p></>:
        info&&<label className="cs-flex"><input type="checkbox" checked={legacy} onChange={e=>setLegacy(e.target.checked)}/> Original edit unavailable. Keep existing on-screen text and replace all audio.</label>}
      <div className="cs-flex">
        <button className="cs-go" disabled={invalid||chars>6000||(!info?.can_recompose&&!legacy)} onClick={()=>run('dub')}><FileAudio2 size={16}/> Create dubbed MP4</button>
        {info?.can_recompose&&<button onClick={()=>run('clean')}>Clean master</button>}
      </div>
    </fieldset>
    <div aria-live="polite">{busy&&(busy==='translate'?'Translating…':'Rendering a new copy…')}{error&&<p className="cs-error">{error}</p>}</div>
    {output&&<><video src={API_BASE_URL+output.url} controls playsInline/>
      {output.warning&&<p className="cs-small">{output.warning}</p>}
      <div className="cs-flex"><Download size={16}/><a href={API_BASE_URL+output.url} download>{output.srt_url?'Dubbed MP4':'Clean master'}</a>
        {output.srt_url&&<a href={API_BASE_URL+output.srt_url} download>Translated SRT</a>}
      </div>
    </>}
  </section>
}
