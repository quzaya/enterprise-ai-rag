from fastapi import FastAPI

app = FastAPI(
    title="Enterprise AI RAG",
    description="Enterprise AI Knowledge Base System",
    version="0.1.0"
)


@app.get("/")
def root():
    return {
        "message": "Welcome to Enterprise AI RAG!",
        "status": "running"
    }