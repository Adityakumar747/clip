import { useEffect, useState } from 'react';
import { PLAYBACK_SPEEDS, PlaybackSpeed, SUBTITLE_STYLES, COLOR_FILTERS } from '@/lib/constants';

type Style = {
  design?:import('@/lib/constants').PackSetup;
  musicMuted?:boolean;
  ratio?:import('./OutputOptions').Ratio;
  pins?:{left:number;right:number;center:number};
  locks?:Record<string,boolean>;
  dictionary?:string;
  lowMotion?:boolean;
  titlesOn?:boolean;
  captionsOn?:boolean;
  framing?:import('@/lib/constants').JobParams['framing'];
  audio?: import('./StyleLibrary').AudioPlan;
  recipe?: import('./StyleLibrary').Recipe|null;
  storyEdit?: boolean;
  titles?: import('./TitleStudio').Title[];
  subtitleStyle: string;
  colorFilter: string;
  zoomIntensity: string;
  sfxIntensity: string;
  brollIntensity: string;
  editVibe: string;
  autoCleanAudio: boolean;
  autoReframe: boolean;
  captionLanguage: string;
  renderSpeed: PlaybackSpeed;
};
type Saved = { name: string; style: Style };
const storageKey = 'clipstudio.creator-presets.v1';
const base = {
  colorFilter: 'none', zoomIntensity: 'subtle', sfxIntensity: 'light',
  brollIntensity: 'balanced', autoCleanAudio: true, autoReframe: true, renderSpeed: 1,
} as const;
const looks = [
  { name: 'Explainer', style: { ...base, subtitleStyle: 'editorial_bold', editVibe: 'educate' } },
  { name: 'Podcast', style: { ...base, subtitleStyle: 'minimal_white', editVibe: 'podcast', sfxIntensity: 'off' } },
  { name: 'High energy', style: { ...base, subtitleStyle: 'hormozi_pop', editVibe: 'viral',
    zoomIntensity: 'dynamic', sfxIntensity: 'viral', colorFilter: 'vibrant' } },
];

function valid(p: Saved) {
  const s = p?.style;
  return typeof p?.name === 'string' && s && (!s.titles || (Array.isArray(s.titles) &&
    s.titles.length <= 5 && s.titles.every(t => typeof t?.text === 'string'))) && PLAYBACK_SPEEDS.includes(s.renderSpeed)
    && (!s.design||(typeof s.design.id==='string'&&typeof s.design.cards==='boolean'&&
        typeof s.design.headline==='string'&&typeof s.design.handle==='string'&&typeof s.design.keyword==='string'&&
        (s.design.at===undefined||Number.isFinite(s.design.at))))
    && SUBTITLE_STYLES.some(x => x.id === s.subtitleStyle)
    && COLOR_FILTERS.some(x => x.id === s.colorFilter)
    && ['off','subtle','dynamic'].includes(s.zoomIntensity)
    && ['off','light','viral'].includes(s.sfxIntensity)
    && ['off','balanced','frequent'].includes(s.brollIntensity)
    && ['viral','podcast','story','educate'].includes(s.editVibe)
    && typeof s.captionLanguage === 'string' && typeof s.autoCleanAudio === 'boolean'
    && typeof s.autoReframe === 'boolean'
    && (!s.ratio||['9:16','4:5','1:1','16:9'].includes(s.ratio))
    && (s.dictionary===undefined||typeof s.dictionary==='string')
    && (!s.pins||[s.pins.left,s.pins.right,s.pins.center].every(x=>typeof x==='number'&&x>=0&&x<=1))
    && (!s.audio||(typeof s.audio.file==='string'&&typeof s.audio.volume==='number'))
    && (!s.recipe||(s.recipe.title&&typeof s.recipe.title.text==='string'&&typeof s.recipe.name==='string'));
}

