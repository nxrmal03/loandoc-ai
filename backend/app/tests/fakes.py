"""Offline stand-ins for the AI models, and builders for sample files."""
import hashlib
import io
import math
import re

import docx
from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage


class WordEmbeddings(Embeddings):
    """Texts that share words get similar vectors, so retrieval behaves sensibly."""

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * 512
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 512] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]


class FakeAI:
    """Records each call. Set `reply` to a string or a function of the messages."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.calls: list[tuple[str, list]] = []
        self.reply = "A mocked answer."
        self.broken_models: set[str] = set()

    def model(self, name: str) -> "FakeChatModel":
        return FakeChatModel(self, name)


class FakeChatModel:
    def __init__(self, ai: FakeAI, name: str) -> None:
        self._ai = ai
        self._name = name

    def invoke(self, messages: list) -> AIMessage:
        self._ai.calls.append((self._name, messages))
        if self._name in self._ai.broken_models:
            raise RuntimeError(f"{self._name} is down")
        reply = self._ai.reply
        text = reply(messages) if callable(reply) else reply
        # Some models answer with a list of blocks rather than a plain string.
        return AIMessage(content=[{"type": "text", "text": text}])


class WithImage(str):
    """Page text for make_pdf, on a page that also has an image."""


def make_pdf(*pages: str | None) -> bytes:
    """A PDF with one page per argument. None makes an image-only (scanned) page."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(612, 792)
        stream = DecodedStreamObject()
        resources, drawing = {}, ""
        if text is None or isinstance(text, WithImage):
            image = DecodedStreamObject()
            image.set_data(b"\x00")
            image.update({
                NameObject("/Type"): NameObject("/XObject"),
                NameObject("/Subtype"): NameObject("/Image"),
                NameObject("/Width"): NumberObject(1),
                NameObject("/Height"): NumberObject(1),
                NameObject("/ColorSpace"): NameObject("/DeviceGray"),
                NameObject("/BitsPerComponent"): NumberObject(8),
            })
            resources["/XObject"] = {"/Im1": writer._add_object(image)}
            drawing = "q 612 0 0 792 0 0 cm /Im1 Do Q "
        if text is not None:
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            resources["/Font"] = {"/F1": writer._add_object(font)}
            drawing += f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET"
        stream.set_data(drawing.encode())
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject(kind): DictionaryObject({NameObject(k): v for k, v in items.items()})
            for kind, items in resources.items()
        })
        page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def make_scan(*lines: str) -> bytes:
    """A one-page PDF that is only a picture of the lines. '|' separates table cells."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("L", (1240, 1754), 255)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=32)
    for row, line in enumerate(lines):
        for column, cell in enumerate(line.split("|")):
            draw.text((100 + 500 * column, 150 + 70 * row), cell.strip(), font=font, fill=0)
    buffer = io.BytesIO()
    image.save(buffer, "PDF", resolution=150)
    return buffer.getvalue()


def make_docx(paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    document = docx.Document()
    for text in paragraphs:
        document.add_paragraph(text)
    if table:
        grid = document.add_table(len(table), len(table[0]))
        for r, row in enumerate(table):
            for c, value in enumerate(row):
                grid.cell(r, c).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
