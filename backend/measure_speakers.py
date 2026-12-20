"""Score a local annotated conversation at the tracker's sampling interval.

Run python measure_speakers.py video.mp4 labels.json.
Labels are source seconds and source pixel boxes [x,y,width,height] for each
visible participant. Omit the active speaker's box when off camera. Use
overlapping intervals to label cross-talk. Keep source footage and labels local.
"""
from pathlib import Path
import json
from app.pipeline.reframe import compute_smart_reframe_path


def measure(layout,labels,end):
    points=layout.get('path') or [{'time':0,'crop_x':layout['crop_x'],'crop_y':layout['crop_y']}]
    seconds=wrong=visible=wide_time=0.
    previous=None
    switches=0
    for i,p in enumerate(points):
        a=p['time']
        b=points[i+1]['time'] if i+1<len(points) else end
        t=(a+b)/2
        turns=[s for s in labels if s['start']<=t<s['end']]
        if not turns:continue
        wide=any(x<=t<y for x,y in layout.get('wide_intervals',[]))
        width,height=layout['crop_w'],layout['crop_h']
        left,top=p.get('crop_x',layout['crop_x']),p.get('crop_y',layout['crop_y'])
        boxes={k:box for turn in turns for k,box in turn['faces'].items()}
        included={name for name,(x,y,w,h) in boxes.items()
                  if wide or (left<=x and x+w<=left+width and top<=y and y+h<=top+height)}
        active={s['speaker'] for s in turns}
        seconds+=b-a
        if wide:wide_time+=b-a
        if active.issubset(included):visible+=b-a
        if included and active.isdisjoint(included) and not wide:wrong+=b-a
        if not wide and len(included)==1:
            face=next(iter(included))
            if previous and previous!=face:switches+=1
            previous=face
    if seconds<=0:raise ValueError("No annotated speech in this range.")
    return dict(scored_seconds=round(seconds,3),wrong_person_seconds=round(wrong,3),
                switches_per_minute=round(switches*60/seconds,2),visible_percent=round(100*visible/seconds,2),
                wide_seconds=round(wide_time,3))


def benchmark(video,labels):
    end=max(s['end'] for s in labels)
    layout=compute_smart_reframe_path(str(video),0,end,active_speaker=True,speech_segments=labels)
    return measure(layout,labels,end)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video',type=Path)
    parser.add_argument('labels',type=Path)
    args=parser.parse_args()
    print(json.dumps(benchmark(args.video,json.loads(args.labels.read_text(encoding='utf8'))),indent=2))
