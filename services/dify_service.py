import json
import os

import requests
from dotenv import load_dotenv

load_dotenv()

ARK_BASE_URL = os.getenv("ARK_BASE_URL", "").rstrip("/")
ARK_API_KEY = os.getenv("ARK_API_KEY", "")
ARK_MODEL_ID = os.getenv("ARK_MODEL_ID", "")

SYSTEM_PROMPT = (
    "你是一个铁路科普漫剧编剧，请根据用户提供的关键词，"
    "输出一个包含分镜描述的 JSON 格式脚本。"
)


def dify_generate_script(keyword: str) -> dict:
    """调用 ModelScope（OpenAI 兼容接口）生成漫剧脚本，返回解析后的 JSON 剧本。"""
    if not ARK_BASE_URL or not ARK_API_KEY or not ARK_MODEL_ID:
        raise RuntimeError(
            "缺少 ARK_BASE_URL、ARK_API_KEY 或 ARK_MODEL_ID，请检查 .env 配置"
        )

    headers = {
        "Authorization": f"Bearer {ARK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": ARK_MODEL_ID,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"关键词：{keyword}"},
        ],
        "response_format": {"type": "json_object"},
    }

    response = requests.post(
        f"{ARK_BASE_URL}/chat/completions",
        headers=headers,
        json=payload,
        timeout=120,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return json.loads(content)
