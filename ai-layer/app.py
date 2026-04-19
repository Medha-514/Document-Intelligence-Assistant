import shutil
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from rag.build_index import build_or_update_index
from rag.retrieval import ask_question

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PDF_DIR = BASE_DIR / "rag" / "pdfs"
PDF_DIR.mkdir(parents=True, exist_ok=True)


@app.get("/health")
def health():
    return {"status": "AI Layer is running"}


@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    try:
        if not file.filename:
            return {"success": False, "message": "No file selected"}

        if not file.filename.lower().endswith(".pdf"):
            return {"success": False, "message": "Only PDF files are allowed"}

        save_path = PDF_DIR / file.filename

        with open(save_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        result = build_or_update_index(str(save_path))

        return {
            "success": True,
            "message": f"{file.filename} uploaded and indexed successfully",
            "details": result
        }

    except Exception as e:
        return {
            "success": False,
            "message": str(e)
        }


@app.post("/ask")
async def ask(query: str = Form(...)):
    try:
        if not query.strip():
            return {
                "success": False,
                "answer": "Query cannot be empty"
            }

        answer = ask_question(query)

        return {
            "success": True,
            "answer": answer
        }

    except Exception as e:
        return {
            "success": False,
            "answer": f"Error: {str(e)}"
        }