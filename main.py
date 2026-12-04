from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from services.dify_service import dify_generate_script
from services.lmd_service import (
    add_episode,
    create_drama,
    generate_storyboard,
    poll_task,
)

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="RailwayDrama", description="铁路科普漫剧生成编排层")


class GenerateRequest(BaseModel):
    keyword: str


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(BASE_DIR / "index.html")


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/generate")
def generate(request: GenerateRequest):
    try:
        script_data = dify_generate_script(request.keyword)
        drama_id = create_drama(f"科普漫剧：{request.keyword}")
        episode_id = add_episode(drama_id, script_data)
        task_id = generate_storyboard(episode_id)
        result = poll_task(task_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"code": 200, "message": "success", "data": result}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
