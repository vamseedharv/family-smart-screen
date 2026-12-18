"""Request DTOs (``extra='forbid'`` everywhere, SEC-19). Shapes follow openapi.yaml 0.2.1."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ModeName = Literal[
    "photo_frame", "night", "video", "music", "ask", "reminder_alert", "quiz", "admin"
]


class ModeChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: ModeName
    reason: Literal["touch", "voice", "button", "api", "admin"] = "api"


class SimButtonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    press: Literal["short", "long"] = "short"


class SimSensorsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pir_motion: bool | None = None
    light_lux: float | None = Field(default=None, ge=0, le=100000)


class SimClockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offset_seconds: int | None = None
    set_to: str | None = None


class SimMediaPlayingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    playing: bool
