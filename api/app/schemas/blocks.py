from pydantic import BaseModel


class BlockedPerson(BaseModel):
    username: str
    first_name: str
    photo_url: str | None
