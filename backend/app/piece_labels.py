"""Piece labels are stable associations within one issued batch."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

Condition = Literal["stain", "tear", "defect", "other"]

CONDITIONS = {
    "stain": ("Stain", "दाग"),
    "tear": ("Tear", "फटा हुआ"),
    "defect": ("Defect", "खराबी"),
    "other": ("Other", "अन्य"),
}


class PieceFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    piece: StrictInt = Field(gt=0, le=1000000)
    outcome: Literal["rejected", "disputed", "rework"]
    condition: Condition


def piece_label(batch_id, piece):
    return f"{batch_id}/{piece:02d}" if piece is not None else None
