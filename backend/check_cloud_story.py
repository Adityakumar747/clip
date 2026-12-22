"""Replay an approved storyboard locally. Never submit a second billable request."""
from pathlib import Path
import json
from unittest.mock import patch
from app.pipeline import creative,cloud_story
from check_cinema import root,render

def replay(source,scenes,beats,provider):
    folder=root/"renders"
    previous=json.loads((folder/"phase6/plan.json").read_text(encoding="utf8"))
    decisions=json.loads((folder/"phase7/decisions.json").read_text(encoding="utf8"))
    assert len(beats)==len(scenes)==len(decisions)==7
    for i,beat in enumerate(beats):
        assert beat["text"]==previous["story"]["beats"][i]["text"]
        assert scenes[i]["visual"]["source_times"]==previous["creative_director"]["scenes"][i]["visual"]["source_times"]
    rows=[[int(i),*[r[k] for k in ("kind","motif","palette","icon","move","description","story")]]
          for i,r in decisions.items()]
    return cloud_story.validate(rows,list(range(7)),scenes,provider,decisions["0"]["model"])

original=creative.apply_direction
def apply(plan,segments,keep,speed,local_only,source=None,**kwargs):
    # Reproduce cloud decisions from saved responses in the offline test.
    def use_saved(src,scenes):
        from app.pipeline.director_vision import _offline
        from app.pipeline.story_beats import beats
        changes=replay(src,scenes,[vars(b) for b in beats(segments,keep)],"groq")
        for s in scenes:
            _offline(s)
        cloud_story.merge(scenes,changes)
        return "groq"
    with patch("app.pipeline.director_vision.enrich",use_saved):
        return original(plan,segments,keep,speed,True,source=source,reference_style=kwargs.get("reference_style"))

if __name__=="__main__":
    with patch.object(creative,"apply_direction",apply):
        render("phase7","saffron")
    plan=json.loads((root/"renders/phase7/plan.json").read_text(encoding="utf8"))
    assert plan["creative_director"]["vision"]=="groq"
