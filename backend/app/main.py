from fastapi import FastAPI
from sqlalchemy import text

from .data.database import Db
from .domain import accounts, decks, synergy
from .domain.syntax_search import router as search_router

app = FastAPI(title="Urza's Workshop", version="0.1.0")
app.include_router(search_router)
app.include_router(accounts.router)
app.include_router(decks.router)
app.include_router(synergy.router)


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/health")
def health(db: Db):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
