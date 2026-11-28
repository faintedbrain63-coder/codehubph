import io
from unittest.mock import patch

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase
from django.urls import reverse
from django.utils.html import escape
from docx import Document
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from core.testing import BaseTestCase
from core.tool_forms import DocumentToolForm, MAX_UPLOAD_BYTES
from core.tool_processing import ToolError, page_selection
from core.tools import TOOLS, TOOLS_BY_SLUG


def pdf_upload(texts=("Hello from CodeHubPH",), encrypted=False):
    writer = PdfWriter()
    for text in texts:
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")}),
        })})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 40 720 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = stream
    if encrypted:
        writer.encrypt("secret")
    output = io.BytesIO()
    writer.write(output)
    return SimpleUploadedFile("sample.pdf", output.getvalue(), content_type="application/pdf")


class PageSelectionTests(SimpleTestCase):
    def test_page_selection_keeps_requested_order_and_duplicates(self):
        self.assertEqual(page_selection("3, 1-2, 1", 3), [2, 0, 1, 0])
        self.assertEqual(page_selection("", 3), [0, 1, 2])

    def test_invalid_and_oversized_selections_are_rejected(self):
        for value in ("0", "2-1", "4", "1,,2", "1;2", "1-100,1"):
            with self.subTest(value=value), self.assertRaises(ToolError):
                page_selection(value, 100 if value == "1-100,1" else 3)

    def test_file_size_and_all_multiple_files_are_validated(self):
        upload = SimpleUploadedFile("large.pdf", b"x")
        upload.size = MAX_UPLOAD_BYTES + 1
        form = DocumentToolForm({}, {"files": [upload]}, tool=TOOLS_BY_SLUG["pdf-to-word"])
        self.assertFalse(form.is_valid())
        self.assertIn("20 MB", str(form.errors))
        files = [pdf_upload() for _ in range(11)]
        form = DocumentToolForm({}, {"files": files}, tool=TOOLS_BY_SLUG["merge-pdf"])
        self.assertFalse(form.is_valid())
        self.assertIn("10 files", str(form.errors))


