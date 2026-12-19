
from pathlib import Path
from uuid import uuid4
import logging

from app.services.document_processor import process_document
from app.schemas import DocumentProcessResponse

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile
)
from app.models import DocumentChunk
from app.schemas import DocumentChunkingResponse
from app.services.chunking import (
    split_documents,
    CHUNK_SIZE,
    CHUNK_OVERLAP
)

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Document
from app.schemas import DocumentResponse

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/api",
    tags=["Documents"]
)

# Project root directory.
PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Local document storage.
UPLOAD_DIR = PROJECT_ROOT / "storage" / "uploads"

# Accepted file extensions.
ALLOWED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".txt"
}

# Maximum upload size: 10 MB.
MAX_FILE_SIZE = 10 * 1024 * 1024

CHUNK_SIZE = 1024 * 1024



@router.post(
    "/users/{user_id}/documents",
    response_model=DocumentResponse,
    status_code=201
)
def upload_document(
    user_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    # 1. Verify that the user exists.
    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    # 2. Extract and validate the original filename.
    original_filename = Path(file.filename or "").name

    extension = Path(original_filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX and TXT files are allowed"
        )

    # 3. Create the storage directory.
    UPLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # 4. Generate a unique filename.
    stored_filename = f"{uuid4().hex}{extension}"

    destination = UPLOAD_DIR / stored_filename

    file_size = 0

    try:
        # 5. Save the uploaded file in chunks.
        with destination.open("wb") as buffer:

            while True:
                chunk = file.file.read(CHUNK_SIZE)

                if not chunk:
                    break

                file_size += len(chunk)

                if file_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="File size exceeds 10 MB"
                    )

                buffer.write(chunk)

        # 6. Reject empty files.
        if file_size == 0:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty"
            )

        # 7. Store file information in PostgreSQL.
        document = Document(
            user_id=user_id,
            filename=original_filename,
            file_path=(
                Path("storage")
                / "uploads"
                / stored_filename
            ).as_posix(),
            content_type=(
                file.content_type or "application/octet-stream"
            ),
            file_size=file_size,
            status="uploaded"
        )

        db.add(document)
        db.commit()
        db.refresh(document)

        return document

    except HTTPException:
        destination.unlink(missing_ok=True)
        raise

    except Exception as exc:
        db.rollback()
        destination.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="Could not save uploaded document"
        ) from exc


@router.get(
    "/users/{user_id}/documents",
    response_model=list[DocumentResponse]
)
def get_user_documents(
    user_id: int,
    db: Session = Depends(get_db)
):
    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    documents = db.scalars(
        select(Document)
        .where(Document.user_id == user_id)
        .order_by(Document.created_at.desc())
    ).all()

    return documents


@router.get(
    "/users/{user_id}/documents/{document_id}",
    response_model=DocumentResponse
)
def get_document(
    user_id: int,
    document_id: int,
    db: Session = Depends(get_db)
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id
        )
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    return document


@router.delete(
    "/users/{user_id}/documents/{document_id}"
)
def delete_document(
    user_id: int,
    document_id: int,
    db: Session = Depends(get_db)
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id
        )
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    # Locate the stored file using its generated filename.
    stored_path = UPLOAD_DIR / Path(
        document.file_path
    ).name

    try:
        if stored_path.exists():
            stored_path.unlink()

        db.delete(document)
        db.commit()

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Could not delete document"
        ) from exc

    return {
        "message": "Document deleted successfully",
        "document_id": document_id
    }


@router.post(
    "/users/{user_id}/documents/{document_id}/process",
    response_model=DocumentProcessResponse
)
def process_uploaded_document(
    user_id: int,
    document_id: int,
    db: Session = Depends(get_db)
):
    # 1. Find the document and verify ownership.
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id
        )
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    # 2. Resolve the original file path.
    stored_path = (
        PROJECT_ROOT / document.file_path
    ).resolve()

    # Prevent paths from escaping the project directory.
    if not stored_path.is_relative_to(PROJECT_ROOT.resolve()):
        raise HTTPException(
            status_code=400,
            detail="Invalid document storage path"
        )

    if not stored_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Stored document file not found"
        )

    # 3. Update processing status.
    document.status = "processing"
    db.commit()

    try:
        # 4. Extract text using our document processor.
        extracted_documents = process_document(
            file_path=stored_path,
            filename=document.filename,
            document_id=document.id
        )

        # 5. Combine extracted text for initial storage.
        extracted_text = "\n\n".join(
            item.page_content
            for item in extracted_documents
        )

        # 6. Save extracted text in PostgreSQL.
        document.extracted_text = extracted_text
        document.status = "processed"

        db.commit()
        db.refresh(document)

        return {
            "id": document.id,
            "filename": document.filename,
            "status": document.status,
            "segments_extracted": len(extracted_documents),
            "character_count": len(extracted_text),
            "preview": extracted_text[:1000]
        }

    except ValueError as exc:
        db.rollback()

        current_document = db.get(Document, document_id)

        if current_document:
            current_document.status = "failed"
            db.commit()

        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )

    except Exception as exc:
        logger.exception(
            "Document processing failed: %s",
            document_id
        )

        db.rollback()

        current_document = db.get(Document, document_id)

        if current_document:
            current_document.status = "failed"
            db.commit()

        raise HTTPException(
            status_code=500,
            detail="Document processing failed."
        ) from exc


@router.post(
    "/users/{user_id}/documents/{document_id}/chunk",
    response_model=DocumentChunkingResponse
)
def chunk_uploaded_document(
    user_id: int,
    document_id: int,
    db: Session = Depends(get_db)
):
    # 1. Verify document ownership.
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id
        )
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    if document.status != "processed":
        raise HTTPException(
            status_code=409,
            detail="Document must be processed first"
        )

    # 2. Locate the original file.
    stored_path = (
        PROJECT_ROOT / document.file_path
    ).resolve()

    if not stored_path.is_relative_to(PROJECT_ROOT.resolve()):
        raise HTTPException(
            status_code=400,
            detail="Invalid document storage path"
        )

    if not stored_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Stored document file not found"
        )

    try:
        # 3. Re-extract documents from the original file.
        # This preserves PDF page-level metadata.
        source_documents = process_document(
            file_path=stored_path,
            filename=document.filename,
            document_id=document.id
        )

        # 4. Split into smaller documents.
        chunks = split_documents(source_documents)

        if not chunks:
            raise ValueError("No chunks generated")

        # 5. Remove previously generated chunks.
        document.chunks.clear()
        db.flush()

        # 6. Save the new chunks.
        previews = []

        for index, chunk in enumerate(chunks):

            chunk_record = DocumentChunk(
                document_id=document.id,
                chunk_index=index,
                content=chunk.page_content,
                chunk_metadata=dict(chunk.metadata)
            )

            db.add(chunk_record)

            if index < 5:
                previews.append({
                    "chunk_index": index,
                    "page": chunk.metadata.get("page"),
                    "character_count": len(chunk.page_content),
                    "preview": chunk.page_content[:200]
                })

        # 7. Commit everything.
        db.commit()

        return {
            "document_id": document.id,
            "filename": document.filename,
            "chunks_created": len(chunks),
            "chunk_size": CHUNK_SIZE,
            "chunk_overlap": CHUNK_OVERLAP,
            "previews": previews
        }

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Document chunking failed"
        ) from exc
