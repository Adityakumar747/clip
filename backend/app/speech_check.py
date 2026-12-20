"""A repeatable local recognition check. The reference text never enters Whisper."""
import base64
import subprocess
import tempfile
import wave
import threading
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.privacy import local_scope
from app.workspace import uploaded, whisper_ready
from app.voice import _load, _lock as voice_lock

router=APIRouter()
_lock=threading.Lock()
scripts={
    "en":("Move the light to the left. Keep the camera still and try again.",None),
    "hi":("आज हम एक नया वीडियो बना रहे हैं। सबसे पहले हम अपनी कहानी लिखेंगे। उसके बाद हम काम शुरू करेंगे।",None),
    "hinglish":("आज हम एक नया वीडियो बना रहे हैं। सबसे पहले हम अपनी स्टोरी लिखेंगे। उसके बाद हम वीडियो एडिट करेंगे।",
                "Aaj hum ek naya video bana rahe hain. Sabse pehle hum apni story likhenge. Uske baad hum video edit karenge."),
}


def synthetic(path,speech,language):
    from piper import SynthesisConfig
    if language=="en":
        from app.voice import narrate
        return narrate(speech,language,path)
    config=SynthesisConfig(length_scale=1.19,noise_scale=.42,noise_w_scale=.48)
    with voice_lock,wave.open(str(path),"wb") as output:
        for chunk in _load(language).synthesize(speech,syn_config=config):
            if not output.getnframes():
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(chunk.sample_rate)
            output.writeframes(chunk.audio_int16_bytes)
            output.writeframes(bytes(round(chunk.sample_rate*.3)*2))


class Trial(BaseModel):
    language:Literal["en","hi","hinglish"]
    asset:str|None=Field(default=None,min_length=1,max_length=300)
    start:float=Field(default=0,ge=0,allow_inf_nan=False)


@router.post("/speech-check")
def check(body:Trial):
    from app.pipeline.transcriber import get_whisper_model, _romanize, local_segments
    speech,reference=scripts[body.language]
    language="en" if body.language=="en" else "hi"
    if not whisper_ready():
        raise HTTPException(409,"Install the configured local Whisper model to compare speech.")
    try:
        with _lock,local_scope(True),tempfile.TemporaryDirectory() as d:
            path=Path(d)/"speech.wav"
            if body.asset:
                source=uploaded(body.asset).path
                subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-protocol_whitelist","file",
                                "-ss",str(body.start),"-i",str(source),"-t","12","-vn","-ac","1",
                                "-ar","16000",str(path)],capture_output=True,check=True,timeout=45)
                if path.stat().st_size<1000:
                    raise HTTPException(422,"Choose a time within the video.")
            else:
                synthetic(path,speech,language)
            with wave.open(str(path),"rb") as wav:
                duration=wav.getnframes()/wav.getframerate()
            chunks,_=local_segments(get_whisper_model(),str(path),body.language)
            def display(text):
                return _romanize(text) if body.language=="hinglish" else text

            segments=[]
            for chunk in chunks:
                text=chunk.text.strip()
                start=max(0.,float(chunk.start))
                end=min(duration,float(chunk.end))
                if not text:
                    continue
                words=[dict(text=display(word.word.strip()),start=word.start,end=min(duration,word.end))
                       for word in (chunk.words or []) if word.word.strip() and 0<=word.start<min(duration,word.end)]
                segments.append(dict(raw=text,display=display(text),words=words,
                                     start=start if start<end else 0,end=end if start<end else duration))
            raw=" ".join(x["raw"] for x in segments)
            return dict(audio=base64.b64encode(path.read_bytes()).decode("ascii"),raw=raw,
                        reference=None if body.asset else reference or speech,
                        display=display(raw),segments=segments,duration=duration)
    except (ImportError,OSError,RuntimeError,ValueError,wave.Error,subprocess.SubprocessError) as exc:
        raise HTTPException(422,"Check the audio track, source time and local Whisper and Piper installations.") from exc
