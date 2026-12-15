import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.errors import register_error_handlers
from app.db.session import SessionLocal
from app.routers import admin, auth, bookings, events, users, venues
from app.seed import seed_admin

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    with SessionLocal() as db:
        seed_admin(db)
    yield


app = FastAPI(title="Ticketing Platform", version="0.2.0", lifespan=lifespan)
register_error_handlers(app)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(venues.router)
app.include_router(events.router)
app.include_router(bookings.router)
app.include_router(admin.router)


@app.get("/health", tags=["ops"])
def health():
    return {"status": "ok"}