class PublicToolsTests(BaseTestCase):
    def post_tool(self, slug, data=None, ajax=True):
        return self.client.post(reverse("core:tool_detail", args=[slug]), data or {"files": pdf_upload()},
                                **({"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"} if ajax else {}))

    def test_public_directory_workspaces_and_landing_links(self):
        self.assertContains(self.client.get(reverse("core:home")), 'href="/tools/"')
        directory = self.client.get(reverse("core:tools"))
        self.assertContains(directory, "data-tool-card", count=len(TOOLS))
        for tool in TOOLS:
            with self.subTest(slug=tool["slug"]):
                response = self.client.get(reverse("core:tool_detail", args=[tool["slug"]]))
                self.assertContains(response, escape(tool["name"]))
                self.assertContains(directory, response.wsgi_request.path)
        self.assertEqual(self.client.get("/tools/nonexistent/").status_code, 404)

    def test_pdf_to_word_is_a_real_editable_docx(self):
        response = self.post_tool("pdf-to-word", {"files": pdf_upload(("First page", "Second page"))})
        self.assertEqual(response.status_code, 200)
        self.assertIn(".docx", response["Content-Disposition"])
        document = Document(io.BytesIO(response.content))
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        self.assertIn("First page", text)
        self.assertIn("Second page", text)
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_pdf_to_text_download(self):
        response = self.post_tool("pdf-to-text")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Hello from CodeHubPH", response.content.decode("utf-8"))

    def test_merge_pdf_preserves_file_order(self):
        response = self.post_tool("merge-pdf", {"files": [pdf_upload(("First",)), pdf_upload(("Second",))]})
        self.assertEqual(response.status_code, 200)
        reader = PdfReader(io.BytesIO(response.content))
        self.assertEqual([page.extract_text() for page in reader.pages], ["First", "Second"])

    def test_extract_pages_reorders_and_excludes_unselected_pages(self):
        response = self.post_tool("split-pdf", {"files": pdf_upload(("One", "Two", "Three")), "pages": "3, 1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages], ["Three", "One"])

    def test_editor_adds_text_only_to_requested_output_page(self):
        response = self.post_tool("pdf-editor", {"files": pdf_upload(("One", "Two")), "pages": "2, 1", "rotation": "90",
            "text": "Approved (final) \\ checked", "text_page": 1, "font_size": 16, "x": 10, "y": 10, "color": "#112233"})
        self.assertEqual(response.status_code, 200, response.content[:300])
        pages = PdfReader(io.BytesIO(response.content)).pages
        self.assertIn("Approved (final) \\ checked", pages[0].extract_text())
        self.assertIn("Two", pages[0].extract_text())
        self.assertNotIn("Approved", pages[1].extract_text())
        self.assertEqual(pages[1].rotation, 90)

    def test_repeated_editor_pages_can_be_annotated_independently(self):
        response = self.post_tool("pdf-editor", {"files": pdf_upload(), "pages": "1,1", "rotation": "0", "text": "Added", "text_page": 1,
            "font_size": 16, "x": 10, "y": 10, "color": "#000000"})
        self.assertEqual(response.status_code, 200)
        pages = PdfReader(io.BytesIO(response.content)).pages
        self.assertIn("Added", pages[0].extract_text())
        self.assertNotIn("Added", pages[1].extract_text())

    def test_editor_validates_unicode_and_output_page(self):
        data = {"files": pdf_upload(), "rotation": "0", "text": "你好", "text_page": 1, "font_size": 16, "x": 10, "y": 10, "color": "#000000"}
        response = self.post_tool("pdf-editor", data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Latin", str(response.json()))
        data.update(files=pdf_upload(), text="Note", text_page=2)
        self.assertIn("output page", str(self.post_tool("pdf-editor", data).json()))

    def test_images_to_pdf_creates_one_page_per_image(self):
        uploads = []
        for color in ("red", "blue"):
            output = io.BytesIO()
            Image.new("RGBA", (20, 30), color).save(output, "PNG")
            uploads.append(SimpleUploadedFile(f"{color}.png", output.getvalue(), content_type="image/png"))
        response = self.post_tool("images-to-pdf", {"files": uploads})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(PdfReader(io.BytesIO(response.content)).pages), 2)

    def test_bad_encrypted_and_empty_text_pdfs_return_actionable_errors(self):
        for file, message in [(SimpleUploadedFile("bad.pdf", b"not pdf"), "valid PDF"), (pdf_upload(encrypted=True), "Password-protected"), (pdf_upload(("",)), "OCR")]:
            with self.subTest(message=message):
                response = self.post_tool("pdf-to-word", {"files": file})
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, str(response.json()))

    def test_complex_text_stream_is_rejected(self):
        with patch("core.tool_processing.MAX_TEXT_STREAM_BYTES", 5):
            response = self.post_tool("pdf-to-text")
        self.assertEqual(response.status_code, 400)
        self.assertIn("too complex", str(response.json()))

    def test_missing_files_and_invalid_ranges_return_errors(self):
        self.assertEqual(self.post_tool("pdf-to-word", {"files": []}).status_code, 400)
        response = self.post_tool("split-pdf", {"files": pdf_upload(), "pages": "9"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("between 1 and 1", str(response.json()))
        self.assertEqual(self.post_tool("merge-pdf").status_code, 400)

    def test_no_javascript_form_supports_downloads_and_validation(self):
        self.assertEqual(self.post_tool("pdf-to-text", ajax=False).status_code, 200)
        response = self.post_tool("split-pdf", {"files": pdf_upload(), "pages": "9"}, ajax=False)
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "between 1 and 1", status_code=400)

    def test_public_processing_preserves_csrf_protection(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("core:tool_detail", args=["pdf-to-word"]), {"files": pdf_upload()})
        self.assertEqual(response.status_code, 403)

    def test_document_processing_is_rate_limited(self):
        cache.set("public-tools:127.0.0.1", 30, 600)
        self.assertEqual(self.post_tool("pdf-to-text").status_code, 429)

    def test_browser_only_tools_do_not_accept_uploaded_inputs(self):
        self.assertEqual(self.post_tool("calculator").status_code, 405)