export default function CreatorPresets({current, apply}: {current: Style; apply: (s: Style) => void}) {
  const [saved, setSaved] = useState<Saved[]>([]);
  const [selected, setSelected] = useState('');
  const [name, setName] = useState('');
  const [message, setMessage] = useState('');
  useEffect(() => {
    function load() {
      try {
        const items = JSON.parse(localStorage.getItem(storageKey) || '[]');
        setSaved(items.filter(valid));
      } catch { setMessage('Could not read saved presets on this device.'); }
    }
    load();
    window.addEventListener('storage', load);
    return () => window.removeEventListener('storage', load);
  }, []);

  function store(items: Saved[], notice: string) {
    try {
      localStorage.setItem(storageKey, JSON.stringify(items));
      setSaved(items);
      setMessage(notice);
      setSelected(items.length > saved.length ? name.trim() : '');
      setName('');
    } catch { setMessage('Could not save. Check browser storage permissions.'); }
  }
  function save() {
    const label = name.trim();
    if (!label) return;
    if ([...looks, ...saved].some(p => p.name.toLowerCase() === label.toLowerCase())) {
      setMessage('That name is taken. Choose another name.');
      return;
    }
    store([...saved, {name: label, style: current}], 'Saved ' + label);
  }
  function exportKits(){
    const url=URL.createObjectURL(new Blob([JSON.stringify(saved,null,2)],{type:'application/json'}));
    const link=document.createElement('a');
    link.href=url;link.download='clipstudio-show-presets.json';link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function importKits(file?:File){
    if(!file)return;
    try{
      if(file.size>1_000_000)throw Error();
      const list=JSON.parse(await file.text());
      if(!Array.isArray(list)||!list.every(valid))throw Error();
      const next=[...saved];
      for(const item of list){
        const name=item.name.trim().slice(0,36);
        if(!name||[...looks,...next].some(v=>v.name.toLowerCase()===name.toLowerCase()))continue;
        next.push({name,style:item.style});
      }
      store(next,(next.length-saved.length)+' presets imported. Duplicate names were skipped.');
    }catch{setMessage('Choose a valid ClipStudio preset JSON file under 1 MB.');}
  }
  return (
    <section aria-label="Creator presets" className="space-y-3 text-sm rounded-2xl bg-stone-50 border border-stone-200 p-4">
      <h3 className="font-bold">Creator presets</h3>
      <div className="flex flex-wrap gap-2">
        {[...looks, ...saved].map(p => {
          const style: Style = { framing:current.framing, recipe:null, audio:current.audio, storyEdit:current.storyEdit, titles: current.titles, captionLanguage: current.captionLanguage, ...p.style };
          const active = selected === p.name && (Object.keys(current) as (keyof Style)[]).every(k => current[k] === style[k]);
          return <div key={p.name} className="flex max-w-full overflow-hidden rounded-xl border border-stone-300 bg-white">
            <button type="button" aria-pressed={active} onClick={() => {apply(style); setSelected(p.name); setMessage('Applied ' + p.name);}}
              className="break-all min-h-11 px-3 font-semibold aria-pressed:bg-amber-200">{p.name}</button>
            {'captionLanguage' in p.style && <button type="button" aria-label={'Delete ' + p.name}
              className="px-4 border-l border-stone-200" onClick={() => {
                if (window.confirm('Delete preset “' + p.name + '”?')) store(saved.filter(x => x.name !== p.name), 'Preset deleted');
              }}>×</button>}
          </div>;
        })}
      </div>
      <p className="text-xs text-stone-600">Save titles, dictionary, language, effects and framing. Custom music requires the original studio file.</p>
      <div className="flex gap-2">
        <input aria-label="Preset name" maxLength={36} value={name} placeholder="Preset name"
          onChange={e => setName(e.target.value)}
          onKeyDown={e => {if (e.key === 'Enter') {e.preventDefault(); save();}}}
          className="min-w-0 flex-1 border border-stone-300 bg-white rounded-xl px-3" />
        <button type="button" disabled={!name.trim()} onClick={save}
          className="bg-zinc-900 disabled:opacity-50 text-white px-4 min-h-11 rounded-xl">Save</button>
      </div>
      <div className="flex flex-wrap gap-3">
        <button className="underline text-xs" type="button" onClick={exportKits} disabled={!saved.length}>Export presets</button>
        <label className="underline text-xs cursor-pointer">Import presets<input type="file" className="sr-only" accept=".json" onChange={e=>{void importKits(e.target.files?.[0]);e.target.value='';}}/></label>
      </div>
      <div role="status" className="text-xs font-medium empty:hidden">{message}</div>
    </section>
  );
}
