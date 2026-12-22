'use client';

import React, {useEffect, useRef, useState} from 'react';
import {LockKeyhole, LockKeyholeOpen, Undo2, Layers, Type, Captions, Images, ZoomIn, Volume2, Mic, ArrowRight, Check, ChevronDown, ChevronRight, Clapperboard, FileVideo2, Film, Languages, Link2,
  LoaderCircle, Music2, Palette, Play, Scissors, SlidersHorizontal, Sparkles, Upload, X} from 'lucide-react';
import ReferenceStylePicker,{readStyle} from './ReferenceStyle';
import {API_BASE_URL, COLOR_FILTERS, JobParams, PLAYBACK_SPEEDS, PlaybackSpeed, SUBTITLE_STYLES, VIDEO_QUALITIES} from '@/lib/constants';
import {CropPins, outputLabel, ratios, type Ratio} from './OutputOptions';
import {useStudioDraft} from './useStudioDraft';
import {inspectSourceQuality,uploadVideo} from '@/lib/api';
import {uploadThumbnail} from '@/lib/studioApi';
import {TemplateGallery, type Look} from './QuickStart';
import TitleStudio, {type Title} from './TitleStudio';
import CreatorPresets from './CreatorPresets';
import {Soundtrack, StyleLibrary, defaultAudio, type Recipe} from './StyleLibrary';
import looks from '@/lib/titleLooks.json';
import packs from './editPacks.json';
import SpeechCheck from './SpeechCheck';
import StoryBuilder from './StoryBuilder';
import PackControls from './PackControls';
import type {PackSetup} from '@/lib/constants';
import FullEditPacks, {packCount, packDesign, packNames, type EditPack} from './FullEditPacks';
import './creator.css';

