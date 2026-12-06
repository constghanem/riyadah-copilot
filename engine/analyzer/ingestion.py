"""Package ingestion, document classification, duplicate detection, and oracle stripping."""

from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path
from typing import Any

import yaml

from .models import CaseMetadata, DocumentRecord, TableData
from .normalization import normalize_digits

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}

DOC_ID_TO_TYPE: dict[str, str] = {
    "D01": "business_plan",
    "D02": "feasibility_study",
    "D03": "pitch_deck",
    "D04": "financial_analysis",
    "D05": "startup_brief",
    "D06": "letter_of_intent",
    "D07": "no_objection_letter",
    "D08": "support_letter",
}

DOC_TYPE_TO_DEFAULT_ID: dict[str, str] = {v: k for k, v in DOC_ID_TO_TYPE.items()}

DOC_TYPE_LABELS: dict[str, tuple[str, str]] = {
    "business_plan": ("خطة الأعمال", "Business Plan"),
    "feasibility_study": ("دراسة الجدوى", "Feasibility Study"),
    "pitch_deck": ("عرض المستثمرين", "Pitch Deck"),
    "financial_analysis": ("التحليل المالي", "Financial Analysis"),
    "startup_brief": ("النموذج المختصر", "Startup Brief"),
    "letter_of_intent": ("خطاب النوايا", "Letter of Intent"),
    "no_objection_letter": ("خطاب عدم الممانعة", "No-objection Letter"),
    "support_letter": ("خطاب الدعم", "Support Letter"),
    "supporting_doc": ("مستند مساند", "Supporting Document"),
}

ORACLE_HEADING_RE = re.compile(r"^##\s*TEST-ORACLE\b.*$", re.MULTILINE | re.IGNORECASE)


def strip_test_oracle(markdown_text: str) -> str:
    """Strictly remove everything starting from '## TEST-ORACLE' before feeding to the engine."""
    match = ORACLE_HEADING_RE.search(markdown_text)
    if not match:
        return markdown_text
    return markdown_text[: match.start()].rstrip()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def parse_markdown_tables(doc_id: str, text: str) -> list[TableData]:
    """Extract all GitHub-flavored Markdown tables from a document section."""
    tables: list[TableData] = []
    lines = text.splitlines()
    i = 0
    table_idx = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|") and i + 1 < len(lines):
            sep = lines[i + 1].strip()
            if sep.startswith("|") and re.match(r"^\|[\s:\-|]+\|$", sep):
                headers = [c.strip() for c in line.strip("|").split("|")]
                rows: list[list[str]] = []
                i += 2
                while i < len(lines) and lines[i].strip().startswith("|"):
                    row = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    rows.append(row)
                    i += 1
                table_idx += 1
                tables.append(
                    TableData(
                        doc_id=doc_id,
                        locator=f"{doc_id}:table-{table_idx}",
                        headers=headers,
                        rows=rows,
                    )
                )
                continue
        i += 1
    return tables


def classify_document(filename: str, text: str) -> str:
    """Classify a document by filename and content keywords."""
    combined = f"{filename}\n{text[:1000]}".lower()
    patterns: list[tuple[str, list[str]]] = [
        ("support_letter", ["خطاب الدعم", "support letter", "d08", "تؤيد الحاضنة"]),
        ("no_objection_letter", ["عدم الممانعة", "no-objection", "noc", "d07"]),
        ("letter_of_intent", ["خطاب النوايا", "letter of intent", "loi", "d06"]),
        ("financial_analysis", ["التحليل المالي", "financial analysis", "financial model", "d04"]),
        ("pitch_deck", ["عرض المستثمرين", "pitch deck", "الشريحة 1", "slide 1", "d03"]),
        ("feasibility_study", ["دراسة الجدوى", "feasibility study", "d02"]),
        ("startup_brief", ["النموذج المختصر", "startup brief", "d05"]),
        ("business_plan", ["خطة الأعمال", "business plan", "d01"]),
    ]
    for doc_type, keywords in patterns:
        if any(kw in combined for kw in keywords):
            return doc_type
    return "supporting_doc"


def _detect_language(text: str) -> str:
    ar_chars = len(re.findall(r"[\u0600-\u06FF]", text))
    en_chars = len(re.findall(r"[A-Za-z]", text))
    if ar_chars > 20 and en_chars > 20:
        return "ar+en"
    if ar_chars >= en_chars:
        return "ar"
    return "en"


