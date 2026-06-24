import re
import docx
import fitz  # PyMuPDF
from pathlib import Path
from statistics import median
from typing import Tuple, List

# Marker format embedded in the text stream to indicate an image at that position
IMAGE_MARKER = "[IMAGE:{filename}]"
IMAGE_MARKER_RE = re.compile(r'\[IMAGE:([^\]]+)\]')


def render_pdf_pages(file_path: str, image_dir: str) -> List[str]:
    """
    Render every page of a PDF as a PNG at 150 dpi.
    Returns list of saved image paths in page order.
    """
    save_dir = Path(image_dir)
    save_dir.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(file_path)
    page_image_paths: List[str] = []
    mat = fitz.Matrix(150 / 72, 150 / 72)  # 150 dpi

    for page_num, page in enumerate(doc):
        pix = page.get_pixmap(matrix=mat, alpha=False)
        fname = f"page_{page_num + 1:04d}.png"
        out_path = save_dir / fname
        pix.save(str(out_path))
        page_image_paths.append(str(out_path))

    doc.close()
    return page_image_paths


_NUMBERED_ITEM = re.compile(r'^\d+[\.\)\:]\s')
_BULLET_ITEM   = re.compile(r'^[\-\•\*\–]\s')


def _join_lines(lines: List[str]) -> str:
    """
    Join a block's lines into a readable paragraph.
    - If ALL lines look like list items (numbered / bulleted), keep each on its own line.
    - Otherwise join with space, treating the last word of each line:
        ends with hyphen → merge
        ends with sentence punctuation → keep space
        short line (< 50 chars) that ends without punctuation → still join with space
    """
    if not lines:
        return ""
    if len(lines) == 1:
        return lines[0]

    # Check if block is a list (most lines start with number/bullet)
    list_lines = sum(1 for l in lines if _NUMBERED_ITEM.match(l) or _BULLET_ITEM.match(l))
    if list_lines >= len(lines) * 0.6:
        return "\n".join(lines)

    # Flow join
    result = ""
    for ln in lines:
        if not result:
            result = ln
        elif result.endswith("-"):
            result = result[:-1] + ln
        else:
            # add space between words
            if not result.endswith(" "):
                result += " "
            result += ln
    return result.strip()


def extract_content(file_path: str, image_dir: str = None) -> Tuple[str, List[str]]:
    """
    Returns (content_with_image_markers, list_of_all_image_paths).
    Content is plain text with [IMAGE:filename] markers inline at the
    exact position where images appeared in the original document.
    """
    suffix = Path(file_path).suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf(file_path, image_dir)
    elif suffix == ".docx":
        return _extract_docx(file_path, image_dir)
    elif suffix == ".txt":
        return _extract_txt(file_path), []
    else:
        raise ValueError(f"Unsupported file format: {suffix}")


def extract_text(file_path: str) -> str:
    """Backward-compat: strip image markers and return plain text only."""
    text, _ = extract_content(file_path)
    return IMAGE_MARKER_RE.sub('', text).strip()


