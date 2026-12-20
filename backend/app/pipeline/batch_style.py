"""Copy a design, leaving every destination's content and cuts intact."""
from copy import deepcopy

from app.pipeline.director import build_edit_plan, place_cutaways
from app.pipeline.story_cut import title_layers


_GROUPS = {
    "captions": ("subtitle_style", "custom_subtitle_style"),
    "music": ("music_preset", "music_volume", "custom_music_path"),
    "filter": ("color_filter",),
    "speed": ("speed",),
    "output": ("video_quality", "aspect_ratio", "end_card_thumbnail", "end_card_duration"),
    "framing": ("reframe_mode", "crop_offset_x", "split_left_x", "split_right_x"),
    "titles": (), "broll": (), "zooms": (), "sfx": (), "clean_audio": (),
}


def _style_titles(plan, template, clip, segments, speed):
    effects = template.get("title_fx") or []
    if not effects:
        return
    target = plan.get("title_fx")
    if target:
        for i, title in enumerate(target):
            title.update({k: v for k,v in effects[min(i, len(effects)-1)].items()
                          if k not in ("text", "auto_text", "start", "seconds")})
    else:
        # Never copy the words from another clip. New openers use local text.
        plan["title_fx"] = title_layers(
            [{**effects[0], "auto_text":True, "start":0}], segments,
            clip["keep_segments"], speed, notices=plan.setdefault("title_notices", []))


def batch_changes(clip, request, segments):
    template = request.get("edit_plan") or {}
    plan = deepcopy(clip.get("edit_plan") or {})
    selected = request.get("batch_fields")
    fields = set(_GROUPS if selected is None else selected)
    if not fields or fields.difference(_GROUPS):
        raise ValueError("Choose supported style fields to apply.")
    for key, locked in (plan.get("locks") or {}).items():
        if locked:
            fields.discard(key)
    changes = {k:request[k] for group in fields for k in _GROUPS[group]
               if request.get(k) is not None}
    if not plan:
        return changes
    speed = changes.get("speed") or clip.get("speed") or 1
    previous = clip.get("speed", 1)
    if speed != previous:
        for title in plan.get("title_fx") or []:
            title["start"] = round(float(title.get("start", 0)) * previous / speed, 4)
            title["seconds"] = max(1, min(8, float(title["seconds"]) * previous / speed))
    layers = plan.setdefault("layers", {})
    source = template.get("layers") or {}
    for name in ("captions","music","titles","zooms","sfx","broll","clean_audio"):
        if name in fields and name in source:
            layers[name] = bool(source[name])
    if "music" in fields:
        if "music" not in source and "music_preset" in changes:
            layers["music"] = bool(changes.get("custom_music_path") or changes["music_preset"]!="none")
        if "music" in template:
            plan["music"] = deepcopy(template["music"])
    if "clean_audio" in fields and "clean_audio" in source:
        plan["clean_audio"] = {"enabled":layers["clean_audio"],"loudnorm":layers["clean_audio"]}
    if "titles" in fields:
        _style_titles(plan, template, clip, segments, speed)
        if template.get("design"):
            from app.pipeline.pack_motion import Pack,plan_pack
            target=plan.get("design") or {}
            data=dict(template["design"],at=None,headline=target.get("headline",""),
                      assets=target.get("assets",[]),keyword=target.get("keyword",""),handle=target.get("handle",""),
                      accent_text=target.get("accent_text",""))
            plan["design"]=plan_pack(Pack.model_validate(data),segments,clip["keep_segments"],speed)
        else:
            plan.pop("design",None)
    timed = fields.intersection(source).intersection(("zooms","sfx","broll"))
    if timed:
        controls = template.get("controls") or {}
        def mode(layer, key, default):
            if layer not in timed or not layers[layer]:
                return "off"
            value = controls.get(key)
            return default if value in ("off",None) else value
        # Timing is always generated from the destination words and retained
        # spans. Source paths from the request are never used for cutaways.
        regenerated = build_edit_plan(
            transcript_segments=segments, clip_start=clip["start"], clip_end=clip["end"],
            existing_keep_segments=clip["keep_segments"], speech_driven=True,
            zoom_intensity=mode("zooms","zoom_intensity","subtle"),
            sfx_intensity=mode("sfx","sfx_intensity","light"),
            broll_intensity=mode("broll","broll_intensity","balanced"),
            edit_vibe=template.get("vibe", "story"))
        for key, control in (("zooms","zoom_intensity"), ("sfx","sfx_intensity"), ("broll","broll_intensity")):
            if key in timed:
                plan.setdefault("controls", {})[control] = regenerated["controls"][control]
                if layers[key]:
                    plan[key] = regenerated[key]
        if "broll" in timed and layers["broll"]:
            plan["broll"] = place_cutaways(plan["broll"], plan.get("title_fx") or [],
                                            sum(b-a for a,b in clip["keep_segments"]), speed)
            if plan["broll"]:
                plan.pop("stock_notice", None)
            else:
                plan["stock_notice"] = "No matching cutaway. Kept original footage."
    if plan != clip.get("edit_plan") or "music_preset" in changes:
        changes["edit_plan"] = plan
    return changes
