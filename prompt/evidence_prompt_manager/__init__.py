from typing import Callable, Dict

from .l4_prompt import get_l4_prompt
from .l4_prompt_highwork import get_l4_prompt_highwork

L4_PROMPT_BY_WORK_TYPE: Dict[str, Callable[[], str]] = {
    "TEMPORARY_ELECTRICITY": get_l4_prompt,
    "WORK_AT_HEIGHT": get_l4_prompt_highwork,
}