def _parse_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    if raw_text.startswith("---"):
        parts = raw_text.split("---", 2)
        if len(parts) == 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
                if isinstance(meta, dict):
                    return meta, parts[2].lstrip("\r\n")
            except yaml.YAMLError:
                pass
    return {}, raw_text


def ingest_synthetic_markdown(
    path: Path | str,
    *,
    override_metadata: dict[str, Any] | None = None,
) -> tuple[CaseMetadata, list[DocumentRecord]]:
    """Ingest a synthetic Markdown case bundle (e.g., 01-Madar-Workbench.md).

    Strips '## TEST-ORACLE' strictly before any parsing or engine execution.
    """
    file_path = Path(path)
    full_text = file_path.read_text(encoding="utf-8")
    safe_text = strip_test_oracle(full_text)
    fm, body = _parse_frontmatter(safe_text)

    title_match = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
    project_ar = ""
    project_en = ""
    if title_match:
        title_parts = [p.strip() for p in title_match.group(1).split("|")]
        project_ar = title_parts[0]
        project_en = title_parts[1] if len(title_parts) > 1 else title_parts[0]

    date_match = re.search(r"20\d{2}-\d{2}-\d{2}", body[:600])
    meta = CaseMetadata(
        case_id=str(fm.get("case_id", file_path.stem)),
        project_name_ar=project_ar,
        project_name_en=project_en,
        applicant_profile=str(fm.get("applicant_profile", "undetermined")),
        review_track=str(fm.get("review_track", "new_registration")),
        financial_reference_doc_id="D04",
        synthetic=bool(fm.get("synthetic", True)),
        case_date=date_match.group(0) if date_match else None,
    )
    if override_metadata:
        for k, v in override_metadata.items():
            if hasattr(meta, k) and v is not None:
                setattr(meta, k, v)

    section_re = re.compile(r"^##\s+(D0[1-8])\s*[—\-–]\s*(.+)$", re.MULTILINE)
    matches = list(section_re.finditer(body))
    docs: list[DocumentRecord] = []
    seen_hashes: dict[str, str] = {}

    for idx, m in enumerate(matches):
        doc_id = m.group(1).strip()
        title = m.group(2).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        section_text = body[start:end].strip()
        doc_type = DOC_ID_TO_TYPE.get(doc_id, "supporting_doc")

        status = "present"
        applicability = "applicable"
        responsible = "founder"
        notes: list[str] = []

        # Detect inventory-only entries (SPEC Section 3.1.3)
        if re.search(r"حالة الجرد\s*:\s*غير منطبق", section_text):
            status = "not_applicable"
            applicability = "not_applicable"
            notes.append("Marked not_applicable in case inventory.")
        elif re.search(r"حالة الجرد\s*:\s*غير مرفق", section_text):
            status = "missing"
            notes.append("Inventory stub indicates original attachment is missing.")

        if doc_id == "D08":
            if re.search(r"(الجهة المكلفة|الحاضنة)", section_text):
                responsible = "incubator"
        elif doc_id == "D07":
            responsible = "employer"
            if meta.applicant_profile == "individual_nonresident_in_ksa":
                applicability = "not_applicable"
                if status == "missing":
                    status = "not_applicable"
            elif meta.applicant_profile == "undetermined":
                applicability = "undetermined"

        content_hash = sha256_text(section_text) if status == "present" else ""
        dup_of = None
        if content_hash and content_hash in seen_hashes:
            dup_of = seen_hashes[content_hash]
        elif content_hash:
            seen_hashes[content_hash] = doc_id

        tables = parse_markdown_tables(doc_id, section_text) if status == "present" else []
        docs.append(
            DocumentRecord(
                doc_id=doc_id,
                doc_type=doc_type,
                title=title,
                filename=file_path.name,
                file_format="md",
                language=_detect_language(section_text),
                content_hash=content_hash,
                status=status,
                applicability=applicability,
                responsible_party=responsible,
                raw_text=section_text,
                tables=tables,
                notes=notes,
                duplicate_of=dup_of,
            )
        )

    return meta, docs


def _extract_pdf_bytes(data: bytes) -> tuple[str, list[str]]:
    from pypdf import PdfReader

    notes: list[str] = []
    try:
        reader = PdfReader(io.BytesIO(data))
        pages_text: list[str] = []
        unreadable_pages: list[int] = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if not txt:
                unreadable_pages.append(idx)
            else:
                pages_text.append(f"[Page {idx}]\n{txt}")
        if unreadable_pages:
            notes.append(
                f"Pages requiring OCR/visual review: {', '.join(str(p) for p in unreadable_pages)}"
            )
        return "\n\n".join(pages_text).strip(), notes
    except Exception as exc:  # noqa: BLE001
        return "", [f"PDF extraction failed: {type(exc).__name__}"]


