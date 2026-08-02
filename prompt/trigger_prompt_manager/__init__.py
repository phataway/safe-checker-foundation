from typing import Callable, Dict

from .trigger_prompt_electricity import get_temporary_electricity_trigger_prompt
from .trigger_prompt_highwork import get_work_at_height_trigger_prompt
from .trigger_prompt_kengji import get_kengji_trigger_prompt   # ← 新增这行

DEFAULT_WORK_TYPE = "TEMPORARY_ELECTRICITY"

PROMPT_BY_WORK_TYPE: Dict[str, Callable[[], str]] = {
    "TEMPORARY_ELECTRICITY": get_temporary_electricity_trigger_prompt,
    "WORK_AT_HEIGHT": get_work_at_height_trigger_prompt,
    "FOUNDATION_PIT": get_kengji_trigger_prompt,              # ← 新增这行
}

__all__ = [
    "DEFAULT_WORK_TYPE",
    "PROMPT_BY_WORK_TYPE",
    "get_temporary_electricity_trigger_prompt",
    "get_work_at_height_trigger_prompt",
    "get_kengji_trigger_prompt",                              # ← 新增这行
]