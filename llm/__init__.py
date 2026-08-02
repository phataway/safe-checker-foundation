# -*- coding: utf-8 -*-
"""
LLM模块，提供语言模型相关功能
"""

from .llm_client import LLMClient, get_llm_client

__all__ = [
    'LLMClient',
    'get_llm_client'
]