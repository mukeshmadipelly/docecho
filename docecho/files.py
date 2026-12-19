"""Local extraction. A page is the largest unit allowed for a citation."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pypdfium2 as pdf
from PIL import Image, ImageOps

MAX_BYTES = 25 * 1024**2
MAX_PAGES = 200
MAX_TEXT = 1_000_000


@lru_cache(maxsize=1)
def reader():
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def recognize(image):
    if image.width * image.height > 32_000_000:
        raise ValueError("Image exceeds 32 megapixels.")
    image = ImageOps.exif_transpose(image)
    image.thumbnail((2400, 2400))
    lines, _ = reader()(np.array(image.convert("RGB"))[:, :, ::-1].copy())
    return "\n".join(line[1] for line in lines or [])


def pages(name, data, force_ocr, tables=None):
    ext = Path(name).suffix.lower()
    stream = BytesIO(data)
    if ext in {".txt", ".md", ".csv", ".log"}:
        yield 1, "Text", data.decode("utf-8-sig")
    elif ext in {".png", ".jpeg", ".jpg", ".webp", ".bmp"}:
        with Image.open(stream) as img:
            yield 1, "OCR", recognize(img)
    elif ext == ".pdf":
        book = pdf.PdfDocument(data)
        try:
            if len(book) > MAX_PAGES:
                raise ValueError("Split PDFs larger than 200 pages before importing.")
            for i in range(len(book)):
                page = book[i]
                try:
                    text = "" if force_ocr else page.get_textpage().get_text_bounded().strip()
                    method = "PDF"
                    if not text or (len(text) < 45 and any(page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]))):
                        scale = min(2.6, 2200 / max(page.get_size()))
                        scanned = recognize(page.render(scale=scale).to_pil())
                        if len(scanned) > len(text):
                            method, text = "OCR", scanned
                    yield i + 1, method, text
                finally:
                    page.close()
        finally:
            book.close()
    elif ext in {".docx", ".xlsx"}:
        with ZipFile(stream) as archive:
            if sum(item.file_size for item in archive.infolist()) > 64 * 1024**2:
                raise ValueError("Expanded Office document exceeds 64 MB.")
        if ext == ".docx":
            from docx import Document
            doc = Document(stream)
            lines = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                lines.extend(" | ".join(c.text for c in row.cells) for row in table.rows)
            yield 1, "Word", "\n".join(lines)
        else:
            from openpyxl import load_workbook
            book = load_workbook(stream, read_only=True, data_only=True, keep_links=False)
            try:
                for i, sheet in enumerate(book, 1):
                    if sheet.max_row and sheet.max_column and sheet.max_row * sheet.max_column > 500_000:
                        raise ValueError("Split sheets larger than 500,000 cells.")
                    lines, rows = [], []
                    for number, row in enumerate(sheet.values, 1):
                        if all(v is None for v in row):
                            continue
                        values = [str(v) if v is not None else "" for v in row]
                        lines.append(" | ".join(values))
                        if tables is not None:
                            rows.append((number, values))
                    if lines:
                        if tables is not None:
                            tables.append((sheet.title, rows))
                        yield i, "Sheet", sheet.title + "\n" + "\n".join(lines)
            finally:
                book.close()
    else:
        raise ValueError("Choose a PDF, DOCX, XLSX, plain text, Markdown, CSV or image file.")


def extract(name, data, force_ocr=False, tables=None):
    result, total = [], 0
    for page, method, text in pages(name, data, force_ocr, tables):
        text = text.replace("\x00", "").replace("\r\n", "\n").strip()
        total += len(text)
        if total > MAX_TEXT:
            raise ValueError("Split documents with over one million characters.")
        if text:
            result.append((page, method, text))
    if not result:
        raise ValueError("No readable text found. Try a clearer scan or force PDF OCR.")
    return result
