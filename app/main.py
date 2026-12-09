from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.api.routes import router as api_router
from app.ingest.index import get_index


@asynccontextmanager
async def lifespan(app: FastAPI):
    index = get_index()
    if not index.is_ready():
        index.build_from_docs()
    yield


app = FastAPI(title="Secure Knowledge Assistant", version="1.0.0", lifespan=lifespan)
app.include_router(api_router)


@app.get("/health")
def health():
    index = get_index()
    count = index.chunk_count if hasattr(index, "chunk_count") else index._collection.count()
    return JSONResponse({"status": "ok", "indexed_chunks": count})