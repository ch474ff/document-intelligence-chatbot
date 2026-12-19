
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.routers.users import router as users_router
from app.database import get_db
from app.routers.documents import router as documents_router

app = FastAPI(
    title="Document Intelligence API",
    description="Backend for the Document Intelligence Chatbot",
    version="0.1.0"
)

# Allow requests from our React frontend.
origins = [
    "http://localhost:5173"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users_router)
app.include_router(documents_router)

@app.get("/")
async def root():
    return {
        "message": "Document Intelligence API is running"
    }


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "service": "document-intelligence-backend"
    }

@app.get("/api/db-health")
def database_health(db: Session = Depends(get_db)):
    result = db.execute(text("SELECT 1")).scalar_one()

    return {
        "status": "connected",
        "database": "document_intelligence",
        "test_result": result
    }
