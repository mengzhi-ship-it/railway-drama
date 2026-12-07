import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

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


def compose_video(episode_id: str) -> str:
    """触发生成整集视频，返回合成任务的 task_id。"""
    response = requests.post(
        f"{API_PREFIX}/episodes/{episode_id}/finalize",
        json={},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    task_id = payload.get("task_id") or (payload.get("data") or {}).get("task_id")
    if not task_id:
        raise RuntimeError(f"视频合成任务未返回 task_id: {payload}")
    return str(task_id)


def get_episode_video_url(drama_id: str, episode_id: str) -> str:
    """合成完成后，从剧集中读取最终视频地址。"""
    response = requests.get(f"{API_PREFIX}/dramas/{drama_id}", timeout=30)
    response.raise_for_status()
    episodes = response.json()["data"].get("episodes") or []
    episode = next(
        (item for item in episodes if str(item.get("id")) == str(episode_id)),
        None,
    )
    if not episode:
        raise RuntimeError(f"漫剧 {drama_id} 中找不到剧集 {episode_id}")

    video_url = episode.get("video_url") or episode.get("local_path") or ""
    if not video_url:
        raise RuntimeError("视频合成完成，但剧集未返回视频地址")
    if video_url.startswith("/"):
        video_url = f"{LMD_BASE_URL}{video_url}"
    return video_url


def generate_video(drama_id: str, episode_id: str, limit: int | None = None) -> list[str]:
    """为剧集下的分镜提交视频生成任务，返回 task_id 列表；limit 可限制分镜数量。"""
    response = requests.get(f"{API_PREFIX}/episodes/{episode_id}/storyboards", timeout=30)
    response.raise_for_status()
    payload = response.json()["data"]
    storyboards = payload.get("storyboards", payload) if isinstance(payload, dict) else payload
    if not storyboards:
        raise RuntimeError(f"剧集 {episode_id} 没有分镜，无法生成视频")
    if limit:
        storyboards = storyboards[:limit]

    task_ids = []
    for storyboard in storyboards:
        body = {
            "drama_id": drama_id,
            "storyboard_id": storyboard["id"],
            "prompt": storyboard.get("video_prompt") or storyboard.get("description") or "",
            "style": "realistic",
            "aspect_ratio": "16:9",
            "duration": storyboard.get("duration") or 5,
        }
        image_url = storyboard.get("composed_image") or storyboard.get("image_url")
        if image_url:
            body["image_url"] = image_url
            body["reference_image_urls"] = [image_url]

        created = requests.post(f"{API_PREFIX}/videos", json=body, timeout=60)
        created.raise_for_status()
        task_id = created.json().get("task_id") or (created.json().get("data") or {}).get("task_id")
        if not task_id:
            raise RuntimeError(f"分镜 {storyboard['id']} 未返回视频任务 ID: {created.text[:300]}")
        task_ids.append(str(task_id))

    return task_ids


def wait_video_tasks(task_ids: list[str], timeout_sec: int = 1800) -> None:
    """并发等待所有分镜视频任务完成。"""
    if not task_ids:
        return
    workers = min(4, len(task_ids))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(poll_task, task_id, timeout_sec) for task_id in task_ids]
        for future in futures:
            future.result()
