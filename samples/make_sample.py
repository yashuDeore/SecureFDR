"""Write sample-fdr-receipt.pdf, a fictional receipt for trying the upload."""
from pathlib import Path

ROWS = [("Bank name", "Example Bank of India"), ("Branch", "Shivajinagar"), ("Receipt number", "SAMPLE/2026/001"),
        ("Deposit amount", "Rs. 5,00,000"), ("Issue date", "01-12-2026"), ("Maturity date", "01-12-2027"),
        ("Interest rate", "6.75 % a year"), ("Deposited by", "Demo Institute of Technology, Pune")]


def text(x, y, size, value, font="F1"):
    value = value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /{font} {size} Tf {x} {y} Td ({value}) Tj ET"


ops = ["1 w 50 380 495 400 re S", text(75, 735, 20, "Fixed Deposit Receipt", "F2"),
       text(75, 712, 11, "SAMPLE - NOT A REAL BANK DOCUMENT", "F2"), "75 698 m 520 698 l S"]
for i, (name, value) in enumerate(ROWS):
    ops += [text(75, 668 - i * 30, 12, name), text(230, 668 - i * 30, 12, value, "F2")]
ops.append(text(75, 405, 9, "Fictional data for testing the SecureFDR portfolio project."))
stream = "\n".join(ops).encode()
objects = [
    b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
    b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>",
    b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"]
out, offsets = b"%PDF-1.4\n", []
for n, body in enumerate(objects, 1):
    offsets.append(len(out))
    out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
xref = len(out)
out += b"xref\n0 7\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
out += b"trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
Path(__file__).with_name("sample-fdr-receipt.pdf").write_bytes(out)
