from typing import Any, Callable, List, Optional

from .hypothesis_prompt_electricity import (
    build_complete_prompt_temporary_electricity,
)
from .hypothesis_prompt_highwork import build_complete_prompt_work_at_height

PromptBuilder = Callable[[List[Any]], str]

DEFAULT_WORK_TYPE = "TEMPORARY_ELECTRICITY"

PROMPT_BUILDER_BY_WORK_TYPE: dict[str, PromptBuilder] = {
    "TEMPORARY_ELECTRICITY": build_complete_prompt_temporary_electricity,
    "WORK_AT_HEIGHT": build_complete_prompt_work_at_height,
}


def build_hypothesis_prompt(trigger_hits: List[Any], work_type: Optional[str]) -> str:
    builder = (
        PROMPT_BUILDER_BY_WORK_TYPE.get(work_type)
        or PROMPT_BUILDER_BY_WORK_TYPE[DEFAULT_WORK_TYPE]
    )
    return builder(trigger_hits)


__all__ = [
    "DEFAULT_WORK_TYPE",
    "PROMPT_BUILDER_BY_WORK_TYPE",
    "build_complete_prompt_temporary_electricity",
    "build_complete_prompt_work_at_height",
    "build_hypothesis_prompt",
]
