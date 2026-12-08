"""Turn an uploaded document into plain text/markdown for the knowledge base (stdlib + pypdf, no new dependency)."""
import io, re, zipfile
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_BYTES = 5 * 1024 * 1024
EXTS = (".md", ".txt", ".docx", ".pdf")


def _docx(data: bytes) -> str:
    """Headings -> '#', list items -> '-', tables -> one 'a | b | c' line per row (price lists survive)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > 50 * 1024 * 1024:  # zip-bomb guard
            raise ValueError("docx too large when unpacked")
        root = ET.fromstring(z.read("word/document.xml"))

    def text(p):
        return "".join(t.text or "" for t in p.iter(f"{W}t")).strip()

    out = []
    for el in root.find(f"{W}body"):
        if el.tag == f"{W}p":
            t = text(el)
            style = el.find(f"{W}pPr/{W}pStyle")
            st = style.get(f"{W}val", "") if style is not None else ""
            m = re.match(r"(?i)heading\s*(\d)|tiêu đề\s*(\d)", st)
            if t and m:
                out.append("#" * min(int(m.group(1) or m.group(2)), 4) + " " + t)
            elif t and el.find(f"{W}pPr/{W}numPr") is not None:
                out.append("- " + t)
            elif t:
                out.append(t)
        elif el.tag == f"{W}tbl":
            for tr in el.iter(f"{W}tr"):
                out.append(" | ".join(text(tc) for tc in tr.findall(f"{W}tc")))
        out.append("")
    return "\n".join(out)


def to_text(filename: str, data: bytes) -> str:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in EXTS:
        raise ValueError(f"Chỉ nhận file {', '.join(EXTS)}")
    if len(data) > MAX_BYTES:
        raise ValueError("File quá lớn (tối đa 5 MB)")
    try:
        if ext == ".docx":
            text = _docx(data)
        elif ext == ".pdf":
            from pypdf import PdfReader
            text = "\n\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
        else:
            text = data.decode("utf-8-sig", errors="replace")
    except Exception as e:
        raise ValueError(f"Không đọc được file: {e}")
    if not text.strip():
        raise ValueError("File không có chữ để đọc (PDF dạng ảnh scan chưa hỗ trợ)")
    return text
