from pathlib import Path
from contextlib import asynccontextmanager

from loguru import logger
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.services import storage
from app.core.config import settings
from app.api.v1.router import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    storage.init_db()  # creates sqlite.db on first start
    logger.info(f'{settings.APP_NAME} started (db: {settings.DB_PATH})')
    yield
    logger.info(f'{settings.APP_NAME} shutting down')


app = FastAPI(
    title=settings.APP_NAME,
    description='Researches sales leads on the web and generates AI-powered sales briefs.',
    version='1.0.0',
    lifespan=lifespan,
)

app.include_router(router, prefix='/api/v1')


@app.get('/health', tags=['Health'])
async def health_check():
    return {'status': 'healthy', 'service': 'sales_intelligence_automator'}


# Web UI. Keep this LAST: a mount at '/' matches everything registered after it.
app.mount('/', StaticFiles(directory=Path(__file__).parent / 'static', html=True), name='ui')
