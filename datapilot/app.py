from __future__ import annotations
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .data import load_data, profile
from .agent import analyze, model_configured

STATIC=Path(__file__).with_name("static")
app=FastAPI(title="DataPilot AI",version="0.2.0",description="Evidence-backed natural language data analysis")
app.mount("/static",StaticFiles(directory=STATIC),name="static")

class DatasetRequest(BaseModel):
    csv_text: str | None = Field(default=None,max_length=2_000_000)
class AnalysisRequest(DatasetRequest):
    question: str = Field(min_length=1,max_length=2000)
    use_llm: bool = False

@app.get("/",include_in_schema=False)
def index():
    return FileResponse(STATIC/"index.html")
@app.get("/api/health")
def health():
    return {"status":"ok","version":"0.2.0","llm_configured":model_configured()}
@app.post("/api/profile")
def get_profile(request:DatasetRequest):
    try:
        return profile(load_data(request.csv_text))
    except ValueError as exc:
        raise HTTPException(400,str(exc))
@app.post("/api/analyze")
def get_analysis(request:AnalysisRequest):
    try:
        if not request.question.strip():
            raise ValueError("请输入分析问题。")
        return analyze(load_data(request.csv_text),request.question,request.use_llm)
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    except RuntimeError as exc:
        raise HTTPException(502,str(exc))
