import {useState} from 'react';
import type {EditPlan} from '@/lib/constants';
import {CropPins} from './OutputOptions';

type List = NonNullable<EditPlan['framing_scenes']>;
type Mode = List[number]['mode'];
const modes:Record<Mode,string>={fit:'Fit whole frame',manual:'Manual crop',split:'Two speakers',screen:'Screen + speaker'};

export default function SceneFraming({duration,time,speed,items,onChange}:{
  duration:number;time:number;speed:number;items:List;onChange:(items:List)=>void;
}){
  const [start,setStart]=useState(0);
  const [end,setEnd]=useState(Math.min(3,duration));
  const [mode,setMode]=useState<Mode>('fit');
  const [pins,setPins]=useState({center:.5,left:.25,right:.75});
  const [editing,setEditing]=useState<number|null>(null);
  const isEdit=editing!==null&&!!items[editing];
  const a=start*speed,b=end*speed;
  const invalid=end-start<.1||start<0||end>duration+.001;
  const others=items.filter((_,i)=>i!==editing);
  const overlaps=others.some(row=>row.end>a+.0001&&row.start<b-.0001);
  function edit(index:number){
    const item=items[index];
    setEditing(index);setMode(item.mode);
    setStart(item.start/speed);setEnd(item.end/speed);
    setPins({center:item.crop_offset_x??.5,left:item.split_left_x??.25,right:item.split_right_x??.75});
  }
  function add(){
    if(invalid||overlaps||others.length>=8)return;
    onChange([...others,{start:a,end:b,mode,crop_offset_x:pins.center,split_left_x:pins.left,split_right_x:pins.right}].sort((l,r)=>l.start-r.start));
    setEditing(null);
    setStart(end);setEnd(Math.min(duration,end+3));
  }
  return <details className="text-xs space-y-3">
    <summary className="cursor-pointer font-semibold">Scene overrides · {items.length} of 8</summary>
    <p>Choose a different crop for part of the finished clip. Review the layout in Layers.</p>
    {items.map((item,i)=><div key={i} className="flex items-center justify-between">
      <span>{(item.start/speed).toFixed(2)}–{(item.end/speed).toFixed(2)}s · {modes[item.mode]}</span>
      <button type="button" className="underline" onClick={()=>edit(i)}>{editing===i?'Editing':'Edit'}</button>
      <button type="button" className="underline" onClick={()=>{setEditing(null);onChange(items.filter((_,j)=>j!==i))}}>Remove</button>
    </div>)}
    {(items.length<8||isEdit)&&<>
      <select aria-label="Scene crop" className="w-full rounded-lg bg-zinc-800 p-2" value={mode} onChange={e=>setMode(e.target.value as Mode)}>
        {Object.entries(modes).map(([key,name])=><option key={key} value={key}>{name}</option>)}
      </select>
      <CropPins mode={mode} positions={pins} change={setPins}/>
      <div className="grid grid-cols-2 gap-3">
        {([['Start',start,setStart],['End',end,setEnd]] as const).map(([key,value,change])=>
          <div key={key}>
            <label>{key} (s)<input type="number" value={+value.toFixed(3)} min={0} step=".1" max={duration}
              className="w-full rounded-lg bg-zinc-800 p-2 my-1" onChange={e=>change(+e.target.value)}/></label>
            <button type="button" className="underline" onClick={()=>change(time)}>Use playhead</button>
          </div>)}
      </div>
      {invalid?<p>Choose at least 0.1s inside the cut.</p>:overlaps?<p>Choose a range outside existing overrides.</p>:null}
      <button type="button" className="cs-btn" disabled={invalid||overlaps} onClick={add}>{isEdit?'Update scene':'Apply to this scene'}</button>
      {isEdit&&<button type="button" className="ml-2 underline" onClick={()=>setEditing(null)}>Cancel edit</button>}
    </>}
  </details>;
}
