"""One conservative retry when a generated cutaway visibly fails in an export."""
from copy import deepcopy
from pathlib import Path
import logging
import os

from app.pipeline.director_review import review_and_repair
from app.pipeline.title_fx import ROOT


def retry_cutaway(rendered, clip, report, encode):
    plan = clip["edit_plan"]
    if (report.get("status") != "review" or (plan.get("locks") or {}).get("broll")
            or not plan.get("layers",{}).get("broll")):
        return report
    problems = [i for i in report["issues"] if i["code"] in ("render_black", "render_freeze")]
    if not problems:
        return report
    speed = clip["speed"]
    shots = plan.get("broll", [])
    # Never discard custom footage, a creator's edit, a fade before a cut, or a
    # dark section of the original. Only retry a Director-generated illustration.
    for index,r in enumerate(shots):
        file = Path(r.get("filepath") or "")
        if (not str(r.get("id","")).startswith("direct_roll_")
                or not file.name.endswith("_illustration.mp4")
                or file.resolve().parent != (ROOT/"assets"/"broll").resolve()):
            continue
        if not any(r["start"]/speed <= i["at"] < r["end"]/speed for i in problems):
            continue
        trial = deepcopy(clip)
        new = trial["edit_plan"]
        new["broll"].pop(index)
        dest = Path(rendered).with_name("checked-cutaway.mp4")
        try:
            encode(trial,dest)
            checked = review_and_repair(dest,dict(new,expected_duration=clip["duration"]))
            if checked["status"] != "pass":
                return report
            a,b = report["metrics"],checked["metrics"]
            if any(a[k]!=b[k] for k in ("width","height","duration")):
                return report
            for scene in new["creative_director"]["scenes"]:
                if scene["start"] <= r["start"]/speed < scene["end"]:
                    scene["applied"] = [x for x in scene.get("applied",[]) if x!="B-roll"] + ["Original restored"]
            checked.setdefault("repairs",[]).append(f'Restored original footage at {r["start"]/speed:.2f}s after a failed cutaway.')
            checked["before_metrics"] = report["metrics"]
            os.replace(dest,rendered)
            clip["edit_plan"] = new
            return checked
        except Exception:
            logging.getLogger(__name__).warning("Could not improve cutaway, keeping original export",exc_info=True)
            return report
    return report
