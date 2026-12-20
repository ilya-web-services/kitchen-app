"""ASGI entrypoint for running Kitchen App with Uvicorn."""

from kitchen.app import create_app

app = create_app()