def _extract_docx_bytes(data: bytes) -> tuple[str, list[TableData], list[str]]:
    from docx import Document

    notes: list[str] = []
    tables: list[TableData] = []
    try:
        doc = Document(io.BytesIO(data))
        parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for t_idx, tbl in enumerate(doc.tables, start=1):
            rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            if rows:
                headers = rows[0]
                body_rows = rows[1:] if len(rows) > 1 else []
                tables.append(
                    TableData(
                        doc_id="DOCX",
                        locator=f"table-{t_idx}",
                        headers=headers,
                        rows=body_rows,
                    )
                )
        return "\n".join(parts).strip(), tables, notes
    except Exception as exc:  # noqa: BLE001
        return "", [], [f"DOCX extraction failed: {type(exc).__name__}"]


def ingest_uploaded_files(
    files: list[tuple[str, bytes]],
    metadata: CaseMetadata,
) -> tuple[CaseMetadata, list[DocumentRecord]]:
    """Ingest arbitrary uploaded files (PDF, DOCX, MD, TXT) with unsupported & duplicate handling."""
    docs: list[DocumentRecord] = []
    seen_hashes: dict[str, str] = {}
    used_ids: set[str] = set()
    extra_counter = 1

    for filename, raw_bytes in files:
        ext = Path(filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            doc_id = f"UNSUP-{extra_counter:02d}"
            extra_counter += 1
            docs.append(
                DocumentRecord(
                    doc_id=doc_id,
                    doc_type="supporting_doc",
                    title=filename,
                    filename=filename,
                    file_format=ext.lstrip(".") or "unknown",
                    status="unsupported",
                    applicability="applicable",
                    notes=[
                        f"Unsupported file format '{ext or 'none'}'. Supported formats: PDF, DOCX, MD, TXT."
                    ],
                )
            )
            continue

        tables: list[TableData] = []
        notes: list[str] = []
        if ext == ".pdf":
            text, notes = _extract_pdf_bytes(raw_bytes)
        elif ext == ".docx":
            text, tables, notes = _extract_docx_bytes(raw_bytes)
        else:
            try:
                decoded = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                decoded = ""
                notes.append("Text decoding failed (expected UTF-8).")
            text = strip_test_oracle(decoded)

        # If a single .md file is actually a bundled multi-section D01-D08 case file, delegate cleanly
        if ext == ".md" and len(re.findall(r"^##\s+D0[1-8]\s*[—\-–]", text, re.MULTILINE)) >= 2:
            tmp_meta, bundled_docs = _ingest_markdown_text(filename, text, metadata)
            for bd in bundled_docs:
                if bd.content_hash and bd.content_hash in seen_hashes:
                    bd.duplicate_of = seen_hashes[bd.content_hash]
                elif bd.content_hash:
                    seen_hashes[bd.content_hash] = bd.doc_id
                docs.append(bd)
            return tmp_meta, docs

        doc_type = classify_document(filename, text)
        candidate_id = DOC_TYPE_TO_DEFAULT_ID.get(doc_type)
        if candidate_id and candidate_id not in used_ids:
            doc_id = candidate_id
        else:
            doc_id = f"S{extra_counter:02d}"
            extra_counter += 1
        used_ids.add(doc_id)

        for tbl in tables:
            tbl.doc_id = doc_id
            tbl.locator = f"{doc_id}:{tbl.locator}"
        if ext in {".md", ".txt"} and text:
            tables.extend(parse_markdown_tables(doc_id, text))

        status = "present" if text.strip() or tables else "unreadable"
        if status == "unreadable" and not notes:
            notes.append("No readable text or tables extracted; OCR or visual review required.")

        content_hash = sha256_text(normalize_digits(text)) if status == "present" else ""
        dup_of = None
        if content_hash and content_hash in seen_hashes:
            dup_of = seen_hashes[content_hash]
            notes.append(f"Duplicate content matches {dup_of}.")
        elif content_hash:
            seen_hashes[content_hash] = doc_id

        label_ar, label_en = DOC_TYPE_LABELS.get(doc_type, (filename, filename))
        docs.append(
            DocumentRecord(
                doc_id=doc_id,
                doc_type=doc_type,
                title=f"{label_ar} | {label_en}",
                filename=filename,
                file_format=ext.lstrip("."),
                language=_detect_language(text) if text else "undetermined",
                content_hash=content_hash,
                status=status,
                applicability="applicable",
                responsible_party="incubator" if doc_type == "support_letter" else "founder",
                raw_text=text,
                tables=tables,
                notes=notes,
                duplicate_of=dup_of,
            )
        )

    # Ensure standard slots D01-D08 appear in inventory (missing / not_applicable / undetermined)
    existing_types = {d.doc_type for d in docs if d.status != "unsupported"}
    for doc_id, doc_type in DOC_ID_TO_TYPE.items():
        if doc_type not in existing_types:
            applicability = "applicable"
            status = "missing"
            responsible = "founder"
            if doc_id == "D08":
                responsible = "incubator"
            elif doc_id == "D07":
                responsible = "employer"
                if metadata.applicant_profile == "individual_nonresident_in_ksa":
                    applicability = "not_applicable"
                    status = "not_applicable"
                elif metadata.applicant_profile == "undetermined":
                    applicability = "undetermined"
                    status = "undetermined"
            label_ar, label_en = DOC_TYPE_LABELS[doc_type]
            docs.append(
                DocumentRecord(
                    doc_id=doc_id,
                    doc_type=doc_type,
                    title=f"{label_ar} | {label_en}",
                    filename="(not attached)",
                    file_format="none",
                    status=status,
                    applicability=applicability,
                    responsible_party=responsible,
                )
            )

    docs.sort(key=lambda d: (0 if d.doc_id.startswith("D0") else 1, d.doc_id))
    return metadata, docs


def _ingest_markdown_text(
    filename: str,
    safe_text: str,
    metadata: CaseMetadata,
) -> tuple[CaseMetadata, list[DocumentRecord]]:
    """Helper to parse an uploaded bundled markdown string."""
    fm, body = _parse_frontmatter(safe_text)
    if not metadata.project_name_ar:
        title_match = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
        if title_match:
            parts = [p.strip() for p in title_match.group(1).split("|")]
            metadata.project_name_ar = parts[0]
            metadata.project_name_en = parts[1] if len(parts) > 1 else parts[0]
    if metadata.applicant_profile == "undetermined" and "applicant_profile" in fm:
        metadata.applicant_profile = str(fm["applicant_profile"])
    if "case_id" in fm and metadata.case_id == "CASE-001":
        metadata.case_id = str(fm["case_id"])
    if "synthetic" in fm:
        metadata.synthetic = bool(fm["synthetic"])

    tmp_path = Path(filename)
    # Reuse section parsing logic directly
    section_re = re.compile(r"^##\s+(D0[1-8])\s*[—\-–]\s*(.+)$", re.MULTILINE)
    matches = list(section_re.finditer(body))
    docs: list[DocumentRecord] = []
    for idx, m in enumerate(matches):
        doc_id = m.group(1).strip()
        title = m.group(2).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        section_text = body[start:end].strip()
        doc_type = DOC_ID_TO_TYPE.get(doc_id, "supporting_doc")

        status = "present"
        applicability = "applicable"
        responsible = "founder"
        if re.search(r"حالة الجرد\s*:\s*غير منطبق", section_text):
            status = "not_applicable"
            applicability = "not_applicable"
        elif re.search(r"حالة الجرد\s*:\s*غير مرفق", section_text):
            status = "missing"
        if doc_id == "D08" and re.search(r"(الجهة المكلفة|الحاضنة)", section_text):
            responsible = "incubator"
        elif doc_id == "D07":
            responsible = "employer"
            if metadata.applicant_profile == "individual_nonresident_in_ksa":
                applicability = "not_applicable"
                if status == "missing":
                    status = "not_applicable"
            elif metadata.applicant_profile == "undetermined":
                applicability = "undetermined"

        docs.append(
            DocumentRecord(
                doc_id=doc_id,
                doc_type=doc_type,
                title=title,
                filename=tmp_path.name,
                file_format="md",
                language=_detect_language(section_text),
                content_hash=sha256_text(section_text) if status == "present" else "",
                status=status,
                applicability=applicability,
                responsible_party=responsible,
                raw_text=section_text,
                tables=parse_markdown_tables(doc_id, section_text) if status == "present" else [],
            )
        )
    return metadata, docs
