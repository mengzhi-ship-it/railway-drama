import json
import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()

LMD_BASE_URL = os.getenv("LMD_BASE_URL", "http://localhost:5679").rstrip("/")
API_PREFIX = f"{LMD_BASE_URL}/api/v1"


def create_drama(title: str) -> str:
    """创建漫剧，返回 drama_id。"""
    response = requests.post(
        f"{API_PREFIX}/dramas",
        json={"title": title},
        timeout=30,
    )
    response.raise_for_status()
    return str(response.json()["data"]["id"])


def add_episode(drama_id: str, script: dict) -> str:
    """将剧本保存为漫剧的第 1 集，返回 episode_id。"""
    episode = {
        "episode_number": 1,
        "title": "第1集",
        "script_content": json.dumps(script, ensure_ascii=False),
    }
    response = requests.put(
        f"{API_PREFIX}/dramas/{drama_id}/episodes",
        json={"episodes": [episode]},
        timeout=30,
    )
    response.raise_for_status()

    drama = requests.get(f"{API_PREFIX}/dramas/{drama_id}", timeout=30)
    drama.raise_for_status()
    episodes = drama.json()["data"].get("episodes") or []
    if not episodes:
        raise RuntimeError(f"漫剧 {drama_id} 保存后未找到剧集")

    episode_id = next(
        (item["id"] for item in episodes if item.get("episode_number") == 1),
        episodes[0]["id"],
    )
    return str(episode_id)


def generate_storyboard(episode_id: str) -> str:
    """为剧集生成分镜，返回 task_id。"""
    response = requests.post(
        f"{API_PREFIX}/episodes/{episode_id}/storyboards",
        json={},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["data"]["task_id"]


def poll_task(task_id: str, timeout_sec: int = 600):
    """轮询任务状态：completed 返回结果，failed 抛异常，超时抛 TimeoutError。"""
    time.sleep(0.5)

    deadline = time.monotonic() + timeout_sec
    url = f"{API_PREFIX}/tasks/{task_id}"

    while True:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        data = response.json()["data"]

        status = data.get("status")
        if status in ("completed", "succeeded", "success"):
            result = data.get("result")
            if isinstance(result, str):
                try:
                    return json.loads(result)
                except json.JSONDecodeError:
                    return result
            return result
        if status in ("failed", "error", "cancelled"):
            reason = data.get("error") or data.get("message") or data
            raise RuntimeError(f"任务 {task_id} 执行失败: {reason}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"轮询任务 {task_id} 超时（{timeout_sec} 秒）")

        time.sleep(2)
