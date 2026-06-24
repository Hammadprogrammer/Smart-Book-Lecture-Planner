import os
import uuid
import json
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, File, Form, UploadFile, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, FileResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import aiofiles

from core.parser import extract_content, render_pdf_pages
from core.scheduler import split_into_lectures, get_lecture_stats, get_topic_titles
from core.generator import generate_lecture_pdf

BASE_DIR = Path(__file__).parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

SESSION_DIR = BASE_DIR / "sessions"
SESSION_DIR.mkdir(exist_ok=True)

IMAGES_DIR = BASE_DIR / "session_images"
IMAGES_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Smart Book Lecture Planner", version="1.0.0")

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def save_session(session_id: str, data: dict):
    path = SESSION_DIR / f"{session_id}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def load_session(session_id: str) -> Optional[dict]:
    path = SESSION_DIR / f"{session_id}.json"
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/upload")
async def upload_book(
    file: UploadFile = File(...),
    days: int = Form(...),
):
    allowed = {".pdf", ".docx", ".txt"}
    suffix = Path(file.filename).suffix.lower()
    if suffix not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {suffix}. Use PDF, DOCX, or TXT.")

    if days < 1 or days > 365:
        raise HTTPException(status_code=400, detail="Days must be between 1 and 365.")

    session_id = str(uuid.uuid4())
    file_path = UPLOAD_DIR / f"{session_id}{suffix}"

    async with aiofiles.open(file_path, "wb") as out_file:
        content = await file.read()
        await out_file.write(content)

    img_folder = str(IMAGES_DIR / session_id)

    try:
        if suffix == ".pdf":
            # Render each page as PNG — pixel-perfect layout match
            page_image_paths = render_pdf_pages(str(file_path), img_folder)
            if not page_image_paths:
                file_path.unlink(missing_ok=True)
                raise HTTPException(status_code=422, detail="Could not render PDF pages. File may be encrypted or corrupted.")

            total_pages = len(page_image_paths)
            # Distribute pages evenly across days
            days = min(days, total_pages)
            base = total_pages // days
            extra = total_pages % days
            day_pages: List[List[str]] = []
            idx = 0
            for d in range(days):
                count = base + (1 if d < extra else 0)
                day_pages.append(page_image_paths[idx: idx + count])
                idx += count

            # Build lecture content as image-marker strings per day
            lectures = [
                "\n\n".join(f"[IMAGE:{Path(p).name}]" for p in pages)
                for pages in day_pages
            ]

            # Stats per day
            stats = []
            for i, pages in enumerate(day_pages, start=1):
                stats.append({
                    "day": i,
                    "title": f"Pages {Path(pages[0]).stem.split('_')[-1]}-{Path(pages[-1]).stem.split('_')[-1]}",
                    "word_count": 0,
                    "topic_count": len(pages),
                    "reading_minutes": max(1, len(pages) * 2),
                    "preview": f"{len(pages)} page(s)",
                })

        else:
            # DOCX / TXT — text extraction
            text, _ = extract_content(str(file_path))
            if not text.strip():
                file_path.unlink(missing_ok=True)
                raise HTTPException(status_code=422, detail="Could not extract any text from this file.")
            lectures = split_into_lectures(text, days)
            topic_titles = get_topic_titles(text, days)
            stats = get_lecture_stats(lectures, topic_titles)

    except HTTPException:
        raise
    except Exception as e:
        file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Could not process file: {str(e)}")

    session_data = {
        "session_id": session_id,
        "book_name": Path(file.filename).stem,
        "days": days,
        "total_words": sum(s.get("word_count", 0) for s in stats),
        "lectures": lectures,
        "stats": stats,
    }
    save_session(session_id, session_data)
    file_path.unlink(missing_ok=True)

    return JSONResponse({
        "session_id": session_id,
        "book_name": session_data["book_name"],
        "days": days,
        "total_words": session_data["total_words"],
        "stats": stats,
    })


@app.get("/images/{session_id}/{filename}")
async def serve_image(session_id: str, filename: str):
    img_path = IMAGES_DIR / session_id / filename
    if not img_path.exists():
        raise HTTPException(status_code=404, detail="Image not found.")
    return FileResponse(str(img_path))


@app.get("/lecture/{session_id}/{day}")
async def get_lecture(session_id: str, day: int):
    session = load_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found. Please re-upload your file.")

    lectures = session["lectures"]
    if day < 1 or day > len(lectures):
        raise HTTPException(status_code=404, detail=f"Day {day} not found.")

    return JSONResponse({
        "day": day,
        "book_name": session["book_name"],
        "content": lectures[day - 1],
        "stats": session["stats"][day - 1],
        "session_id": session_id,
    })


@app.get("/download/{session_id}/{day}")
async def download_lecture_pdf(session_id: str, day: int):
    session = load_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found. Please re-upload your file.")

    lectures = session["lectures"]
    if day < 1 or day > len(lectures):
        raise HTTPException(status_code=404, detail=f"Day {day} not found.")

    pdf_bytes = generate_lecture_pdf(
        day=day,
        lecture_text=lectures[day - 1],
        book_name=session["book_name"],
        image_dir=str(IMAGES_DIR / session_id),
    )

    book_slug = session["book_name"].replace(" ", "_")[:30]
    filename = f"{book_slug}_Day_{day}_Lecture.pdf"

    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
