"""Extract style measurements only. Reference footage never becomes a project asset."""
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
import cv2


class ReferenceStyle(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    accent: str = Field(pattern=r"^#[A-Fa-f0-9]{6}$")
    background: str = Field(pattern=r"^#[A-Fa-f0-9]{6}$")
    pace: float = Field(ge=1.2, le=5)
    contrast: Literal["light","dark"]
    type_position: Literal["upper","lower"]
    energy: float = Field(ge=0,le=1)
    family: Literal["paper","noir","punch"]
    samples: int = Field(ge=1,le=5000)
    cuts: int = Field(ge=0,le=5000)


router = APIRouter()
LIMIT = 120*1024*1024


@router.post("/api/reference-style",response_model=ReferenceStyle)
def extract(file:UploadFile=File(...)):
    from app.pipeline.reference_style import analyze
    ext=Path(file.filename or "").suffix.lower()
    if ext not in {".png",".jpg",".jpeg",".mov",".mp4",".webm"}:
        raise HTTPException(422,"Choose an MP4, MOV, WebM, JPEG or PNG reference.")
    if file.size and file.size>LIMIT:
        raise HTTPException(413,"Choose a reference up to 120 MiB.")
    with TemporaryDirectory(prefix="studio-reference-") as tmp:
        path=Path(tmp)/("sample"+ext)
        size=0
        with path.open("wb") as output:
            while block:=file.file.read(1024*1024):
                size+=len(block)
                if size>LIMIT:
                    raise HTTPException(413,"Choose a reference up to 120 MiB.")
                output.write(block)
        with path.open("rb") as fp:
            header=fp.read(16)
        signatures={".png":b"\x89PNG\r\n\x1a\n",".jpg":b"\xff\xd8\xff",".jpeg":b"\xff\xd8\xff",".webm":b"\x1aE\xdf\xa3"}
        valid=(header.startswith(signatures[ext]) if ext in signatures
               else header[4:8] in (b"ftyp",b"moov",b"wide",b"mdat",b"free"))
        if not valid:
            raise HTTPException(422,"File contents do not match the selected media type.")
        try:
            return ReferenceStyle.model_validate(analyze(path))
        except (ValueError,RuntimeError,cv2.error,OSError,TypeError):
            raise HTTPException(422,"Could not read the reference. Try a shorter clip or a clear still.") from None
