"""
Color Filter Preset Definitions for ffmpeg `-vf` chain.
Positioned after crop/reframe and before subtitle burn-in.
"""

FILTER_PRESETS = {
    "none": "",
    "vibrant": "eq=saturation=1.3:contrast=1.1",
    "warm": "colorbalance=rs=0.1:gs=0.02:bs=-0.1",
    "cool": "colorbalance=rs=-0.08:gs=0.0:bs=0.12",
    "moody_bw": "hue=s=0,eq=contrast=1.2:brightness=-0.02",
    "cinematic_vignette": "eq=contrast=1.08:saturation=1.1,vignette=PI/5",
}

def get_filter_ffmpeg_expr(preset_key: str) -> str:
    """Returns ffmpeg vf filter expression string for given preset key."""
    return FILTER_PRESETS.get(preset_key.lower(), "")
