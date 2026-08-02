# -*- coding: utf-8 -*-
"""
兼容旧导入路径的临时用电风险命题提示词入口。

新代码应从 prompt.hypothesis_prompt_manager 获取 prompt。
"""

from prompt.hypothesis_prompt_manager.hypothesis_prompt_electricity import (
    HYPOTHESIS_GENERATION_PROMPT,
    build_complete_prompt,
    build_complete_prompt_temporary_electricity,
    format_trigger_hits_for_prompt,
    get_hypothesis_prompt,
)

__all__ = [
    "HYPOTHESIS_GENERATION_PROMPT",
    "build_complete_prompt",
    "build_complete_prompt_temporary_electricity",
    "format_trigger_hits_for_prompt",
    "get_hypothesis_prompt",
]
