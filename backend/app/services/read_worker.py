"""Turns one uploaded file into lines of text. Runs as its own process, never inside the API.

File parsers are a classic attack surface. Here a crash, hang or exploit meets a process with a time
limit and an environment without the app's secrets.
Usage: python -I read_worker.py <mime> [path to tesseract]   file on stdin, JSON on stdout
"""
import json
import subprocess
import sys

MAX_PAGES, MAX_ROWS, MAX_PIXELS = 5, 400, 2500


def rows_from_pdf(page) -> list[tuple[str, float]]:
    """Join words that share a baseline, so a label and its value stay together."""
    lines: list[list] = []
    for x0, _, _, y1, word, *_ in sorted(page.get_text("words"), key=lambda w: (w[3], w[0])):
        if lines and abs(lines[-1][0] - y1) <= 3:
            lines[-1][1].append((x0, word))
        else:
            lines.append([y1, [(x0, word)]])
    return [(" ".join(w for _, w in sorted(words)), 1.0) for _, words in lines]


def rows_from_image(data: bytes, tesseract: str) -> list[tuple[str, float]]:
    out = subprocess.run([tesseract, "stdin", "stdout", "--psm", "6", "tsv"], input=data, capture_output=True,
                         timeout=15, check=True).stdout.decode("utf-8", "replace")
    lines: dict[tuple, list] = {}
    for row in out.splitlines()[1:]:
        cells = row.split("\t")
        if len(cells) == 12 and cells[11].strip() and float(cells[10]) >= 0:
            lines.setdefault(tuple(cells[1:5]), []).append((cells[11], float(cells[10]) / 100))
    return [(" ".join(w for w, _ in words), sum(c for _, c in words) / len(words)) for words in lines.values()]


def read(data: bytes, mime: str, tesseract: str) -> dict:
    if mime != "application/pdf":
        if not tesseract:
            return {"status": "unavailable"}
        return {"status": "completed", "engine": "tesseract", "rows": rows_from_image(data, tesseract)}
    import pymupdf
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if pdf.needs_pass:
            return {"status": "failed", "reason": "password_protected"}
        pages = [pdf[i] for i in range(min(len(pdf), MAX_PAGES))]
        rows = [row for page in pages for row in rows_from_pdf(page)]
        if sum(len(text) for text, _ in rows) >= 20:
            return {"status": "completed", "engine": "pdf-text", "rows": rows}
        if not tesseract:  # a scan without a text layer
            return {"status": "unavailable"}
        rows = []
        for page in pages[:2]:
            zoom = min(200 / 72, MAX_PIXELS / max(page.rect.width, page.rect.height, 1))
            image = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
            rows += rows_from_image(image, tesseract)
        return {"status": "completed", "engine": "tesseract", "rows": rows}


if __name__ == "__main__":
    try:
        result = read(sys.stdin.buffer.read(), sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")
    except Exception as exc:  # the parent stores only the kind of failure, never file content
        result = {"status": "failed", "reason": type(exc).__name__}
    if "rows" in result:
        result["rows"] = [(text[:300], conf) for text, conf in result["rows"][:MAX_ROWS]]
    sys.stdout.buffer.write(json.dumps(result).encode())
