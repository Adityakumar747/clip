import type {ReviewCandidate} from '@/lib/constants';

interface Report {
  ranges:number;
  cues:number;
  graphics:number;
  issues:{code:string;at:number;message:string;count:number}[];
}

export default function QualityChecks({clip,seek,disabled}:{
  clip:ReviewCandidate & {preflight?: Report};
  seek:(at:number)=>void;
  disabled:boolean;
}) {
  const report=clip.preflight;
  const quality=clip.edit_plan?.creative_director?.quality;
  const metrics=quality?.metrics;
  if(!report) return <p className="cs-note">Render a preview to refresh quality checks.</p>;
  const {ranges,cues,graphics,issues}=report;
  return <details className="cs-beats">
    <summary style={{cursor:'pointer'}}>Quality checks · {issues.length
      ? issues.length+' to review' : 'No warnings'}</summary>
    <p className="cs-note">{ranges} {ranges===1?'range':'ranges'} · {cues} captions · {graphics} graphics</p>
    {quality&&<div className="cs-note">
      <strong>Rendered video · {quality.status==='pass'?'Checks passed':quality.status==='review'?'Review suggested':'Checks unavailable'}</strong>
      {quality.repairs?.map((repair,i)=><p key={i}>Auto repair · {repair}</p>)}
      {metrics?.width&&metrics?.height&&<p>{metrics.width} × {metrics.height}
        {metrics.duration!=null&&<> · {metrics.duration.toFixed(2)}s</>}
        {metrics.lufs!=null&&<> · {metrics.lufs.toFixed(1)} LUFS</>}
        {metrics.true_peak_db!=null&&<> · {metrics.true_peak_db.toFixed(1)} dBTP</>}
      </p>}
      {quality.status!=='unavailable'&&<p>Checked for black frames, frozen video, audio issues and duration drift.</p>}
    </div>}
    {issues.length>0&&<ol>{issues.map(item=>
      <li key={item.code}>
        <button type="button" disabled={disabled} onClick={()=>seek(item.at)}>
          <strong>{item.at.toFixed(1)}s</strong>
          <span className="cs-note">{item.count>1?'×'+item.count:''}</span>
          <span>{item.message}</span>
        </button>
      </li>
    )}</ol>}
    <p className="cs-note">Times refer to the edited clip. Each warning jumps to its first occurrence. Check names and numbers by ear.</p>
  </details>;
}
