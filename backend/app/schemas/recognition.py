from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


Coordinate = Annotated[float, Field(allow_inf_nan=False, ge=-100, le=100)]
HandLandmarks = Annotated[list[tuple[Coordinate, Coordinate, Coordinate]], Field(min_length=21, max_length=21)]


class LandmarkRecognitionRequest(BaseModel):
    """One browser frame, not raw video. Stateless: never opens the server camera."""

    model_config = ConfigDict(extra="forbid")
    hands: list[HandLandmarks] = Field(max_length=2)
    frame_sequence: int = Field(ge=1, le=2**53 - 1, strict=True)


class RecognitionResponse(BaseModel):
    status: Literal["camera_off", "no_model", "no_hand", "two_hands", "uncertain", "recognized"]
    label: str | None = None
    confidence: float | None = None
    threshold: float
    frame_sequence: int
    detail: str | None = None
    # True when the active model is not verified (for example trained on public data). Clients must show it.
    experimental: bool | None = None
    verification: str | None = None

SequenceStatus = Literal[
    "camera_off",
    "detection_unavailable",
    "no_model",
    "warming_up",
    "no_hand",
    "uncertain",
    "recognized",
]


class SequenceTopItem(BaseModel):
    word: str
    confidence: float


class SequenceResponse(BaseModel):
    status: SequenceStatus
    word: str | None = None
    confidence: float | None = None
    top3: list[SequenceTopItem] = []
    threshold: float
    frame_sequence: int
    window_frames: int
    collected_frames: int = 0
    hand_frames: int = 0
    caveat: str | None = None
    detail: str | None = None
