from fastapi import APIRouter

from app.rag.embeddings import is_embedding_model_ready

router = APIRouter()


@router.get("/")
def health():
    return {
        "status": "ok",
        "embedding_model_ready": is_embedding_model_ready(),
    }
