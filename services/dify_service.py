import json
import os

import requests
from dotenv import load_dotenv

load_dotenv()

ARK_BASE_URL = os.getenv("ARK_BASE_URL", "").rstrip("/")
ARK_API_KEY = os.getenv("ARK_API_KEY", "")
ARK_MODEL_ID = os.getenv("ARK_MODEL_ID", "")
ARK_VL_MODEL_ID = os.getenv("ARK_VL_MODEL_ID", "")

SYSTEM_PROMPT = (
    "你是一个铁路科普漫剧编剧，请根据用户提供的关键词，"
    "输出一个包含分镜描述的 JSON 格式脚本。"
)

VL_PROMPT = (
    "你是一个铁路专家。请仔细看图，用简短的中文词语告诉我图中的铁路/列车是什么"
    "（例如：复兴号、和谐号、中车、绿皮火车等），只输出词汇，不要标点符号和废话。"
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


def recognize_railway(image_base64: str, mime_type: str = "image/jpeg") -> str:
    """调用 ModelScope 视觉模型识别图片中的铁路/列车关键词。"""
    if not ARK_BASE_URL or not ARK_API_KEY or not ARK_VL_MODEL_ID:
        raise RuntimeError(
            "缺少 ARK_BASE_URL、ARK_API_KEY 或 ARK_VL_MODEL_ID，请检查 .env 配置"
        )

    headers = {
        "Authorization": f"Bearer {ARK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": ARK_VL_MODEL_ID,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": VL_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{image_base64}"},
                    },
                ],
            }
        ],
    }

    response = requests.post(
        f"{ARK_BASE_URL}/chat/completions",
        headers=headers,
        json=payload,
        timeout=120,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"].strip()
    content = content.strip().strip("。．.！!，,、；;：:\"'“”‘’「」【】[]（）() \n\t")
    if not content:
        raise RuntimeError("视觉模型未返回识别结果")
    return content.splitlines()[0].strip()
