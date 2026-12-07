import base64
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from services.dify_service import dify_generate_script, recognize_railway
from services.lmd_service import (
    add_episode,
    compose_video,
    create_drama,
    generate_storyboard,
    generate_video,
    get_episode_video_url,
    poll_task,
    wait_video_tasks,
)

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="RailwayDrama", description="铁路科普漫剧生成编排层")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


class GenerateRequest(BaseModel):
    keyword: str


PRESET_VIDEOS = {
    "中车": "/static/zhongche.mp4",
    "受电弓": "/static/shoudiangong.mp4",
    "传承": "/static/shoudiangong.mp4",
    "岗位分工": "/static/tiejinandang.mp4",
    "铁路职责": "/static/tiejinandang.mp4",
}


def _match_preset(keyword: str) -> str | None:
    for key, video_url in PRESET_VIDEOS.items():
        if key in keyword:
            return video_url
    return None


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(BASE_DIR / "index.html")


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/generate")
def generate(request: GenerateRequest):
    preset_url = _match_preset(request.keyword)
    if preset_url:
        return {
            "code": 200,
            "data": {"video_url": preset_url, "storyboards": []},
        }

    data = _run_pipeline(request.keyword)
    return {"code": 200, "message": "success", "data": data}


@app.post("/upload")
async def upload(image: UploadFile = File(...)):
    content = await image.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传的图片为空")

    try:
        keyword = recognize_railway(
            base64.b64encode(content).decode("ascii"),
            image.content_type or "image/jpeg",
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"图片识别失败：{exc}") from exc

    preset_url = _match_preset(keyword)
    if preset_url:
        return {
            "code": 200,
            "data": {
                "video_url": preset_url,
                "storyboards": [],
                "keyword": keyword,
            },
        }

    data = _run_pipeline(keyword)
    data["keyword"] = keyword
    return {"code": 200, "message": "success", "data": data}


def _run_pipeline(keyword: str) -> dict:
    try:
        script_data = dify_generate_script(keyword)
        drama_id = create_drama(f"科普漫剧：{keyword}")
        episode_id = add_episode(drama_id, script_data)
        storyboard_task_id = generate_storyboard(episode_id)
        storyboard_result = poll_task(storyboard_task_id)

        video_task_ids = generate_video(drama_id, episode_id, limit=5)
        wait_video_tasks(video_task_ids)

        compose_task_id = compose_video(episode_id)
        poll_task(compose_task_id)
        video_url = get_episode_video_url(drama_id, episode_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    storyboards = (
        storyboard_result.get("storyboards")
        if isinstance(storyboard_result, dict)
        else storyboard_result
    )
    return {"storyboards": storyboards, "video_url": video_url}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
