from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator

RaceSpecial = Literal["regular", "worlds", "kona"]


class SplitItem(BaseModel):
    code: Literal["swim", "t1", "bike", "t2", "run"]
    time_s: float | None = None


def normalize_employee_status(value: object) -> object:
    """Принимает устаревший not_employee как former."""
    return "former" if value == "not_employee" else value


EmployeeStatusStr = Annotated[str, BeforeValidator(normalize_employee_status)]
