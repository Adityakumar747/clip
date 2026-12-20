import os
import logging
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)

# Ensure ffmpeg binary directory is included in PATH
try:
    import ffmpeg_downloader as ffdl
    ffmpeg_bin_dir = os.path.dirname(ffdl.ffmpeg_path or "")
    if ffmpeg_bin_dir and ffmpeg_bin_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = ffmpeg_bin_dir + os.pathsep + os.environ.get("PATH", "")
except Exception as e:
    logger.warning(f"Could not auto-add ffmpeg_downloader path: {e}")

class Settings(BaseSettings):
    RVM_MODEL_PATH: str = ""
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    PEXELS_API_KEY: str = os.getenv("PEXELS_API_KEY", "")
    DEFAULT_AI_PROVIDER: str = os.getenv("DEFAULT_AI_PROVIDER", "groq")
    STORAGE_DIR: str = os.getenv("STORAGE_DIR", "./storage")
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8000"))
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    MAX_UPLOAD_MB: int = 8192
    DISABLE_PUBLISHING: bool = False
    STUDIO_CREDENTIAL_KEY: str = ""
    COOKIES_FILE: str = os.getenv("COOKIES_FILE", "")
    COOKIES_BROWSER: str = os.getenv("COOKIES_BROWSER", "")

    class Config:
        env_file = ".env"

settings = Settings()

