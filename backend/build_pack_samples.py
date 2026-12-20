"""Rebuild the pack gallery from the bundled source through the real local review path."""
import os
os.environ['HF_HUB_OFFLINE']='1'
import shutil
import sys
import time
import tempfile
from pathlib import Path
from unittest.mock import patch
import cv2
from app.config import settings
from app.main import JobCreateRequest, submit_job
from app.queue import get_job
from app.assistant import design, templates
from app.pipeline.title_fx import ff

HERE=Path(__file__).resolve().parent
OUT=HERE/'storage/pack-check'
GALLERY=HERE.parent/'frontend/public/pack-previews'
HEADINGS={'sky':'Portraits','crimson':'On location','comment':'LIGHT','evergreen':'Golden hour',
          'proof':'The details','story':'In the garden','studio':'LIGHTING','podcast':'CAMERA TALK',
          'screen':'THE SETUP','explain':'Natural light','kinetic':'THE SHOT','editorial':'Soft light'}

def generate(name, folder):
    p,layers=design(name)
    cards=p['cards']
    HEADINGS.setdefault(name,p['layers'][0]['text'].title())
    layers[0].update(auto_text=False,text=HEADINGS[name])
    spec=dict(id=name,headline=HEADINGS[name],cards=cards,keyword='LIGHT' if name=='comment' else '')
    request=JobCreateRequest(url='demo:creator',edit_pack=spec,smart_edit=True,story_edit=True,
        auto_edit=True,review_before_render=True,local_only=True,ai_provider='local',language='auto',
        title_fx=layers,subtitle_style=p['caption'],template_color=p['color'],template_chunk=p['chunk'],
        edit_vibe=p['vibe'],zoom_intensity=p['zoom'],sfx_intensity=p['sfx'],broll_intensity=p['roll'],
        color_filter=p['grade'],framing=p['framing'],auto_clean_audio=p['clean'],video_quality='720p',
        music_file='studio_lofi' if p['music'] else None,music_volume=p['music'],beat_sync=bool(p['music']))
    jid=submit_job(request)['job_id']
    for _ in range(1200):
        job=get_job(jid)
        if job['status'] in ('error','awaiting_review'):break
        time.sleep(.25)
    if job['status']!='awaiting_review' or not job.get('clips'):
        raise RuntimeError((job.get('error'),job.get('progress'),job.get('notice')))
    candidate=job['review_candidates'][0]
    plan=candidate['edit_plan']
    assert plan['design']['id']==name and candidate['rendered_clip_url']
    src=Path(folder)/jid/'clip_1.mp4'
    OUT.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(src,OUT/(name+'.mp4'))
    if (src.with_suffix('.srt')).exists():shutil.copyfile(src.with_suffix('.srt'),OUT/(name+'.srt'))
    at=plan['design']['at']+1.22 if cards else 1.02
    print(name,at,candidate['duration'],plan.get('title_notices'),flush=True)
    ff(['-i',str(src),'-t','7.6','-vf','scale=360:640,fps=24','-c:v','libx264','-crf','19',
        '-c:a','aac','-movflags','+faststart',str(GALLERY/(name+'.mp4'))])
    cap=cv2.VideoCapture(str(GALLERY/(name+'.mp4')))
    cap.set(cv2.CAP_PROP_POS_MSEC,at*1000)
    ok,frame=cap.read()
    cap.release()
    assert ok and cv2.imwrite(str(GALLERY/(name+'.webp')),frame)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder,patch.multiple(settings,STORAGE_DIR=folder,
            DISABLE_PUBLISHING=True,GROQ_API_KEY='',GEMINI_API_KEY='',PEXELS_API_KEY=''):
        for key in sys.argv[1:] or [p['id'] for p in templates()]:
            generate(key,folder)
