from fpdf import FPDF
from pathlib import Path
import io
import re
import unicodedata


def _safe(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return normalized.encode("latin-1", errors="replace").decode("latin-1")


class LecturePDF(FPDF):
    def __init__(self, day: int, book_name: str = "Book"):
        super().__init__()
        self.day = day
        self.book_name = book_name

    def header(self):
        self.set_fill_color(15, 23, 42)
        self.rect(0, 0, 210, 22, "F")
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(255, 255, 255)
        self.set_xy(0, 5)
        self.cell(0, 10, _safe(f"  Smart Book Lecture Planner  |  {self.book_name}"), align="L")
        self.set_font("Helvetica", "", 11)
        self.set_xy(0, 5)
        self.cell(0, 10, f"Day {self.day} Lecture  ", align="R")
        self.ln(18)

    def footer(self):
        self.set_y(-14)
        self.set_fill_color(15, 23, 42)
        self.rect(0, self.get_y(), 210, 20, "F")
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 180)
        self.cell(0, 10, f"Day {self.day} | Smart Book Lecture Planner | Page {self.page_no()}", align="C")

    def chapter_title(self, title: str):
        self.set_fill_color(30, 41, 59)
        self.set_text_color(99, 179, 237)
        self.set_font("Helvetica", "B", 14)
        self.set_x(10)
        self.cell(0, 10, _safe(title), ln=True)
        self.set_draw_color(99, 179, 237)
        self.set_line_width(0.4)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(4)

    def chapter_body(self, body: str):
        self.set_font("Helvetica", "", 11)
        self.set_text_color(30, 30, 50)
        paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
        for para in paragraphs:
            self.set_x(10)
            self.multi_cell(190, 6, _safe(para))
            self.ln(3)


def _is_question_unit(title: str) -> bool:
    s = title.strip()
    if re.match(r"^Q\.?\s*\d*[\.\)\:]?\s+\S", s, re.IGNORECASE):
        return True
    if re.match(r"^(question|ques|que|q)\s*\d+\s*[\.\:\)]", s, re.IGNORECASE):
        return True
    if s.endswith('?'):
        return True
    return False


IMAGE_MARKER_RE_GEN = re.compile(r'\[IMAGE:([^\]]+)\]')


def generate_lecture_pdf(day: int, lecture_text: str, book_name: str = "Book",
                         image_paths: list = None, image_dir: str = None) -> bytes:
    pdf = LecturePDF(day=day, book_name=book_name)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    pdf.set_margins(15, 15, 15)

    # Detect early whether we are in page-render mode (PDF image pages)
    _segments_check = IMAGE_MARKER_RE_GEN.split(lecture_text)
    _text_check = [s.strip() for _i, s in enumerate(_segments_check) if _i % 2 == 0 and s.strip()]
    _page_render_early = len(_text_check) == 0 and lecture_text.strip()

    if not _page_render_early:
        pdf.chapter_title(f"Day {day} — {book_name}")

    if not lecture_text.strip():
        pdf.set_font("Helvetica", "I", 11)
        pdf.set_text_color(120, 120, 140)
        pdf.cell(0, 10, "No content available for this day.", ln=True)
        return bytes(pdf.output())

    img_dir = Path(image_dir) if image_dir else None

    # Split by [IMAGE:...] markers — alternate text / image-filename
    segments = IMAGE_MARKER_RE_GEN.split(lecture_text)

    # Detect page-render mode: content is ONLY image markers (PDF page renders)
    text_segments = [s.strip() for i, s in enumerate(segments) if i % 2 == 0 and s.strip()]
    page_render_mode = len(text_segments) == 0

    img_counter = [0]
    first_page_render = [True]

    for i, seg in enumerate(segments):
        if i % 2 == 0:
            para = seg.strip()
            if not para:
                continue
            for p in re.split(r'\n\n+', para):
                p = p.strip()
                if not p:
                    continue
                pdf.set_font("Helvetica", "", 11)
                pdf.set_text_color(30, 30, 30)
                pdf.set_x(15)
                pdf.multi_cell(180, 6, _safe(p))
                pdf.ln(3)
        else:
            fname = seg.strip()
            if img_dir and fname:
                img_path = img_dir / fname
                if img_path.exists():
                    try:
                        if page_render_mode:
                            # Full page render — fill entire page, no caption
                            if first_page_render[0]:
                                first_page_render[0] = False
                            else:
                                pdf.add_page()
                            pdf.image(str(img_path), x=0, y=0, w=210, h=297)
                        else:
                            img_counter[0] += 1
                            pdf.image(str(img_path), x=15, w=180)
                            pdf.set_font("Helvetica", "I", 9)
                            pdf.set_text_color(100, 110, 130)
                            pdf.set_x(15)
                            pdf.cell(0, 5, f"Figure {img_counter[0]}", ln=True)
                            pdf.ln(4)
                    except Exception:
                        pass

    return bytes(pdf.output())
