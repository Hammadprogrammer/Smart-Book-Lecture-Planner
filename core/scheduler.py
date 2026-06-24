import re
from typing import List

_IMAGE_MARKER_RE = re.compile(r'\[IMAGE:[^\]]+\]')

# Separator used internally between paragraphs within a day's lecture
_PARA_SEP = "\n\n"


def _clean_text(text: str) -> str:
    """Strip image markers to get plain text for word counting."""
    return _IMAGE_MARKER_RE.sub('', text)


def _split_paragraphs(text: str) -> List[str]:
    """
    Split text into paragraphs by blank lines.
    Image markers are kept as their own paragraph.
    """
    paras: List[str] = []
    buf: List[str] = []

    for line in text.splitlines():
        if line.strip() == "":
            if buf:
                paras.append("\n".join(buf).strip())
                buf = []
        else:
            buf.append(line)

    if buf:
        paras.append("\n".join(buf).strip())

    return [p for p in paras if p]


def split_into_lectures(text: str, days: int) -> List[str]:
    """
    Split text into exactly `days` chunks by distributing paragraphs evenly.
    No heading detection, no Q&A detection — just the raw content split fairly.
    """
    paras = _split_paragraphs(text)
    total = len(paras)

    if total == 0:
        return [""] * days

    base = total // days
    extra = total % days

    lectures: List[str] = []
    idx = 0
    for d in range(days):
        count = base + (1 if d < extra else 0)
        chunk = paras[idx: idx + count]
        idx += count
        lectures.append(_PARA_SEP.join(chunk) if chunk else "")

    return lectures


def get_topic_titles(text: str, days: int) -> List[str]:
    """
    Pick a short title for each day from first non-image, non-empty paragraph words.
    """
    paras = _split_paragraphs(text)
    total = len(paras)
    base = total // days
    extra = total % days

    titles: List[str] = []
    idx = 0
    for d in range(days):
        count = base + (1 if d < extra else 0)
        chunk = paras[idx: idx + count]
        idx += count
        # Find first paragraph that has real text (not an image marker)
        title = f"Day {d + 1}"
        for p in chunk:
            clean = _IMAGE_MARKER_RE.sub('', p).strip()
            if clean:
                words = clean.split()
                title = " ".join(words[:6])
                if len(words) > 6:
                    title += "..."
                break
        titles.append(title)

    return titles


def get_lecture_stats(lectures: List[str], topic_titles: List[str] = None) -> List[dict]:
    stats = []
    for i, lecture in enumerate(lectures, start=1):
        clean = _IMAGE_MARKER_RE.sub('', lecture)
        word_count = len(clean.split()) if clean.strip() else 0
        reading_minutes = max(1, round(word_count / 200))
        raw_title = (topic_titles[i - 1] if topic_titles and i - 1 < len(topic_titles) else f"Day {i}")
        title = _IMAGE_MARKER_RE.sub('', raw_title).strip() or f"Day {i}"
        preview_words = clean.split()[:25]
        preview = " ".join(preview_words) + ("..." if len(clean.split()) > 25 else "")
        stats.append({
            "day": i,
            "title": title,
            "word_count": word_count,
            "topic_count": 1,
            "reading_minutes": reading_minutes,
            "preview": preview,
        })
    return stats