type Props = {onSubmit:(params:JobParams)=>void|Promise<boolean|undefined>;isLoading:boolean};
type Source = {url:string; name:string; filename?:string; duration?:number; local?:string; width?:number; height?:number; hasAudio?:boolean; bytes?:number};
const demo:Source={url:'demo:creator',name:'Portrait lighting',duration:17.333,width:720,height:1280,hasAudio:true,local:API_BASE_URL+'/api/demo'};
const visionNames={groq:'Groq',gemini:'Gemini',anthropic:'Claude (Anthropic)',openai:'OpenAI'};
const visionIds=Object.keys(visionNames) as Array<keyof typeof visionNames>;
type Vision=NonNullable<JobParams['vision_provider']>;
type Capability={rvm:boolean;local_whisper:boolean;groq:boolean;gemini:boolean;pexels:boolean;max_upload_mb:number;free_bytes:number};
const layerNames=['titles','captions','broll','zooms','sfx','music','clean_audio'] as const;
const uploadedUrl=(filename:string)=>API_BASE_URL+'/api/uploaded/'+encodeURIComponent(filename);
const panels=['Layers','Title','Captions','Effects','Sound','Output','Presets'] as const;
type Panel = typeof panels[number];
const initial = packs.find(p=>p.id==='sky')!;
const starter=packDesign(initial,false);
function recipeFor(item:Look): Recipe {
  const fast=['Dynamic','Playful','FX'].includes(item.group);
  const vibe=item.group==='Creators'?'podcast':fast?'viral':item.group==='Spatial'?'educate':'story';
  const caption=({Depth:'bebas_impact',Dynamic:'hormozi_pop',Creators:'clean_creator',Editorial:'editorial_bold',
    Spatial:'space_tech',FX:'impact_1word',Playful:'active_box',Retro:'bold_karaoke_yellow'} as Record<string,string>)[item.group];
  const title:Title={...item.fx,auto_text:true,face_safe:true};
  return {sample:item.id,family:item.label,name:item.label,color:item.fx.color,caption,chunk:fast?2:4,vibe,
    motion:item.fx.motion,title,zoom:fast?'dynamic':'subtle',sfx:fast?'light':'off'};
}
function time(s:number){
  return Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0');
}
function message(e:unknown){
  return e instanceof Error?e.message:'Something went wrong. Please try again.';
}
export default function JobForm(props:Props){
  const [session,setSession]=useState(0);
  return <CreateSession key={session} {...props} reset={()=>setSession(n=>n+1)}/>;
}
function CreateSession({onSubmit,isLoading,reset}:Props&{reset:()=>void}) {
  const [source,setSource]=useState<Source>();
  const [showLink,toggleLink]=useState(false);
  const [address,setAddress]=useState('');
  const [auto,setAuto]=useState(true);
  const [detect,setDetect]=useState(true);
  const [language,setLanguage]=useState('auto');
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const [drag,setDrag]=useState(false);
  const file=useRef<HTMLInputElement>(null);
  const modal=useRef<HTMLDialogElement>(null);
  const player=useRef<HTMLDialogElement>(null);
  const [watch,setWatch]=useState<Source>();
  const [after,setAfter]=useState(true);
  const [panel,setPanel]=useState<Panel>('Title');
  const [kit,setKit]=useState<Recipe>(starter.recipe);
  const [design,setDesign]=useState<PackSetup|undefined>({id:initial.id,headline:'',keyword:'',handle:'',cards:true});
  const [musicMuted,muteMusic]=useState(false);
  const nextUpload=useRef(false);
  useEffect(()=>{
    const el=file.current;
    const cancel=()=>{nextUpload.current=false;};
    el?.addEventListener('cancel',cancel);
    return ()=>el?.removeEventListener('cancel',cancel);
  },[]);
  const pending=useRef(false);
  const [actionId,setActionId]=useState(0);
  const [titles,setTitles]=useState<Title[]>([kit.title,...starter.accents]);
  const [audio,setAudio]=useState({...defaultAudio,file:'studio_lofi',volume:initial.music,sync:true});
  const [musicBusy,setMusicBusy]=useState(false);
  const [count,setCount]=useState(3);
  const [min,setMin]=useState(15);
  const [max,setMax]=useState(60);
  const [topic,setTopic]=useState('');
  const [details,expand]=useState(false);
  const [review,setReview]=useState(true);
  const [story,setStory]=useState(true);
  const [clean,setClean]=useState(initial.clean);
  const [titlesOn,setTitlesOn]=useState(true);
  const [captionsOn,setCaptionsOn]=useState(true);
  const [pinned,setPinned]=useState<Partial<Pick<Recipe,'zoom'|'sfx'>>>({});
  const [last,setLast]=useState({audio:defaultAudio,zoom:'subtle',sfx:'light',roll:'balanced'});
  const [packRoll,setRoll]=useState(initial.roll);
  const [sfxMuted,setSfxMuted]=useState(false);
  const [rollMuted,setRollMuted]=useState(false);
  const [reference,setReference]=useState<JobParams['reference_style']>();
  const [director,setDirector]=useState(false);
  // Consent is deliberately excluded from the draft, undo and style snapshots.
  const [vision,setVision]=useState<Vision>('offline');
  const [models,setModels]=useState<Record<string,string>>({});
  const [framing,frame]=useState<JobParams['framing']>('auto');
  const [grade,setGrade]=useState(initial.grade);
  const [name,setName]=useState('');
  const [quality,setQuality]=useState('best');
  const [ratio,setRatio]=useState<NonNullable<JobParams['aspect_ratio']>>('9:16');
  const [pins,setPins]=useState({left:.25,right:.75,center:.5});
  const [locks,setLocks]=useState<Record<string,boolean>>({});
  const [missing,setMissing]=useState('');
  const [capability,setCapability]=useState<Capability>();
  const [localOnly,setLocalOnly]=useState(false);
  const [dictionary,setDictionary]=useState('');
  const [progress,setProgress]=useState<number>();
  const [lowMotion,setLowMotion]=useState(false);
  const [gallery,setGallery]=useState<'packs'|'titles'>('packs');
  const [speed,setSpeed]=useState<PlaybackSpeed>(1);
  const [provider,setProvider]=useState('auto');
  const [hint,setHint]=useState('');
  const [thumb,setThumb]=useState<{path:string;url:string}>();
  const [promo,setPromo]=useState(5);
  const [qualityWarning,setQualityWarning]=useState('');
  const [drawerError,setDrawerError]=useState('');
  const [brandKits,setBrandKits]=useState<{name:string;color:string;filter:string;caption:string;zoom:string;sfx:string;framing:JobParams['framing']}[]>([]);
  const ready=!busy&&!musicBusy&&!isLoading;
  const isDemo=source?.url===demo.url;
  const long=!auto||(detect&&((source?.duration??0)>90));
  const unknownLength=auto&&detect&&!source?.duration;
  const rangeActive=long||unknownLength;
  const invalidRange=min>max||min<5||min>120||max>180||max<15||count<1||count>80||![min,max,count].every(Number.isInteger);
  const roll=director&&!locks.broll?(rollMuted?'off':packRoll==='off'?'balanced':packRoll):packRoll;
  const sfx=director&&!locks.sfx?(sfxMuted||lowMotion?'off':kit.sfx==='off'?'light':kit.sfx):kit.sfx;
  const style={design,musicMuted,kit,ratio,titles,titlesOn,captionsOn,audio,roll:packRoll,rollMuted,sfxMuted,clean,grade,pinned,last,framing,pins,locks,story,speed,language,dictionary,hint,lowMotion};
  const [before,setBefore]=useState<typeof style>();
  function restoreStyle(s:typeof style){
    setDesign(s.design);muteMusic(!!s.musicMuted);
    setRatio(s.ratio);setKit(s.kit);setTitles(s.titles);setTitlesOn(s.titlesOn);setCaptionsOn(s.captionsOn);setAudio(s.audio);setRoll(s.roll);setRollMuted(!!s.rollMuted);setSfxMuted(!!s.sfxMuted);
    setClean(s.clean);setGrade(s.grade);setPinned(s.pinned);setLast(s.last);frame(s.framing);setPins(s.pins);setLocks(s.locks);
    setStory(s.story);setSpeed(s.speed);setLanguage(s.language);setDictionary(s.dictionary);setHint(s.hint);setLowMotion(s.lowMotion);
    setBefore(undefined);
  }
  const snapshot={...style,gallery,source:source&&{...source,local:undefined},showLink,address,auto,detect,count,min,max,topic,
    details,review,name,quality,ratio,provider,localOnly,director,reference,thumb,promo};
  const draft=useStudioDraft('creator:v3',snapshot,s=>{
    if(!s.kit?.title||!Array.isArray(s.titles)||!s.locks||!s.pins||!s.audio||!s.last)return false;
    if(s.source?.url===demo.url)setSource(demo);
    else setSource(s.source&&{...s.source,local:s.source.filename?uploadedUrl(s.source.filename):undefined});
    setVision("offline");
    restoreStyle(s);setGallery(s.gallery||'titles');toggleLink(s.showLink);setAddress(s.address);setAuto(s.auto);setDetect(s.detect);
    setCount(s.count);setMin(s.min);setMax(s.max);setTopic(s.topic);expand(s.details);setReview(s.review);
    setName(s.name);setQuality(s.quality);setRatio(s.ratio);setProvider(s.provider);setLocalOnly(s.localOnly);setDirector(!!s.director);setReference(readStyle(s.reference));
    setThumb(s.thumb);setPromo(s.promo);
    return true;
  });
  const needsDepth=!!(titlesOn&&titles.some(t=>t.behind||t.background!=='original')&&capability&&!capability.rvm);
  const foreground=(title:Title)=>capability?.rvm===false?{...title,behind:false,spatial:false,background:'original'}:title;
  const actualTitles=titles.map(foreground);
  const mutedCopy=titles[0]?.auto_text===false;
  const services=[capability?.groq&&'Groq (audio and transcript)',capability?.gemini&&'Gemini (text)',roll!=='off'&&capability?.pexels&&'Pexels (stock queries)'].filter(Boolean);
  useEffect(()=>{
    const controller=new AbortController();
    fetch(API_BASE_URL+'/api/vision/providers',{cache:'no-store',signal:controller.signal})
      .then(r=>r.ok?r.json():undefined).then(data=>{
        if(data?.providers&&!controller.signal.aborted)setModels(Object.fromEntries(
          visionIds.filter(k=>typeof data.providers[k]==='string'&&data.providers[k].trim()).map(k=>[k,data.providers[k]])));
      }).catch(()=>{});
    fetch(API_BASE_URL+'/api/capabilities',{cache:'no-store',signal:controller.signal})
      .then(r=>r.ok?r.json():undefined).then(c=>{if(c)setCapability(c);}).catch(()=>{});
    return ()=>controller.abort();
  },[]);
  useEffect(()=>{
    const controller=new AbortController();
    if(source?.filename&&!source.local?.startsWith('blob:')){
      fetch(uploadedUrl(source.filename),{method:'HEAD',signal:controller.signal,cache:'no-store'}).then(r=>{
        if(!r.ok&&!controller.signal.aborted)setMissing(source.filename!);
      }).catch(()=>{});
    }
    return ()=>controller.abort();
  },[source]);
  const short=auto&&!long;
  const sampleUrl=watch?.url===demo.url&&after?(design?'/pack-previews/'+design.id+'.mp4?v=3':'/creator-showcase.mp4'):watch?.local;
  useEffect(()=>{
    const url=source?.local;
    return ()=>{if(url?.startsWith('blob:'))URL.revokeObjectURL(url);};
  },[source]);
  useEffect(()=>{
    try{
      const list=JSON.parse(localStorage.getItem('clipstudio.brands.v1')||'[]');
      if(Array.isArray(list))queueMicrotask(()=>setBrandKits(list.filter(k=>k?.name&&k?.caption)));
    }catch{}
  },[]);
  function edit(part:Panel){
    setPanel(part);setDrawerError('');
    if(!modal.current?.open)modal.current?.showModal();
    modal.current?.scrollTo(0,0);
  }
  function apply(recipe:Recipe,pack?:EditPack,accents:Title[]=[]){
    setBefore(style);
    const next={...recipe,...(pack?{}:pinned)};
    if(!locks.titles)setDesign(pack?{...design,id:pack.id,headline:design?.headline??'',handle:design?.handle??'',keyword:design?.keyword??'',
      cards:pack.cards}:undefined);
    if(pack){
      setPinned({});setStory(true);
      if(!locks.broll)setRoll(pack.roll);
      if(!locks.clean_audio)setClean(pack.clean);
      if(!locks.music&&!musicMuted)setAudio({file:pack.music?'studio_lofi':'none',volume:pack.music||.12,sync:!!pack.music});
      frame(pack.framing as JobParams['framing']);
      setGrade(pack.grade);
    }
    if(locks.captions)Object.assign(next,{caption:kit.caption,chunk:kit.chunk,color:kit.color});
    if(locks.zooms)next.zoom=kit.zoom;
    if(locks.sfx)next.sfx=kit.sfx;
    if(locks.titles)Object.assign(next,{sample:kit.sample,title:kit.title});
    setKit(next);
    if(locks.titles)return;
    const first=titles[0];
    const title={...recipe.title};
    if(first){
      if(!first.auto_text)Object.assign(title,{text:first.text,auto_text:false});
      if(first.start!==undefined&&first.start!==kit.title.start)title.start=first.start;
      if(first.seconds!==kit.title.seconds)title.seconds=first.seconds;
    }
    const retained=titles.slice(1).filter(t=>!(t as Title&{packAccent?:boolean}).packAccent||!t.auto_text);
    setTitles([title,...retained,...accents.slice(0,Math.max(0,4-retained.length))]);
  }
  function applyPack(pack:EditPack){
    const {recipe,accents}=packDesign(pack,lowMotion);
    apply(recipe,pack,accents);
  }
  function motionMode(reduced:boolean){
    setLowMotion(reduced);
    const p=packs.find(item=>item.id===design?.id);
    if(!p)return;
    const {recipe,accents}=packDesign(p,reduced);
    if(!locks.titles)setTitles(prev=>prev.map((t,i)=>{
      if(i&&!(t as Title&{packAccent?:boolean}).packAccent)return t;
      const fx=i?accents[i-1]:recipe.title;
      return fx?{...t,motion:fx.motion,spatial:fx.spatial}:t;
    }));
    change({zoom:locks.zooms?kit.zoom:recipe.zoom,sfx:locks.sfx?kit.sfx:recipe.sfx});
  }
  function launchPack(pack:EditPack){
    if(!ready)return;
    if(design?.id!==pack.id)applyPack(pack);
    if(!source&&!showLink){nextUpload.current=true;file.current?.click();return;}
    pending.current=true;
    setActionId(i=>i+1);
  }
  useEffect(()=>{
    if(!ready||!pending.current)return;
    pending.current=false;
    void submit();
  },[actionId,ready]);
  function change(patch:Partial<Recipe>){setKit(prev=>({...prev,...patch}));}
  function setLayerMode(key:'sfx'|'zoom',value:string){
    if(key==='sfx')setSfxMuted(value==='off');
    setPinned(prev=>({...prev,[key]:value}));
    if(kit[key]!=='off')setLast(prev=>({...prev,[key]:kit[key]}));
    change({[key]:value});
  }
  function setMusic(on:boolean){
    muteMusic(!on);
    if(!on){
      if(audio.file!=='none')setLast(prev=>({...prev,audio}));
      setAudio({...audio,file:'none'});
    }else{
      const next=audio.file==='none'?last.audio:audio;
      setAudio({...next,volume:next.volume||.12});
    }
  }
  function toggleTitles(on:boolean){
    if(on&&!titles.length)setTitles([kit.title]);
    setTitlesOn(on);
  }
  function cutaways(on:boolean){
    if(roll!=='off')setLast(prev=>({...prev,roll}));
    setRollMuted(!on);setRoll(on?last.roll:'off');
  }
  const layers:{label:string; icon:typeof Layers;active:boolean;description:string;panel:Panel;toggle:(on:boolean)=>void}[]=[
    {label:'Titles',icon:Type,active:titlesOn&&!!titles.length,description:kit.name,panel:'Title',toggle:toggleTitles},
    {label:'Captions',icon:Captions,active:captionsOn,description:SUBTITLE_STYLES.find(s=>s.id===kit.caption)?.name||'Timed words',panel:'Captions',toggle:setCaptionsOn},
    {label:'B-roll',icon:Images,active:roll!=='off',description:roll==='off'?'Match cutaways to speech':roll+' cutaways',panel:'Effects',toggle:cutaways},
    {label:'Zooms',icon:ZoomIn,active:kit.zoom!=='off',description:kit.zoom==='off'?'Keep original framing':kit.zoom+' punch-ins',panel:'Effects',toggle:on=>setLayerMode('zoom',on?last.zoom:'off')},
    {label:'Sound effects',icon:Volume2,active:sfx!=='off',description:sfx==='off'?'Pops and accents':sfx==='light'?'Light accents':'Bold accents',panel:'Effects',toggle:on=>setLayerMode('sfx',on?last.sfx:'off')},
    {label:'Music',icon:Music2,active:audio.file!=='none'&&audio.volume>0,description:audio.file==='none'?'Original audio only':(audio.file==='studio_lofi'?'Lo-fi hip hop':'Custom music')+' · '+Math.round(audio.volume*100)+'%',panel:'Sound',toggle:setMusic},
    {label:'Voice cleanup',icon:Mic,active:clean,description:'Trim pauses and level speech',panel:'Sound',toggle:setClean},
  ];
  const totalOn=layers.filter(layer=>layer.active).length;
  function load(video?:Source){
    setVision('offline');setMissing('');setSource(video);setError('');setQualityWarning('');toggleLink(false);setAddress('');
  }
  function play(video:Source){
    setAfter(true);setWatch(video);player.current?.showModal();
  }
  async function upload(video?:File){
    const run=nextUpload.current;nextUpload.current=false;
    if(!video||!ready)return;
    const limit=capability?.max_upload_mb??8192;
    if(video.size>limit*1024**2){setError('This studio accepts up to '+limit+' MB. Trim the source or raise the studio upload limit first.');return;}
    setBusy('Uploading…');setError('');setProgress(0);
    try {
      const result=await uploadVideo(video,n=>{setProgress(n);setBusy('Uploading '+Math.round(n)+'%');});
      load({name:video.name,filename:result.filename,url:result.video_path,duration:result.duration,local:URL.createObjectURL(video),
        width:result.width,height:result.height,hasAudio:result.has_audio,bytes:result.size_bytes});
      if(run){pending.current=true;setActionId(i=>i+1);}
    } catch(e){setError(message(e));}
    finally{setBusy('');setProgress(undefined);if(file.current)file.current.value='';}
  }
  async function endCard(image?:File){
    if(!image)return;
    setBusy('Uploading end card…');setDrawerError('');
    try{
      const r=await uploadThumbnail(image);
      setThumb({path:r.thumbnail_path,url:API_BASE_URL+r.thumbnail_url});
    }catch(e){setDrawerError(message(e));}finally{setBusy('');}
  }
  function linked():Source|undefined{
    try{
      const url=new URL(address.trim());
      if(['http:','https:'].includes(url.protocol))return {name:url.host,url:url.href};
    }catch{}
    setError('Enter a valid public video link.');
  }
  async function submit(resolution=quality,confirmed=false){
    if(!ready)return;
    setError('');setQualityWarning('');
    const video=showLink?linked():source;
    if(!video){if(!showLink)file.current?.click();return;}
    if(showLink)load(video);
    if(missing&&video.filename===missing){setError('This upload is missing. Relink the video to continue.');return;}
    if(localOnly&&/^https?:/i.test(video.url)){setError('Choose a file for local-only editing, or turn off Local only to import a link.');return;}
    if(localOnly&&!isDemo&&video.hasAudio!==false&&capability&&!capability.local_whisper){
      setError('Install the local speech model before using Local only.');return;
    }
    const clips=!auto||(detect&&(!video.duration||video.duration>90));
    if(clips&&invalidRange){expand(true);return;}
    const glossary:Record<string,string>={};
    for(const row of dictionary.split(/\r?\n/)){
      if(!row.trim())continue;
      const [word,replacement,...rest]=row.split('=').map(p=>p.trim());
      if(!word||!replacement||rest.length||Object.keys(glossary).length>=80||word.length>60||replacement.length>60){
        edit('Captions');setDrawerError('Use one spelling per line, like “Klaaint = client”. Up to 80 entries and 60 characters per spelling.');return;
      }
      glossary[word]=replacement;
    }
    if(titlesOn&&!clips&&video.duration&&design?.cards&&design.at!==undefined&&design.at>=video.duration/speed){
      setError('Move the photo sequence inside the edited video.');return;
    }
    if(titlesOn&&!clips&&video.duration&&titles.some(t=>!t.auto_text&&t.start>=video.duration!/speed)){
      edit('Title');setDrawerError('A title starts past '+time(video.duration/speed)+'. Move it earlier or remove it.');return;
    }
    if(titlesOn&&titles.some(t=>!t.text.replace(/[{}\\]/g,'').trim()||t.seconds<1||t.seconds>8||t.start<0||t.start>7200)){
      edit('Title');setDrawerError('Check the text and timing for every title.');return;
    }
    if(resolution==='4k'&&!confirmed){
      setBusy('Checking quality…');
      try{
        const info=video.width&&video.height?{is_true_4k:Math.min(video.width,video.height)>=2160,best_quality:video.width+' × '+video.height}:await inspectSourceQuality(video.url);
        if(!info.is_true_4k){setQualityWarning('This source is '+info.best_quality+'. Upscale to 4K?');return;}
      }catch{setQualityWarning('Source resolution could not be checked. Continue in 4K?');return;}
      finally{setBusy('');}
    }
    const vision_provider=director&&!localOnly&&source&&models[vision]?vision:'offline';
    setVision('offline');
    const submitted=await onSubmit({
      url:video.url,project_name:(name.trim()||video.name.replace(/\.[^.]+$/,'')).slice(0,160),
      topic:clips?topic.trim():'',auto_edit:auto,
      detect_length:auto&&detect,story_edit:story||!auto,smart_edit:true,clip_count:clips?count:1,
      min_len:clips?min:15,max_len:clips?max:60,ai_provider:video.url===demo.url||localOnly?'local':provider,
      local_only:localOnly,creative_director:director,vision_provider,...(director&&reference?{reference_style:reference}:{}),glossary,locks,aspect_ratio:ratio,crop_offset_x:pins.center,split_left_x:pins.left,split_right_x:pins.right,
      edit_pack:design?{...design,reduced:lowMotion}:undefined,
      template_color:kit.color,template_chunk:kit.chunk,title_fx:titlesOn?actualTitles:[],captions_enabled:captionsOn,
      subtitle_style:kit.caption,color_filter:grade,framing,auto_reframe:framing!=='center',
      language,caption_prompt:hint.trim(),speed,video_quality:resolution,review_before_render:review,
      music_file:audio.file,music_volume:audio.volume,beat_sync:audio.sync&&audio.file!=='none'&&audio.volume>0,
      zoom_intensity:kit.zoom,sfx_intensity:sfx,broll_intensity:roll,auto_clean_audio:clean,edit_vibe:kit.vibe,
      end_card_thumbnail:thumb?.path,end_card_duration:promo,
    });
    if(submitted)void draft.clear();
  }
  const lengthOptions=<div className="form-grid">
    <label className="span-all">Find a topic<input value={topic} maxLength={200} onChange={e=>setTopic(e.target.value)} placeholder="e.g. lighting tips"/></label>
    <div className="scene-prompts span-all">{['motion','reveal','cut','face','bright','dark'].map(action=><button type="button" key={action} aria-pressed={topic==='scene: '+action} onClick={()=>setTopic(topic==='scene: '+action?'':'scene: '+action)}>{action}</button>)}</div>
    <label>Max clips<input type="number" min={1} max={80} value={count||''} onChange={e=>setCount(+e.target.value)}/></label>
    <label>Length in seconds<div className="create-inline"><input aria-label="Minimum seconds" type="number" min={5} max={120} value={min||''} onChange={e=>setMin(+e.target.value)}/>–<input aria-label="Maximum seconds" type="number" min={15} max={180} value={max||''} onChange={e=>setMax(+e.target.value)}/></div></label>
    {invalidRange&&<p role="alert" className="creator-error span-all">Choose 1–80 clips, a minimum of 5–120s and a maximum of 15–180s at least as long as the minimum.</p>}
  </div>;
  const lengthControls=rangeActive?<>{unknownLength&&<p className="provider-note">These settings apply only if the source is longer than 90 seconds.</p>}{lengthOptions}</>:<p className="provider-note">Editing one video{source?.duration?' · '+time(source.duration):''}. <button className="inline-link" onClick={()=>{setAuto(false);expand(true);}}>Find clips instead</button></p>;
  return <div className="creator">
    <aside className="create-panel">
      <div className="create-spread"><h1>Create video</h1>
        {draft.status&&<span className="draft-line">{draft.status}</span>}</div>
      {draft.controls}
      <div className="mode-switch">
        <button aria-pressed={auto} onClick={()=>{setAuto(true);expand(false);}}><Sparkles size={16}/>Auto Edit</button>
        <button aria-pressed={!auto} onClick={()=>{setAuto(false);expand(false);}}><Scissors size={16}/>Find clips</button>
      </div>
      <input hidden type="file" ref={file} accept="video/*,.mkv,.m4v" onChange={e=>void upload(e.target.files?.[0])}/>
      <section className="drop-area" data-over={drag} onDragOver={e=>{e.preventDefault();setDrag(true);}} onDragLeave={()=>setDrag(false)}
        onDrop={e=>{e.preventDefault();setDrag(false);void upload(e.dataTransfer.files[0]);}}>
        {showLink?<div className="url-form">
          <input aria-label="Video URL" autoFocus value={address} onChange={e=>setAddress(e.target.value)} placeholder="Paste video link" onKeyDown={e=>{if(e.key==='Enter'){const v=linked();if(v)load(v);}}}/>
          <div className="create-inline"><button className="studio-button" onClick={()=>{toggleLink(false);setError('');}}>Cancel</button>
          <button className="studio-button primary" onClick={()=>{const v=linked();if(v)load(v);}}>Add link</button></div>
        </div>:source?<div className="media-ready">
          <button aria-label="Remove video" className="icon-btn clear-video" disabled={!!busy} onClick={()=>load()}><X size={15}/></button>
          {source.local?<button className="source-preview" onClick={()=>play(source)} aria-label="Play video">
            <video src={source.local+'#t=0.6'} muted playsInline preload="metadata"/><span><Play size={16} fill="currentColor"/></span>
          </button>:<FileVideo2 size={30}/>}
          <div><strong>{source.name}</strong><p>{source.duration?time(source.duration)+' · ':''}{isDemo?'Sample video':source.local?'Uploaded':'Video link'}</p>
          {source.width&&source.height?<p>{source.width} × {source.height}{source.hasAudio===false?' · Silent':''}{source.bytes?' · '+(source.bytes/1024**2).toFixed(1)+' MB':''}</p>:null}
          {missing&&<p className="creator-error">Source no longer available</p>}
          <button className="inline-link" onClick={()=>file.current?.click()} disabled={!ready}>{missing?'Relink file':'Replace'}</button></div>
        </div>:<>
          <button disabled={!ready} className="drop-target" onClick={()=>file.current?.click()}>
            <span className="clip-icon"><Clapperboard size={32} strokeWidth={1.8}/></span>
            <strong>{busy||'Drop your video here'}</strong>
            <span>MP4, MOV, WebM or MKV · up to {capability?.max_upload_mb??8192} MB</span>
          </button>
          <div className="create-inline">
            <button className="studio-button" disabled={!ready} onClick={()=>file.current?.click()}><Upload size={15}/>Choose file</button>
            <button className="studio-button" disabled={!ready} onClick={()=>toggleLink(true)}><Link2 size={15}/>Paste link</button>
          </div>
        </>}
      </section>
      {ready&&!showLink&&<StoryBuilder packName={kit.name} onReady={(source,finish)=>{
        load(source);setAuto(true);setDetect(false);
        if(finish){
          setLocalOnly(true);setReview(true);setStory(true);
          pending.current=true;setActionId(i=>i+1);
        }
      }}/>}
      {progress!==undefined&&<progress className="w-full" value={progress} max={100}/>}
      {isDemo&&<p className="provider-note">Curated English sample with a corrected transcript. Upload a file to test speech recognition.</p>}
      {!source&&!showLink&&<div className="try-demo">
        <button aria-label="Watch portrait lighting example" onClick={()=>play(demo)}><span className="demo-cover"><Play size={12} fill="white"/></span>Watch example</button>
        <button className="inline-link" disabled={!ready} onClick={()=>load(demo)}>Use sample <ArrowRight size={13}/></button>
      </div>}
      <div className="create-controls">
        <label className="config-row"><Languages size={17}/>Language
          <select disabled={isDemo} value={isDemo?'en':language} onChange={e=>setLanguage(e.target.value)} aria-label="Speech language">
            <option value="auto">Auto detect</option><option value="en">English</option><option value="hi">Hindi</option><option value="hinglish">Hinglish</option>
          </select><ChevronDown size={15}/>
        </label>
        <button className="config-row" onClick={()=>expand(!details)} aria-expanded={details}><Film size={17}/>Output
          <span>{auto?(detect&&(!source?.duration)?'Auto length':short?'Full video':count+' clips'):'Up to '+count+' clips · '+min+'–'+max+'s'}</span><ChevronDown size={15}/></button>
        {details&&<div className="length-fields">
          {auto&&<select value={detect?'auto':'full'} aria-label="Output mode" onChange={e=>setDetect(e.target.value==='auto')}>
            <option value="auto">Split videos over 90 seconds</option><option value="full">Keep the whole video</option></select>}
          {lengthControls}
        </div>}
        <button className="config-row" onClick={()=>edit('Title')}><Palette size={17}/>Style
          <span>{kit.name}{!titlesOn?' · Titles off':''}</span><ChevronRight size={15}/></button>
        {before&&<div className="style-notice" role="status"><span>{mutedCopy?'Your title is preserved':locks.titles?'Title design locked':'Style applied'}</span>
          <button className="inline-link" onClick={()=>restoreStyle(before)}><Undo2 size={13}/>Undo style</button></div>}
        <button className="config-row" onClick={()=>edit('Layers')}><Layers size={17}/>Edit layers
          <span className="mix-indicator">{layers.map(layer=><i key={layer.label} data-on={layer.active}/>)}<strong>{totalOn} / 7</strong></span><ChevronRight size={15}/></button>
        <button className="config-row" onClick={()=>edit('Effects')}><SlidersHorizontal size={17}/>Customize edit<span>{ratio} · {quality==='best'?'Source':quality}</span><ChevronRight size={15}/></button>
      </div>
      {design&&titlesOn&&<>
        {titles[0]&&<label className="pack-opening">Opening title
          <input aria-label="Opening title" maxLength={48} disabled={!ready||locks.titles}
            value={titles[0].auto_text?'':titles[0].text} placeholder="From speech · or enter a title"
            onChange={e=>{const text=e.target.value;setTitles(([first,...rest])=>[{...first,text:text||kit.title.text,auto_text:!text},...rest]);}}/>
        </label>}
        <PackControls value={design} change={setDesign} disabled={!ready||locks.titles} uploading={v=>setBusy(v?'Uploading clips…':'')}/>
      </>}
      {needsDepth&&<p role="status" className="provider-note">Subject masking needs the RVM model. Titles will appear in front of the subject.</p>}
      <div className="privacy-strip">
        <label className="review-switch"><input type="checkbox" checked={director} disabled={!ready}
          onChange={e=>{setVision('offline');setDirector(e.target.checked)}} aria-describedby="director-note"/>AI Creative Director</label>
        <small id="director-note" className="provider-note">Match B-roll, motion graphics and sound effects to each scene.
          {director&&' Adjust individual effects in Edit layers.'}</small>
        {director&&<>
          <label>Vision analysis
            <select aria-label="Vision analysis" aria-describedby="vision-note" style={{maxWidth:'100%',width:'100%'}}
              value={localOnly?'offline':vision} disabled={!ready||localOnly||!source}
              onChange={e=>setVision(e.target.value as Vision)}>
              <option value="offline">On device · Local model or rules</option>
              {visionIds.map(id=><option key={id} value={id} disabled={!models[id]}>
                {visionNames[id]} · {models[id]||'Not configured'}
              </option>)}
            </select>
          </label>
          <small id="vision-note" className="provider-note">{localOnly?'Local only blocks cloud vision.':
            !source?'Choose a video before enabling cloud vision.':
            vision==='offline'?'Frames stay on this device. Choose a configured provider for cloud vision.':
            'For this job, '+visionNames[vision]+' receives one thumbnail and up to 220 transcript characters per sampled scene, up to 32 scenes per clip. API charges may apply.'}</small>
        </>}
      </div>
      {director&&<ReferenceStylePicker value={reference} change={setReference} loading={setBusy} disabled={!ready}/>}
      <label className="review-switch"><input type="checkbox" checked={review} onChange={e=>setReview(e.target.checked)}/>Review before exporting</label>
      {error&&<p role="alert" className="creator-error">{error}</p>}
      {qualityWarning&&<div className="quality-check">{qualityWarning}<div className="create-inline">
        <button className="studio-button" onClick={()=>submit('best',true)}>Use source</button>
        <button className="studio-button" onClick={()=>submit('4k',true)}>Use 4K</button></div></div>}
      <button className="studio-button primary create-cta" disabled={!ready} onClick={()=>void submit()}>
        {!ready&&<LoaderCircle size={16} className="animate-spin"/>}{busy||(isLoading?'Starting…':musicBusy?'Uploading music…':!source&&!showLink?'Upload a video':!short?'Find moments':'Create video')}<ArrowRight size={18}/>
      </button>
      {source&&<div className="create-spread"><small className="provider-note">{outputLabel(ratio,quality,source.width,source.height)}</small>
        <button className="inline-link shrink-0" onClick={()=>edit('Output')}>Change</button></div>}
      {!isDemo&&<div className="privacy-strip">
        <label className="review-switch"><input type="checkbox" checked={localOnly} onChange={e=>{setVision('offline');setLocalOnly(e.target.checked)}}/>Local only</label>
        <small className="provider-note">{localOnly?(capability&&!capability.local_whisper?'Speech model unavailable. Install it first.':'Use an uploaded file and installed models. No cloud analysis.'):
          !capability?'Configured AI services may process audio, text and stock queries.':
          services.length?'May use '+services.join(', ')+'.':'No cloud providers configured.'}</small>
      </div>}
      <SpeechCheck key={source?.filename||'trial'} asset={source?.filename} local={capability?.local_whisper}/>
      {draft.status&&<button className="inline-link draft-discard" disabled={!ready} onClick={async()=>{
        if(!window.confirm('Discard this unsubmitted draft? Your uploaded video and finished projects will stay in the studio.'))return;
        setBusy('Clearing draft…');await draft.clear();reset();
      }}>Discard draft</button>}
    </aside>
    <div className="catalog-pane">
      <div className="create-spread gallery-switcher">
        <div className="mode-switch" role="group" aria-label="Template collection">
          <button aria-pressed={gallery==='packs'} onClick={()=>setGallery('packs')}>Edit packs <span>{packCount}</span></button>
          <button aria-pressed={gallery==='titles'} onClick={()=>setGallery('titles')}>Title styles <span>{looks.length}</span></button>
        </div>
        <button className="inline-link" onClick={()=>edit('Presets')}>My presets <ChevronRight size={14}/></button>
      </div>
      {gallery==='packs'?<FullEditPacks active={kit.name} ready={ready} launch={launchPack}
        action={!source&&!showLink?'Choose video':long?'Find clips':isDemo?'Edit sample':'Edit my video'} apply={applyPack} lowMotion={lowMotion} setLowMotion={motionMode} locks={locks}/>
      :<TemplateGallery filename={source?.filename} rvm={capability?.rvm} localOnly={localOnly} localWhisper={capability?.local_whisper} current={titles.length&&titlesOn&&!packNames.includes(kit.name)?kit.sample:''} choose={t=>apply(recipeFor(t))} customize={()=>edit('Title')}/>}
    </div>

    <dialog ref={player} className="look-modal demo-player" aria-label="Video player" onClose={()=>setWatch(undefined)}>
      <div className="create-spread"><h3>{watch?.name}</h3><button className="icon-btn" aria-label="Close video" onClick={()=>player.current?.close()}><X size={17}/></button></div>
      {watch?.url===demo.url&&<div className="mode-switch"><button aria-pressed={!after} onClick={()=>setAfter(false)}>Original</button><button aria-pressed={after} onClick={()=>setAfter(true)}>{design?'Pack example':'Edited sample'}</button></div>}
      {sampleUrl&&<video key={sampleUrl} src={sampleUrl} autoPlay controls playsInline/>}
      {watch?.url===demo.url&&<div className="create-spread"><span className="template-meta">Portrait lighting · 17 sec</span>
        <button disabled={!ready} className="studio-button primary" onClick={()=>{load(demo);player.current?.close();}}>Use sample <ArrowRight size={14}/></button></div>}
    </dialog>
    <dialog ref={modal} className="customize-modal" aria-label="Customize edit">
      <header>
        <div className="create-spread"><h2>Customize edit</h2><button className="icon-btn" onClick={()=>modal.current?.close()} aria-label="Close settings"><X size={18}/></button></div>
        <div className="settings-tabs">{panels.map(t=><button key={t} aria-pressed={panel===t} onClick={()=>edit(t)}>{t}</button>)}</div>
      </header>
      <div className="settings-body">
        {drawerError&&<p className="creator-error" role="alert">{drawerError}</p>}
        {panel==='Layers'&&<section className="layer-mix" aria-label="Seven editing layers">
          <div className="create-spread"><h3>{totalOn} of 7 layers on</h3>
            <button className="inline-link" disabled={!ready} onClick={()=>{
              setPinned({zoom:kit.zoom,sfx:kit.sfx});
              layers.forEach(l=>{if(l.active===(totalOn===7))l.toggle(totalOn!==7);});
            }}>{totalOn===7?'Turn all off':'Turn all on'}</button>
          </div>
          {layers.map(({label,icon:Icon,active,description,panel:target,toggle},i)=>
            <div key={label} className="mix-channel">
              <button className="mix-edit" aria-label={'Edit '+label.toLowerCase()} onClick={()=>edit(target)}>
                <span className="mix-icon" data-on={active}><Icon size={18}/></span>
                <span><strong>{label}</strong><small>{description}</small></span><ChevronRight size={15}/>
              </button>
              <button type="button" className="icon-btn layer-lock" aria-label={'Lock '+label.toLowerCase()+' across styles'}
                title="Keep these settings when applying a pack or style" aria-pressed={!!locks[layerNames[i]]}
                onClick={()=>setLocks({...locks,[layerNames[i]]:!locks[layerNames[i]]})}>
                {locks[layerNames[i]]?<LockKeyhole size={16}/>:<LockKeyholeOpen size={16}/>}
              </button>
              <button role="switch" aria-label={label} aria-checked={active} className="mix-toggle" disabled={!ready} onClick={()=>toggle(!active)}><i/></button>
            </div>)}
          <p>Lock a layer to keep it when changing styles or applying a batch edit.</p>
          <p>Captions can be turned off in the video and still downloaded as SRT. B-roll uses available matching footage.</p>
        </section>}
        {panel==='Title'&&<label className="review-switch"><input type="checkbox" checked={titlesOn&&!!titles.length} onChange={e=>toggleTitles(e.target.checked)}/>Include titles in export</label>}
        {panel==='Title'&&<TitleStudio compact titles={titles} setTitles={setTitles} filename={source?.filename} audio={audio} rvm={capability?.rvm}
          localUnavailable={!!(source?.filename&&localOnly&&capability&&!capability.local_whisper)}
          captionStyle={captionsOn?kit.caption:undefined} captionColor={kit.color} captionChunk={kit.chunk}/>}
        {panel==='Captions'&&<>
          <label className="review-switch"><input type="checkbox" checked={captionsOn} onChange={e=>setCaptionsOn(e.target.checked)}/>Show captions in video</label>
          <h3>Caption style</h3>
          <div className="caption-options">{SUBTITLE_STYLES.map(s=><button key={s.id} aria-pressed={s.id===kit.caption} onClick={()=>change({caption:s.id})}>
            <strong style={{fontFamily:s.fontFamily}}>Make <em style={{color:s.highlightColor}}>it</em> count</strong><small>{s.name}</small></button>)}</div>
          <div className="form-grid">
            <label>Highlight<input type="color" value={kit.color} onChange={e=>change({color:e.target.value})}/></label>
            <label>Words per line<select value={kit.chunk} onChange={e=>change({chunk:+e.target.value})}>{[1,2,3,4,5,6].map(n=><option key={n}>{n}</option>)}</select></label>
            <label className="span-all">Names and spelling hints<input placeholder="e.g. Priya, ClipStudio" value={hint} maxLength={400} onChange={e=>setHint(e.target.value)}/></label>
            <label className="span-all">Show dictionary<textarea value={dictionary} rows={4}
              placeholder={'Klaaint = client\nveediyo = video'} onChange={e=>setDictionary(e.target.value)}/>
              <small>One correction per line. Save a preset to reuse spellings across episodes.</small></label>
          </div>
        </>}
        {panel==='Effects'&&<>
          <div className="form-grid">
            <label>Framing<select value={framing} onChange={e=>frame(e.target.value as JobParams['framing'])}>
              <option value="auto">Follow face</option><option value="speaker">Active speaker</option><option value="center">Center crop</option><option value="split">Two speakers</option>
              <option value="manual">Manual crop</option><option value="screen">Screen + speaker</option><option value="fit">Fit whole frame</option></select></label>
            <label>Color grade<select value={grade} onChange={e=>setGrade(e.target.value)}>{COLOR_FILTERS.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
            <CropPins mode={framing||'auto'} positions={pins} change={setPins}/>
            <label>Camera zoom<select value={kit.zoom} onChange={e=>setLayerMode('zoom',e.target.value)}><option value="off">Off</option><option value="subtle">Subtle</option><option value="dynamic">Dynamic</option></select></label>
            <label>Sound effects<select value={sfx} onChange={e=>setLayerMode('sfx',e.target.value)}><option value="off">Off</option><option value="light">Light</option><option value="viral">Bold</option></select></label>
            <label>Cutaways<select value={roll} onChange={e=>{setRollMuted(e.target.value==="off");setRoll(e.target.value);}}><option value="off">Off</option><option value="balanced">Balanced</option><option value="frequent">Frequent</option></select></label>
            <label>Editing style<select value={kit.vibe} onChange={e=>change({vibe:e.target.value})}><option value="story">Story</option><option value="viral">High energy</option><option value="educate">Educational</option><option value="podcast">Podcast</option></select></label>
          </div>
          {auto&&<label className="review-switch"><input type="checkbox" checked={story} onChange={e=>setStory(e.target.checked)}/>Trim the story to its hook and ending</label>}
          <label className="review-switch"><input type="checkbox" checked={clean} onChange={e=>setClean(e.target.checked)}/>Remove long pauses and fillers</label>
          <h3>End card</h3>
          <label className="file-label">{thumb?'Replace image':'Upload image'}
            <input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>void endCard(e.target.files?.[0])}/></label>
          {thumb&&<div className="create-inline">
            <picture><img src={thumb.url} alt="End card" width={90}/></picture>
            <label>Seconds<input type="number" min="1" max="15" value={promo} onChange={e=>setPromo(Math.min(15,Math.max(1,+e.target.value)))}/></label>
            <button className="studio-button" onClick={()=>setThumb(undefined)}>Remove</button>
          </div>}
        </>}
        {panel==='Sound'&&<>
          <Soundtrack value={audio} change={v=>{muteMusic(v.file==='none'||v.volume===0);setAudio(v);}} loading={musicBusy} setLoading={setMusicBusy}/>
          {audio.file!=='none'&&<audio controls className="w-full" key={audio.file} src={API_BASE_URL+'/api/sound/'+encodeURIComponent(audio.file)}/>}
          <label className="review-switch"><input type="checkbox" checked={clean} onChange={e=>setClean(e.target.checked)}/>Trim silences and fillers</label>
        </>}
        {panel==='Output'&&<>
          <div className="form-grid">
            <label className="span-all">Project name<input value={name} onChange={e=>setName(e.target.value)} placeholder="Use source name" maxLength={160}/></label>
            <label className="span-all">Aspect ratio<select value={ratio} onChange={e=>setRatio(e.target.value as Ratio)}>
              {ratios.map(item=><option key={item}>{item}</option>)}</select></label>
            <label>Resolution<select value={quality} onChange={e=>setQuality(e.target.value)}>{VIDEO_QUALITIES.map(q=><option key={q.id} value={q.id}>{q.name}</option>)}</select></label>
            <label>Speed<select value={speed} onChange={e=>setSpeed(+e.target.value as PlaybackSpeed)}>{PLAYBACK_SPEEDS.map(x=><option key={x} value={x}>{x}×</option>)}</select></label>
            <p className="span-all provider-note">{outputLabel(ratio,quality,source?.width,source?.height)}</p>
            <label className="span-all">Clip selection<select disabled={isDemo||localOnly} value={isDemo||localOnly?'local':provider} onChange={e=>setProvider(e.target.value)}>
              <option value="auto">Automatic</option><option value="groq">Groq</option><option value="gemini">Gemini</option><option value="local">Local ranking</option>
            </select></label>
          </div>
          <p>Auto Edit can split videos longer than 90 seconds. Find clips always looks for highlights.</p>
          {lengthControls}
          <p>Every completed project includes MP4 video, SRT captions and a ZIP download.</p>
        </>}
        {panel==='Presets'&&<>
          <CreatorPresets current={{design:design&&{...design,assets:[]},musicMuted,dictionary,ratio,pins,locks,lowMotion,titles,titlesOn,captionsOn,recipe:kit,audio,storyEdit:story,subtitleStyle:kit.caption,colorFilter:grade,
            zoomIntensity:kit.zoom,sfxIntensity:sfx,brollIntensity:roll,editVibe:kit.vibe,autoCleanAudio:clean,
            autoReframe:framing!=='center',framing,captionLanguage:language,renderSpeed:speed}}
            apply={p=>{
              setBefore(style);
              if(p.dictionary!==undefined)setDictionary(p.dictionary);
              if(p.ratio)setRatio(p.ratio);
              if(p.pins)setPins(p.pins);
              if(p.locks)setLocks(p.locks);
              if(p.lowMotion!==undefined)setLowMotion(p.lowMotion);
              setKit({...(p.recipe||kit),caption:p.subtitleStyle,zoom:p.zoomIntensity,sfx:p.sfxIntensity,vibe:p.editVibe});
              setPinned({zoom:p.zoomIntensity,sfx:p.sfxIntensity});setSfxMuted(p.sfxIntensity==='off');
              setTitlesOn(p.titlesOn??true);setCaptionsOn(p.captionsOn??true);
              setDesign(p.design&&{...p.design,assets:[]});setTitles(p.titles??[kit.title]);
              if(p.audio){muteMusic(p.musicMuted??(p.audio.file==='none'));setAudio(p.audio);}setStory(!!p.storyEdit);setGrade(p.colorFilter);setRoll(p.brollIntensity);setRollMuted(p.brollIntensity==="off");
              setClean(p.autoCleanAudio);frame(p.framing||(p.autoReframe?'auto':'center'));setLanguage(p.captionLanguage);setSpeed(p.renderSpeed);
            }}/>
          {brandKits.length>0&&<><h3>Previous brand kits</h3><div className="create-inline flex-wrap">{brandKits.map(k=><button className="studio-button" key={k.name} onClick={()=>{
            setSfxMuted(k.sfx==='off');change({name:k.name,caption:k.caption,color:k.color,zoom:k.zoom,sfx:k.sfx});frame(k.framing);setGrade(k.filter);
          }}>{k.name}</button>)}</div></>}
          <StyleLibrary selected={kit.name} choose={apply}/>
        </>}
      </div>
      <footer className="create-spread"><span>{kit.name}</span>
        <button className="studio-button primary" disabled={!ready} onClick={()=>modal.current?.close()}><Check size={16}/>Done</button>
      </footer>
    </dialog>
  </div>;
}
