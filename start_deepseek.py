"""Prompt securely for a key each launch. No credentials are written to disk."""
import getpass
import os
import uvicorn

if __name__=="__main__":
    print("DataPilot AI v0.2 | DeepSeek Flash")
    key=getpass.getpass("DeepSeek API Key (input hidden): ").strip()
    if not key:
        raise SystemExit("API key is empty.")
    os.environ["LLM_API_KEY"]=key
    os.environ["LLM_MODEL"]="deepseek-flash"
    os.environ["LLM_BASE_URL"]="https://api.deepseek.com"
    print("Open http://127.0.0.1:8000 after server startup.")
    uvicorn.run("datapilot.app:app",host="127.0.0.1",port=8000)
