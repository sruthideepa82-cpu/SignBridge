from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration. Values are read from environment variables prefixed
    with SIGNBRIDGE_ (for example SIGNBRIDGE_CAMERA_INDEX=1), or from backend/.env."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_prefix="SIGNBRIDGE_",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "SignBridge API"
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    camera_index: int = Field(default=0, ge=0)
    camera_width: int = Field(default=640, ge=1, le=7680)
    camera_height: int = Field(default=480, ge=1, le=4320)
    camera_fps: int = Field(default=30, ge=1, le=120)
    camera_jpeg_quality: int = Field(default=80, ge=1, le=100)
    camera_max_read_failures: int = Field(default=30, ge=1)
    # Development and testing only: read this video file (looping) instead of a webcam.
    camera_video_file: Path | None = None

    hand_detection_enabled: bool = True
    hand_model_path: Path = BACKEND_DIR / "models" / "hand_landmarker.task"
    hand_max_hands: int = Field(default=2, ge=1, le=2)
    hand_min_detection_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    hand_min_presence_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    hand_min_tracking_confidence: float = Field(default=0.5, ge=0.0, le=1.0)

    face_detection_enabled: bool = True
    face_model_path: Path = BACKEND_DIR / "models" / "face_landmarker.task"
    face_min_detection_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    face_min_presence_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    face_min_tracking_confidence: float = Field(default=0.5, ge=0.0, le=1.0)

    recognition_model_path: Path = BACKEND_DIR.parent / "ai-engine" / "models" / "static_classifier.joblib"
    recognition_threshold: float = Field(default=0.7, ge=0.0, le=1.0)

    # Number classifier (0-9) trained by ai-engine/training/numbers. Experimental and research-only: the
    # training images come from a dataset with research-use terms. It is not in the production models folder.
    number_model_path: Path = (
        BACKEND_DIR.parent / "ai-engine" / "experiments" / "numbers_v1" / "numbers_classifier.joblib"
    )
    number_threshold: float = Field(default=0.7, ge=0.0, le=1.0)

    # Temporal sign model trained by signbridge_training/02_train.py. The folder also holds features.py,
    # which the backend imports so training and serving share one feature function.
    sequence_code_dir: Path = BACKEND_DIR.parent / "signbridge_training"
    sequence_model_dir: Path = BACKEND_DIR.parent / "signbridge_training" / "model"
    sequence_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    phrase_model_path: Path = BACKEND_DIR.parent / "ai-engine" / "models" / "phrase_classifier.joblib"
    phrase_threshold: float = Field(default=0.7, ge=0.0, le=1.0)

    # Developer-only dataset collection. Off unless explicitly enabled; the routes return 404 otherwise.
    developer_tools_enabled: bool = False
    ai_engine_dir: Path = BACKEND_DIR.parent / "ai-engine"
    dataset_dir: Path = BACKEND_DIR.parent / "ai-engine" / "dataset"
    dataset_vocabulary_path: Path = BACKEND_DIR.parent / "ai-engine" / "dataset" / "metadata" / "vocabulary.json"
    dataset_min_frames: int = Field(default=10, ge=1)
    dataset_max_frames: int = Field(default=600, ge=10)

    # Gemini Live transcription. The key keeps its existing name in backend/.env. It is a SecretStr, is used only on the
    # server, and is never returned by any endpoint.
    gemini_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_KEY", "SIGNBRIDGE_GEMINI_API_KEY"),
    )
    transcription_enabled: bool = True
    transcription_model: str = Field(default="gemini-3.5-transcribe-live", min_length=1)
    # Length of one Gemini Live session. Gemini caps a live session at 10 minutes, so rotate before that.
    transcription_gemini_session_seconds: int = Field(default=540, ge=60, le=590)
    # Total length of one browser connection, including pauses.
    transcription_max_connection_seconds: int = Field(default=1800, ge=60, le=7200)
    # 3200 bytes is 100 ms of 16 kHz mono 16-bit PCM. The default allows one second per frame.
    transcription_max_frame_bytes: int = Field(default=32000, ge=3200, le=65536)
    transcription_max_concurrent_sessions: int = Field(default=2, ge=1, le=8)
    transcription_drain_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
