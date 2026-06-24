# 📚 Smart Book Lecture Planner

A web application that takes any PDF, DOCX, or TXT book and splits it into a personalized daily reading/lecture plan. PDF pages are rendered pixel-perfectly as images so the original formatting, diagrams, math, and layout are preserved exactly.

---

## ✨ Features

- **PDF Page Rendering** — Every PDF page is rendered as a PNG image (150 DPI) using PyMuPDF. What you see in the viewer is identical to the original PDF — fonts, tables, math formulas, diagrams, everything.
- **DOCX / TXT Support** — Word and text files are extracted as plain text and split into daily lectures.
- **Custom Study Duration** — Choose 1 to 365 days. Pages/content are distributed evenly across all days.
- **Interactive Lecture Viewer** — Modal viewer shows each day's content like a PDF reader. Full-width page images, scrollable.
- **PDF Download** — Download any day's lecture as a standalone PDF with the original pages embedded.
- **Progress Tracking** — Mark days as complete. Progress badge updates on each card.
- **Session Persistence** — Session data saved as JSON. Lectures remain accessible until server restarts.

---

## 🛠️ Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| Backend | **FastAPI** (Python) | Web server, API endpoints |
| PDF Processing | **PyMuPDF (fitz)** | Render PDF pages as PNG images |
| DOCX Processing | **python-docx** | Extract text from Word files |
| PDF Generation | **fpdf2** | Create downloadable lecture PDFs |
| Frontend | **HTML + Vanilla JS** | Single-page UI, no framework |
| Styling | **Tailwind CSS** (CDN) | Utility-first CSS |
| Templates | **Jinja2** | Server-side HTML rendering |
| Async File I/O | **aiofiles** | Non-blocking file saves |
| Server | **Uvicorn** | ASGI server for FastAPI |

---

## 📁 Project Structure

```
project/
├── main.py                  # FastAPI app — all routes & logic
├── core/
│   ├── __init__.py
│   ├── parser.py            # PDF page rendering, DOCX/TXT text extraction
│   ├── scheduler.py         # Split content evenly across N days
│   └── generator.py        # Build downloadable PDF from day content
├── templates/
│   └── index.html           # Complete frontend (HTML + CSS + JS)
├── sessions/                # Runtime: JSON session files per upload
├── session_images/          # Runtime: rendered page PNGs per session
├── uploads/                 # Runtime: temporary upload storage (auto-deleted)
├── requirements.txt         # Python dependencies
├── Procfile                 # Railway deployment start command
├── railway.toml             # Railway build & deploy config
└── .gitignore               # Ignores sessions, uploads, images, __pycache__
```

---

## ⚙️ How It Works

### PDF Upload Flow
```
User uploads PDF + selects N days
        ↓
PyMuPDF renders each page → PNG saved in session_images/{session_id}/
        ↓
Pages distributed evenly: total_pages / N days
        ↓
Each day's content stored as [IMAGE:page_0001.png] markers
        ↓
Session JSON saved in sessions/{session_id}.json
        ↓
Cards rendered for each day on the frontend
```

### Viewing a Lecture
```
User clicks Day card
        ↓
GET /lecture/{session_id}/{day} → returns image marker list
        ↓
Frontend splits markers → loads /images/{session_id}/page_XXXX.png
        ↓
Full-width page images displayed in modal (PDF reader style)
```

### Downloading a Lecture
```
User clicks Download PDF
        ↓
GET /download/{session_id}/{day}
        ↓
generator.py embeds each page PNG full-size into a new PDF
        ↓
Browser downloads the PDF file
```

---

## 🚀 Running Locally

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Start the server
```bash
uvicorn main:app --reload --port 8000
```

### 3. Open in browser
```
http://localhost:8000
```

---

## ☁️ Deploying to Railway

This app requires:
- **File system write access** (sessions, images) — Vercel/Netlify not suitable
- **PyMuPDF** (heavy C library, 80MB+) — needs no size limits
- **Long request handling** (large PDF rendering can take 30–60s)

**Railway** supports all of the above.

### Steps:
1. Push to GitHub
2. Go to [railway.app](https://railway.app) → Login with GitHub
3. New Project → Deploy from GitHub repo
4. Select your repository
5. Railway auto-detects `Procfile` and starts the server
6. Settings → Domains → Generate Domain → get your public URL

> **Why not Vercel?** Vercel has a read-only filesystem, 50MB deploy limit, and 10-second request timeout — all of which this app exceeds.

---

## 📋 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Serve the frontend HTML |
| `POST` | `/upload` | Upload file + days → returns session & stats |
| `GET` | `/lecture/{session_id}/{day}` | Get content for a specific day |
| `GET` | `/download/{session_id}/{day}` | Download day's lecture as PDF |
| `GET` | `/images/{session_id}/{filename}` | Serve a rendered page image |

---

## 📦 Requirements

```
fastapi==0.111.0
uvicorn[standard]==0.29.0
python-multipart==0.0.9
pymupdf>=1.23.0
python-docx==1.1.2
fpdf2==2.7.9
jinja2==3.1.4
aiofiles==23.2.1
```

---

## 📝 Notes

- **Sessions are not permanent** — stored in local filesystem. On server restart or Railway redeploy, sessions are lost and files must be re-uploaded.
- **Large PDFs** (200+ pages) may take 30–60 seconds to process. A live status indicator shows progress.
- **DOCX/TXT** files use text extraction — formatting may differ slightly from original.
- **Scanned PDFs** (image-only, no text layer) are fully supported since we render pages as images.