def _extract_pdf(file_path: str, image_dir: str = None) -> Tuple[str, List[str]]:
    doc = fitz.open(file_path)
    img_save_dir = Path(image_dir) if image_dir else None
    if img_save_dir:
        img_save_dir.mkdir(parents=True, exist_ok=True)

    saved_xrefs: dict = {}
    img_counter = [0]
    all_image_paths: List[str] = []

    def _save_image(xref: int, page_num: int) -> str:
        if xref in saved_xrefs:
            return saved_xrefs[xref]
        try:
            base_image = doc.extract_image(xref)
            img_bytes = base_image["image"]
            ext = base_image["ext"]
            if len(img_bytes) < 2048:
                saved_xrefs[xref] = ""
                return ""
            img_counter[0] += 1
            fname = f"p{page_num+1}_img{img_counter[0]}.{ext}"
            img_path = img_save_dir / fname
            with open(img_path, "wb") as f:
                f.write(img_bytes)
            all_image_paths.append(str(img_path))
            saved_xrefs[xref] = fname
            return fname
        except Exception:
            saved_xrefs[xref] = ""
            return ""

    all_stream: List[str] = []

    for page_num, page in enumerate(doc):
        # Build image bbox→xref map for this page
        img_bbox_xref: dict = {}
        if img_save_dir:
            for img_info in page.get_images(full=True):
                xref = img_info[0]
                for rect in page.get_image_rects(xref):
                    key = (round(rect.x0), round(rect.y0))
                    img_bbox_xref[key] = xref

        page_parts: List[str] = []
        has_text = False

        # ---- Extract using dict mode: gives font sizes per span ----
        page_dict = page.get_text("dict", sort=True)

        for block in page_dict.get("blocks", []):
            btype = block.get("type", 0)

            if btype == 0:  # text block
                # Collect all lines with their dominant font size
                raw_lines: List[tuple] = []  # (text, font_size)
                for line in block.get("lines", []):
                    parts_txt = []
                    sizes = []
                    for span in line.get("spans", []):
                        t = span.get("text", "")
                        if t.strip():
                            parts_txt.append(t)
                            sizes.append(span.get("size", 11))
                    line_text = "".join(parts_txt).strip()
                    if line_text:
                        avg_size = sum(sizes) / len(sizes) if sizes else 11
                        raw_lines.append((line_text, avg_size))

                if not raw_lines:
                    continue

                # Determine body font size for this block (most common size)
                body_size = median(s for _, s in raw_lines)

                # Join lines into flowing text, respecting soft-hyphen merges
                flow_lines: List[str] = []
                buf = ""
                for ln, _ in raw_lines:
                    if buf.endswith("-") and ln and ln[0].islower():
                        buf = buf[:-1] + ln  # merge hyphenated word
                    elif buf:
                        flow_lines.append(buf)
                        buf = ln
                    else:
                        buf = ln
                if buf:
                    flow_lines.append(buf)

                # Rebuild as single flowing paragraph (lines joined with space)
                # unless a line is clearly a standalone item (numbered, symbol-only)
                result_para = _join_lines(flow_lines)
                if result_para:
                    page_parts.append(result_para)
                    has_text = True

            elif btype == 1 and img_save_dir:  # image block
                bx0, by0 = round(block.get("bbox", (0, 0, 0, 0))[0]), round(block.get("bbox", (0, 0, 0, 0))[1])
                xref = img_bbox_xref.get((bx0, by0))
                if xref is None:
                    for (kx, ky), v in img_bbox_xref.items():
                        if abs(kx - bx0) < 8 and abs(ky - by0) < 8:
                            xref = v
                            break
                if xref:
                    fname = _save_image(xref, page_num)
                    if fname:
                        page_parts.append(IMAGE_MARKER.format(filename=fname))

        # ---- Fallback for scanned pages: no embedded text layer ----
        if not has_text:
            fallback = page.get_text("text").strip()
            if fallback:
                page_parts.insert(0, fallback)

        if page_parts:
            all_stream.append("\n\n".join(page_parts))

    doc.close()
    return "\n\n".join(all_stream), all_image_paths


def _extract_docx(file_path: str, image_dir: str = None) -> Tuple[str, List[str]]:
    import zipfile, os
    img_save_dir = Path(image_dir) if image_dir else None
    if img_save_dir:
        img_save_dir.mkdir(parents=True, exist_ok=True)

    doc = docx.Document(file_path)
    all_image_paths: List[str] = []

    # Pre-extract all images from the docx zip
    rel_to_fname: dict = {}
    if img_save_dir:
        with zipfile.ZipFile(file_path, 'r') as z:
            media_files = [f for f in z.namelist() if f.startswith("word/media/")]
            for mf in media_files:
                fname = Path(mf).name
                dest = img_save_dir / fname
                with z.open(mf) as src, open(dest, "wb") as dst:
                    dst.write(src.read())
                all_image_paths.append(str(dest))
                rel_to_fname[fname] = fname

    # Build paragraph + inline image sequence using XML rels
    parts: List[str] = []
    if img_save_dir:
        from docx.oxml.ns import qn
        import lxml.etree as etree

        # Build rId → filename map from document relationships
        rid_to_fname: dict = {}
        doc_part = doc.part
        for rel in doc_part.rels.values():
            if "image" in rel.reltype:
                img_fname = Path(rel.target_ref).name
                rid_to_fname[rel.rId] = img_fname

        for para in doc.paragraphs:
            txt = para.text.strip()
            # Check for inline images in this paragraph
            blips = para._element.findall('.//' + qn('a:blip'))
            if blips:
                if txt:
                    parts.append(txt)
                for blip in blips:
                    rid = blip.get(qn('r:embed'))
                    if rid and rid in rid_to_fname:
                        fname = rid_to_fname[rid]
                        parts.append(IMAGE_MARKER.format(filename=fname))
            elif txt:
                parts.append(txt)
    else:
        for para in doc.paragraphs:
            txt = para.text.strip()
            if txt:
                parts.append(txt)

    return "\n\n".join(parts), all_image_paths


def _extract_txt(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()
