"""Reads scanned PDF pages on this machine.

    python -I ocr.py file.pdf 1 4 5

Prints a JSON object of page number to text. This runs as its own process, so that
the memory it needs (about 400 MB) is given back when it ends.
"""
import json
import sys

RENDER_DPI = 150
MAX_SIDE = 2000  # pixels
MAX_IMAGE_PIXELS = 60_000_000  # an A4 page at 600 dpi has 35 million
TOO_LARGE_EXIT = 3


def to_lines(boxes, texts) -> str:
    """Join text on the same height into one line, with ' | ' between table cells."""
    items = []
    for box, text in zip(boxes, texts):
        ys = [point[1] for point in box]
        xs = [point[0] for point in box]
        items.append((min(ys), max(ys), min(xs), max(xs), text.strip()))
    items.sort(key=lambda item: item[0] + item[1])

    rows: list[list[tuple]] = []
    for item in items:
        if rows:
            top, bottom = rows[-1][0][:2]
            middle = (item[0] + item[1]) / 2
            if top < middle < bottom and abs(middle - (top + bottom) / 2) < (bottom - top) / 2:
                rows[-1].append(item)
                continue
        rows.append([item])

    lines = []
    for row in rows:
        row.sort(key=lambda item: item[2])
        line = row[0][4]
        for left, right in zip(row, row[1:]):
            gap = right[2] - left[3]
            line += (" | " if gap > (left[1] - left[0]) else " ") + right[4]
        lines.append(line)
    return "\n".join(lines)


def main(path: str, page_nums: list[int]) -> None:
    import pypdfium2
    import pypdfium2.raw as pdfium
    from rapidocr import RapidOCR

    engine = RapidOCR(params={
        "Global.log_level": "critical",
        "Global.use_cls": False,
        "Global.max_side_len": 1600,
        "Det.limit_type": "max",
        "Det.limit_side_len": 1280,
        "Rec.rec_batch_num": 1,
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
    })
    document = pypdfium2.PdfDocument(path)
    result = {}
    for num in page_nums:
        page = document[num - 1]
        for image in page.get_objects(filter=[pdfium.FPDF_PAGEOBJ_IMAGE]):
            width, height = image.get_px_size()
            if width * height > MAX_IMAGE_PIXELS:
                print(num)
                sys.exit(TOO_LARGE_EXIT)
        scale = min(RENDER_DPI / 72, MAX_SIDE / max(page.get_size()))
        found = engine(page.render(scale=scale).to_numpy())
        result[num] = to_lines(found.boxes, found.txts) if found.txts else ""
        page.close()
    print(json.dumps(result))


if __name__ == "__main__":
    main(sys.argv[1], [int(num) for num in sys.argv[2:]])
