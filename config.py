import os
import logging
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

logger = logging.getLogger(__name__)


class Config:
    # --- LLM 配置 ---
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "sk-ws-H.EDEDHIP.HbOa.MEYCIQDLnucinE7eAajkMLrdqLUYiketNh-peMp81TD2p10MywIhAJm2hENuvk-piP06-sVjhVHL2410xkQkySlMgxEIS3fE")
    DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    DEEPSEEK_MODEL_NAME = os.getenv("DEEPSEEK_MODEL_NAME", "deepseek-chat")

    # --- Neo4j 知识图谱配置 ---
    NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
    NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "huafan123")  # 建议修改默认密码

    # --- PostgreSQL 长期记忆配置 ---
    PG_HOST = os.getenv("PG_HOST", "postgre")
    PG_PORT = int(os.getenv("PG_PORT", 5432))
    PG_DATABASE = os.getenv("PG_DATABASE", "zhai_agent")
    PG_USER = os.getenv("PG_USER", "postgres")
    PG_PASSWORD = os.getenv("PG_PASSWORD", "huafan123")  # 建议修改默认密码

    # --- Redis 短期记忆配置 ---
    REDIS_HOST = os.getenv("REDIS_HOST", "redis")
    REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
    REDIS_DB = int(os.getenv("REDIS_DB", 0))
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)

    # --- RAG 配置 ---
    RAG_MODEL_NAME = os.getenv("RAG_MODEL_NAME", "BAAI/bge-reranker-base")

    DASHSCOPE_API_KEY = "sk-ws-H.EDEDHIP.HbOa.MEYCIQDLnucinE7eAajkMLrdqLUYiketNh-peMp81TD2p10MywIhAJm2hENuvk-piP06-sVjhVHL2410xkQkySlMgxEIS3fE"
    DASHSCOPE_BASE_URL = os.getenv(
        "DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )
    DASHSCOPE_VLM_MODEL = os.getenv("DASHSCOPE_VLM_MODEL", "qwen3-vl-plus")

    # --- OpenAI GPT-5.2 配置 ---
    OPENAI_API_KEY = os.getenv(
        "OPENAI_API_KEY", "sk-ws-H.EDEDHIP.HbOa.MEYCIQDLnucinE7eAajkMLrdqLUYiketNh-peMp81TD2p10MywIhAJm2hENuvk-piP06-sVjhVHL2410xkQkySlMgxEIS3fE"
    )
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://sg.uiuiapi.com/v1")
    OPENAI_VLM_MODEL = os.getenv("OPENAI_VLM_MODEL", "gpt-5.2")


# 实例化供其他模块使用
settings = Config()
