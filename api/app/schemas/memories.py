import uuid
from datetime import datetime

from pydantic import BaseModel


class MemoryOut(BaseModel):
    id: uuid.UUID
    photo_url: str
    caption: str
    author_first_name: str
    author_photo_url: str | None
    created_at: datetime
    mine: bool = False  # the person asking posted it (so they can remove it)
