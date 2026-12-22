"""Local management UI for one ClipStudio workspace."""
import base64
import hashlib
import io
import json
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from PIL import Image

from app import connection_bridge as bridge, vision_store as store
from app.pipeline import vision_api


def guard(request: Request, response: Response):
    hosts={"localhost","127.0.0.1","::1"}
    try:
        origin=request.headers.get("origin")
        url=urlsplit(origin or "")
        allowed=(request.url.hostname in hosts and request.client and request.client.host in hosts and
                 (not origin or (url.scheme in ("http","https") and url.hostname in hosts)))
    except ValueError:
        allowed=False
    if not allowed or (request.method!="GET" and request.headers.get("x-clipstudio")!="connections"):
        raise HTTPException(403,"Open Connections from the local ClipStudio app.")
    response.headers["Cache-Control"]="no-store"


router=APIRouter(prefix="/api/connections",dependencies=[Depends(guard)])
# Test results live only for the server session. Never retain unsaved credentials.
_verified={}


def _signature(connection):
    return hashlib.sha256((connection.model+"\0"+connection.key).encode()).digest()


def describe(provider):
    if provider not in store.PROVIDERS:
        raise HTTPException(404,"Unknown vision provider.")
    name,models=store.PROVIDERS[provider]
    c=store.resolve(provider)
    return dict(id=provider,name=name,models=list(dict.fromkeys([c.model,*models])),
                model=c.model,source=c.source,configured=bool(c.key),
                verified=bool(c.key) and _verified.get(provider)==_signature(c))


@router.get("")
def dashboard():
    return dict(providers=[describe(name) for name in store.PROVIDERS],
                assistants=bridge.assistants(), tools=bridge.tools())


@router.post("/bridge/check")
def check_bridge():
    try:
        return bridge.check()
    except ValueError:
        raise HTTPException(503,"Check the local Python interpreter and MCP bridge script.") from None


async def _form(provider,request):
    # Parsing secrets explicitly avoids echoing invalid credentials in validation errors.
    if provider not in store.PROVIDERS:
        raise HTTPException(404,"Unknown vision provider.")
    try:
        if request.headers.get("content-type","").split(";")[0].strip()!="application/json":
            raise ValueError
        raw=bytearray()
        async for block in request.stream():
            if len(raw)+len(block)>8192:
                raise ValueError
            raw.extend(block)
        body=json.loads(raw)
        if not isinstance(body,dict) or set(body)-{"api_key","model"}:
            raise ValueError
        key=body.get("api_key","")
        if not isinstance(key,str) or not isinstance(body.get("model"),str):
            raise ValueError
        model,key=body["model"].strip(),key.strip()
        store.candidate(provider,model,key)
        return model,key
    except (TypeError,ValueError,RecursionError):
        raise HTTPException(422,"Enter a valid model ID and provider key.") from None


@router.put("/{provider}")
async def save(provider:str, request:Request):
    model,key=await _form(provider,request)
    try:
        await run_in_threadpool(store.save,provider,model,key)
    except (ValueError,OSError):
        raise HTTPException(503,"Could not save securely. Check workspace storage and encryption settings.") from None
    return dict(ok=True,message="Saved in this workspace.",provider=describe(provider))


@router.delete("/{provider}")
def disconnect(provider:str):
    if provider not in store.PROVIDERS:
        raise HTTPException(404,"Unknown vision provider.")
    try:
        store.remove(provider)
        _verified.pop(provider,None)
    except OSError:
        raise HTTPException(503,"Could not remove this connection.") from None
    return dict(ok=True,message="Workspace override removed.",provider=describe(provider))


def test_image():
    buffer=io.BytesIO()
    Image.new("RGB",(128,128),"#1955ed").save(buffer,format="PNG")
    return "data:image/png;base64,"+base64.b64encode(buffer.getvalue()).decode("ascii")


@router.post("/{provider}/test")
async def test_connection(provider:str, request:Request):
    model,key=await _form(provider,request)
    try:
        c=store.candidate(provider,model,key)
        prompt='Identify the dominant primary color in this image. Return JSON only with a single field "color" in English.'
        text,_=await run_in_threadpool(vision_api.send,provider,c,prompt,test_image())
        result=json.loads(text)
        if not isinstance(result,dict) or str(result.get("color","")).strip().lower()!="blue":
            raise ValueError
    except (ValueError,TypeError,RecursionError):
        _verified.pop(provider,None)
        raise HTTPException(502,"Vision check failed. Check the API key, model access, quota and network.") from None
    _verified[provider]=_signature(c)
    return dict(ok=True,message="Vision check passed on a generated image. No project footage was sent.")
