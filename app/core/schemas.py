from typing import Literal

from pydantic import BaseModel

RaceSpecial = Literal["regular", "worlds", "kona"]


class SplitItem(BaseModel):
    code: Literal["swim", "t1", "bike", "t2", "run"]
    time_s: float | None = None
