'use client';

import {Player, type PlayerRef} from '@remotion/player';
import {useEffect, useState, type RefObject} from 'react';
import type {EditableCaption, ReviewCandidate} from '@/lib/constants';
import {fetchClipEditorData} from '@/lib/studioApi';
import {MoonshotComposition} from './MoonshotComposition';
import type {Framing} from '../editorTimeline';
import {dimensions} from '../OutputOptions';

export const FPS=30;

export function LiveReview({clip,sourceUrl,player,jobId}:{
  clip:ReviewCandidate; sourceUrl:string; player:RefObject<PlayerRef|null>; jobId:string;
}) {
  const [captions,setCaptions]=useState<EditableCaption[]>();
  const {clip_index,custom_captions,edit_plan}=clip;
  const enabled=edit_plan?.layers?.captions;
  useEffect(()=>{
    if(custom_captions || !enabled)return;
    let stopped=false;
    fetchClipEditorData(jobId,clip_index,true).then(data=>{
      if(!stopped)setCaptions(data.captions||[]);
    }).catch(()=>{if(!stopped)setCaptions([])});
    return ()=>{stopped=true};
  },[jobId,clip_index,custom_captions,enabled]);
  if(!edit_plan)return null;
  const ratio=clip.aspect_ratio||'9:16';
  const size=dimensions(ratio,'1080p');
  const duration=clip.keep_segments.reduce((sum,[a,b])=>sum+b-a,0)/(clip.speed||1);
  const lines=custom_captions??captions;
  return <>
    <div style={{background:'#101012',borderRadius:14,display:'grid',placeItems:'center',overflow:'hidden'}}>
      <Player ref={player} component={MoonshotComposition}
        inputProps={{sourceUrl,keepSegments:clip.keep_segments,speed:clip.speed,editPlan:edit_plan,
          colorFilter:clip.color_filter,subtitleStyle:clip.subtitle_style||'',
          captions:lines||[],customStyle:clip.custom_subtitle_style||undefined,
          split:{left:clip.split_left_x??.25,right:clip.split_right_x??.75},
          reframeMode:clip.reframe_mode as Framing,cropOffsetX:clip.crop_offset_x??.5}}
        durationInFrames={Math.max(1,Math.round(duration*FPS))} fps={FPS}
        compositionWidth={size.width} compositionHeight={size.height}
        controls loop style={{width:'100%',maxWidth:Math.round(520*size.width/size.height),aspectRatio:size.width/size.height}}
        errorFallback={()=> <p style={{fontSize:42,color:'#fff'}}>Draft playback failed. Try the source view.</p>}/>
    </div>
    <p className="cs-note">Live draft · Edits play locally. Final masks, framing, effects and audio can differ.
      {enabled&&!lines&&' Loading captions…'}
      {enabled&&lines?.length===0&&' No draft captions available.'}</p>
  </>;
}
