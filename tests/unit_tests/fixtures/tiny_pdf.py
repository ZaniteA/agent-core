# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""A one-page PDF with a line of text, built by hand so tests need no PDF writer."""

from __future__ import annotations

import io


def tiny_pdf(text: str) -> bytes:
    """A valid one-page PDF showing ``text`` in Helvetica; pdfplumber extracts it back."""
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()


# Damage that makes pdfplumber raise while it reads the page, each with another error type:
# IndexError, pdfplumber's MalformedPDFException and TypeError.
PDF_DAMAGE = {
    "short_media_box": (b"/MediaBox [0 0 300 144]", b"/MediaBox [0 0 300]"),
    "text_media_box": (b"/MediaBox [0 0 300 144]", b"/MediaBox [(a) (b) (c) (d)]"),
    "text_rotate": (b"/Type /Page /Parent", b"/Type /Page /Rotate (x) /Parent"),
}


def damaged_pdf(text: str, damage: str = "text_rotate") -> bytes:
    """``tiny_pdf(text)`` with one damage from ``PDF_DAMAGE``."""
    old, new = PDF_DAMAGE[damage]
    return tiny_pdf(text).replace(old, new)
