import type { JobParams } from '@/lib/constants';

export type Ratio = NonNullable<JobParams['aspect_ratio']>;
export const ratios: Ratio[]=['9:16','4:5','1:1','16:9'];
export function dimensions(ratio:Ratio,quality:string){
  const [x,y]=ratio.split(':').map(Number);
  const size=quality==='4k'?2160:quality==='1080p'?1080:720;
  const scale=size/Math.min(x,y);
  return {width:Math.round(x*scale/2)*2,height:Math.round(y*scale/2)*2};
}
export function outputLabel(ratio:Ratio,quality:string,width?:number,height?:number){
  if(quality==='best')return 'Match source · re-encoded without forced upscale';
  const out=dimensions(ratio,quality);
  return out.width+' × '+out.height+(width&&height&&(width<out.width||height<out.height)?' · upscaled':'');
}

export function CropPins({mode,positions,change,onFocus}:{
  mode:string;positions:{left:number;right:number;center:number};
  change:(v:typeof positions)=>void;
  onFocus?:()=>void;
}){
  const names: (keyof typeof positions)[]=mode==='split'?['left','right']:['manual','screen'].includes(mode)?['center']:[];
  return names.map(key=><label key={key} className="span-all block text-xs space-y-1">
    <span>{key==='left'?'Top speaker':key==='right'?'Bottom speaker':mode==='screen'?'Speaker position':'Crop position'} · {Math.round(positions[key]*100)}%</span>
    <input type="range" className="w-full accent-amber-400" min="0" max="1" step=".01" value={positions[key]}
      onFocus={onFocus} onChange={e=>change({...positions,[key]:+e.target.value})}/>
  </label>);
}
