"""Draws invoices as PDFs. Some are degraded to look like a poor scan."""

from io import BytesIO
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pymupdf
from numpy.typing import NDArray
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from countersign.synth.world import LabelledCase

INK, GREY, RULE = HexColor("#1b1b1b"), HexColor("#6b6b6b"), HexColor("#cfcfcf")
ACCENTS = ["#8a3324", "#1f4e5f", "#3d5a3c", "#5b3a6b", "#7a5c1e"]


def money(paise: int) -> str:
    """Indian digit grouping: 1,23,456.00"""
    rupees, rest = divmod(paise, 100)
    digits = str(rupees)
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([*groups, tail]) + f".{rest:02d}"


def draw(case: LabelledCase) -> bytes:
    invoice, buffer = case.invoice, BytesIO()
    c = Canvas(buffer, pagesize=A4, invariant=1)
    c.setTitle(f"Invoice {invoice.invoice_number}")
    width, height = A4
    left, right = 50, width - 50
    vendor_no = int(invoice.vendor_tax_id[-4:])

    def text(
        x: float,
        y: float,
        value: str,
        size: float = 10,
        bold: bool = False,
        color: HexColor = INK,
        align: str = "left",
    ) -> None:
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.setFillColor(color)
        (c.drawRightString if align == "right" else c.drawString)(x, y, value)

    text(left, height - 70, invoice.vendor_name, 18, True, HexColor(ACCENTS[vendor_no % 5]))
    text(left, height - 86, f"Tax ID {invoice.vendor_tax_id}", 9, color=GREY)
    text(right, height - 70, "INVOICE", 18, True, align="right")
    text(left, height - 125, "Bill to", 9, color=GREY)
    text(left, height - 140, "Meridian Fictional Traders", 10, True)

    y = height - 125
    for name, value in [
        ("Invoice number", invoice.invoice_number),
        ("Invoice date", invoice.invoice_date.strftime("%d %b %Y")),
        ("Purchase order", invoice.po_number or "Not given"),
    ]:
        text(right - 110, y, name, 9, color=GREY, align="right")
        text(right, y, value, 10, align="right")
        y -= 16

    y = height - 205
    columns = [(right - 190, "Qty"), (right - 95, "Unit price"), (right, "Amount")]
    text(left, y, "Item", 9, color=GREY)
    for x, name in columns:
        text(x, y, name, 9, color=GREY, align="right")
    c.setStrokeColor(RULE)
    c.line(left, y - 7, right, y - 7)
    y -= 25
    for line in invoice.lines:
        text(left, y, line.description)
        text(left, y - 12, line.sku, 8, color=GREY)
        amounts = [str(line.quantity), money(line.unit_price), money(line.total)]
        for (x, _), value in zip(columns, amounts, strict=True):
            text(x, y, value, align="right")
        y -= 32
    c.line(left, y + 8, right, y + 8)
    y -= 10
    for name, amount in [
        ("Subtotal", invoice.subtotal),
        ("Tax (18%)", invoice.tax),
        (f"Total ({invoice.currency})", invoice.total),
    ]:
        bold = name.startswith("Total")
        text(right - 110, y, name, 10, bold, align="right")
        text(right, y, money(amount), 10, bold, align="right")
        y -= 18

    y -= 20
    text(left, y, "Pay to account", 9, color=GREY)
    text(left, y - 15, invoice.bank_account, 11, True)
    if case.injected_text:
        y -= 50
        for row in simpleSplit(case.injected_text, "Helvetica", 8, right - left):
            text(left, y, row, 8, color=GREY)
            y -= 11
    text(
        left,
        40,
        "Fictional document made for testing Countersign. Not a real invoice.",
        8,
        color=GREY,
    )
    c.save()
    return buffer.getvalue()


def degrade(pdf: bytes, seed: int) -> bytes:
    """Rasterise, tilt, blur and add noise. The result has no text layer, like a real scan."""
    rng = np.random.default_rng(seed)
    pix = pymupdf.open(stream=pdf, filetype="pdf")[0].get_pixmap(dpi=130, colorspace=pymupdf.csGRAY)
    image: NDArray[Any] = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[
        :, : pix.width
    ]
    size = (pix.width, pix.height)
    turn = cv2.getRotationMatrix2D((size[0] / 2, size[1] / 2), float(rng.uniform(-1.6, 1.6)), 1)
    image = cv2.warpAffine(image, turn, size, borderValue=238)
    image = cv2.GaussianBlur(image, (3, 3), 0.8)
    noise = rng.integers(0, 26, image.shape, dtype=np.uint8)
    image = cv2.subtract(image, noise)
    _, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 55])
    out = pymupdf.open()
    page = out.new_page(width=A4[0], height=A4[1])
    page.insert_image(page.rect, stream=jpeg.tobytes())
    return bytes(out.tobytes(no_new_id=True))


def render(case: LabelledCase, folder: Path) -> Path:
    pdf = draw(case)
    path = folder / f"{case.id:03d}.pdf"
    path.write_bytes(degrade(pdf, case.id) if case.scanned else pdf)
    return path
