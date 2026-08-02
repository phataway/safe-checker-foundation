from typing import Callable, Dict

from .check_prompt import L5_ADJUDICATION_PROMPT, get_check_prompt
from .check_prompt_highwork import get_check_prompt_highwork

L7_PROMPT_BY_WORK_TYPE: Dict[str, Callable[[], str]] = {
    "TEMPORARY_ELECTRICITY": get_check_prompt,
    "WORK_AT_HEIGHT": get_check_prompt_highwork,
}

__all__ = ["L5_ADJUDICATION_PROMPT", "L7_PROMPT_BY_WORK_TYPE"]
