"""python -m app"""

import multiprocessing

import uvicorn

from .config import load_settings
from .main import create_app

if __name__ == "__main__":
    multiprocessing.freeze_support()
    settings = load_settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")
