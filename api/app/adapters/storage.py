import asyncio
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class Storage(Protocol):
    async def save(self, key: str, data: bytes, *, private: bool = False) -> None: ...
    async def read(self, key: str, *, private: bool = False) -> bytes: ...
    async def delete(self, key: str, *, private: bool = False) -> None: ...
    def public_url(self, key: str) -> str: ...


class LocalStorage:
    """Files on local disk. Public ones are served at /media; private ones only via an admin API."""

    def __init__(self, root: str) -> None:
        self.public_dir = Path(root).resolve() / "public"
        self.private_dir = Path(root).resolve() / "private"
        self.public_dir.mkdir(parents=True, exist_ok=True)
        self.private_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str, private: bool) -> Path:
        base = self.private_dir if private else self.public_dir
        path = (base / key).resolve()
        if not path.is_relative_to(base):  # blocks ../ and absolute keys
            raise ValueError("Invalid storage key.")
        return path

    async def save(self, key: str, data: bytes, *, private: bool = False) -> None:
        path = self._path(key, private)

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await asyncio.to_thread(write)

    async def read(self, key: str, *, private: bool = False) -> bytes:
        return await asyncio.to_thread(self._path(key, private).read_bytes)

    async def delete(self, key: str, *, private: bool = False) -> None:
        await asyncio.to_thread(self._path(key, private).unlink, True)

    def public_url(self, key: str) -> str:
        return f"/media/{key}"


@lru_cache
def get_storage() -> LocalStorage:
    return LocalStorage(get_settings().uploads_dir)
