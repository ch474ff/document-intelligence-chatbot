from pathlib import Path

from langchain_core.documents import Document
from pypdf import PdfReader

from docx import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph


def extract_pdf(
    file_path: Path,
    filename: str,
    document_id: int
) -> list[Document]:

    reader = PdfReader(str(file_path))

    if reader.is_encrypted:
        raise ValueError(
            "Password-protected PDFs are not supported yet."
        )

    documents = []

    for page_number, page in enumerate(reader.pages, start=1):

        text = page.extract_text() or ""
        text = text.strip()

        if not text:
            continue

        doc = Document(
            page_content=text,
            metadata={
                "source": filename,
                "document_id": document_id,
                "page": page_number,
                "file_type": "pdf"
            }
        )

        documents.append(doc)

    return documents


def extract_docx(
    file_path: Path,
    filename: str,
    document_id: int
) -> list[Document]:

    word_doc = WordDocument(str(file_path))

    content_parts = []

    # Process paragraphs and tables in document order.
    for block in word_doc.iter_inner_content():

        if isinstance(block, Paragraph):
            text = block.text.strip()

            if text:
                content_parts.append(text)

        elif isinstance(block, Table):

            for row in block.rows:
                cells = [
                    cell.text.strip().replace("\n", " ")
                    for cell in row.cells
                ]

                row_text = " | ".join(cells)

                if row_text.strip(" |"):
                    content_parts.append(row_text)

    extracted_text = "\n\n".join(content_parts).strip()

    if not extracted_text:
        return []

    return [
        Document(
            page_content=extracted_text,
            metadata={
                "source": filename,
                "document_id": document_id,
                "file_type": "docx"
            }
        )
    ]


def extract_txt(
    file_path: Path,
    filename: str,
    document_id: int
) -> list[Document]:

    try:
        extracted_text = file_path.read_text(
            encoding="utf-8-sig"
        ).strip()

    except UnicodeDecodeError as exc:
        raise ValueError(
            "TXT files must use UTF-8 encoding."
        ) from exc

    if not extracted_text:
        return []

    return [
        Document(
            page_content=extracted_text,
            metadata={
                "source": filename,
                "document_id": document_id,
                "file_type": "txt"
            }
        )
    ]


def process_document(
    file_path: Path,
    filename: str,
    document_id: int
) -> list[Document]:

    extension = file_path.suffix.lower()

    if not file_path.exists():
        raise FileNotFoundError("Document file not found.")

    if extension == ".pdf":
        documents = extract_pdf(
            file_path,
            filename,
            document_id
        )

    elif extension == ".docx":
        documents = extract_docx(
            file_path,
            filename,
            document_id
        )

    elif extension == ".txt":
        documents = extract_txt(
            file_path,
            filename,
            document_id
        )

    else:
        raise ValueError(
            f"Unsupported file type: {extension}"
        )

    if not documents:
        raise ValueError(
            "No extractable text found. "
            "The document may be empty or scanned."
        )

    return documents
