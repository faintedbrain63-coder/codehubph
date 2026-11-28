"""Document utilities. Inputs and outputs are not persisted to application storage."""
import io
import re
import warnings
from pathlib import Path

from docx import Document
from docx.shared import Pt
from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

MAX_PAGES = 100
MAX_IMAGE_PIXELS = 20_000_000
MAX_TEXT_STREAM_BYTES = 2 * 1024 * 1024
MAX_TOTAL_TEXT_STREAM_BYTES = 12 * 1024 * 1024


class ToolError(ValueError):
    pass


def page_selection(value, count):
    if not value.strip():
        return list(range(count))
    result = []
    for part in value.replace("–", "-").split(","):
        match = re.fullmatch(r"\s*([0-9]{1,3})(?:\s*-\s*([0-9]{1,3}))?\s*", part)
        if not match:
            raise ToolError("Use page numbers and ranges, such as 1, 3-5, 2.")
        start, end = int(match[1]), int(match[2] or match[1])
        if not 1 <= start <= end <= count:
            raise ToolError(f"Page numbers must be between 1 and {count}, with ranges in ascending order.")
        result.extend(range(start - 1, end))
        if len(result) > MAX_PAGES:
            raise ToolError("Choose no more than 100 output pages.")
    return result


def read_pdf(upload):
    upload.seek(0)
    if not upload.read(1024).lstrip().startswith(b"%PDF-"):
        raise ToolError("This file is not a valid PDF. Choose a PDF document and try again.")
    upload.seek(0)
    reader = PdfReader(upload)
    if reader.is_encrypted:
        raise ToolError("Password-protected PDFs are not supported. Upload an unlocked copy.")
    if not 0 < len(reader.pages) <= MAX_PAGES:
        raise ToolError("Each PDF must contain between 1 and 100 pages.")
    return reader


def _pdf_bytes(writer):
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _text_pages(reader):
    total = 0
    texts = []
    for page in reader.pages:
        contents = page.get_contents()
        size = len(contents.get_data()) if contents is not None else 0
        total += size
        if size > MAX_TEXT_STREAM_BYTES or total > MAX_TOTAL_TEXT_STREAM_BYTES:
            raise ToolError("This PDF is too complex for online text extraction. Try a smaller document.")
        text = page.extract_text() or ""
        # XML 1.0 cannot represent these controls in a Word document.
        texts.append(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", text))
    if not any(text.strip() for text in texts):
        raise ToolError("No selectable text was found. This may be a scanned PDF; use OCR before converting it.")
    return texts


def _overlay(page, data):
    page.transfer_rotation_to_content()
    width, height = float(page.mediabox.width), float(page.mediabox.height)
    overlay = PdfWriter().add_blank_page(width=width, height=height)
    overlay[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/CHPText"): DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        })}),
    })
    size = data["font_size"]
    x = width * data["x"] / 100
    y = height * (1 - data["y"] / 100) - size
    color = " ".join(str(int(data["color"][i:i + 2], 16) / 255) for i in (1, 3, 5))
    commands = [f"q BT /CHPText {size} Tf {color} rg {size * 1.25} TL {x} {y} Td"]
    for index, line in enumerate(data["text"].replace("\r\n", "\n").replace("\r", "\n").split("\n")):
        if index:
            commands.append("T*")
        commands.append(f"<{line.expandtabs(4).encode('cp1252').hex()}> Tj")
    commands.append("ET Q")
    stream = DecodedStreamObject()
    stream.set_data("\n".join(commands).encode("ascii"))
    overlay[NameObject("/Contents")] = stream
    page.merge_page(overlay)


def _images_pdf(files):
    images = []
    total_pixels = 0
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            for upload in files:
                upload.seek(0)
                with Image.open(upload) as original:
                    if original.format not in ("JPEG", "PNG", "WEBP"):
                        raise ToolError("Choose JPG, PNG or WebP images.")
                    total_pixels += original.width * original.height
                    if total_pixels > MAX_IMAGE_PIXELS:
                        raise ToolError("Your images exceed 20 million pixels in total. Resize them and try again.")
                    oriented = ImageOps.exif_transpose(original)
                    rgba = oriented.convert("RGBA")
                    image = Image.new("RGB", rgba.size, "white")
                    image.paste(rgba, mask=rgba.getchannel("A"))
                    images.append(image)
        output = io.BytesIO()
        images[0].save(output, "PDF", save_all=True, append_images=images[1:], resolution=100)
        return output.getvalue(), "images.pdf", "application/pdf"
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ToolError("An image could not be opened or is too large. Choose a smaller JPG, PNG or WebP.")
    finally:
        for image in images:
            image.close()


def process_document(slug, data):
    files = data["files"]
    if slug == "images-to-pdf":
        return _images_pdf(files)
    readers = [read_pdf(upload) for upload in files]
    if sum(len(reader.pages) for reader in readers) > MAX_PAGES:
        raise ToolError("Your PDFs exceed 100 pages in total. Choose fewer pages or files.")
    reader = readers[0]
    stem = re.sub(r"[^\w .-]", "", Path(files[0].name).stem)[:80].strip(" .") or "document"
    if slug in ("pdf-to-word", "pdf-to-text"):
        texts = _text_pages(reader)
        if slug == "pdf-to-text":
            return "\n\n\f\n\n".join(texts).encode("utf-8"), f"{stem}.txt", "text/plain; charset=utf-8"
        document = Document()
        document.styles["Normal"].font.size = Pt(11)
        for index, text in enumerate(texts):
            if index:
                document.add_page_break()
            for paragraph in text.split("\n\n"):
                document.add_paragraph(paragraph)
        output = io.BytesIO()
        document.save(output)
        return output.getvalue(), f"{stem}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    writer = PdfWriter()
    if slug == "merge-pdf":
        for source in readers:
            writer.append(source, import_outline=False, excluded_fields=["/AA"])
        return _pdf_bytes(writer), "merged.pdf", "application/pdf"
    selection = page_selection(data.get("pages", ""), len(reader.pages))
    if slug == "pdf-editor" and data["text"] and data["text_page"] > len(selection):
        raise ToolError(f"The text page must be 0 (all pages) or an output page between 1 and {len(selection)}.")
    # append preserves form resources; reset translations lets repeated pages be edited independently.
    for output_index, source_index in enumerate(selection, 1):
        writer.reset_translation(reader)
        writer.append(reader, pages=[source_index], import_outline=False, excluded_fields=["/AA"])
        page = writer.pages[-1]
        if slug == "pdf-editor":
            if data["rotation"] != "0":
                page.rotate(int(data["rotation"]))
            if data["text"] and data["text_page"] in (0, output_index):
                _overlay(page, data)
    suffix = "edited" if slug == "pdf-editor" else "pages"
    return _pdf_bytes(writer), f"{stem}-{suffix}.pdf", "application/pdf"
