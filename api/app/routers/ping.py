from fastapi import APIRouter

router = APIRouter()


@router.get("/ping")
async def ping() -> dict[str, bool]:
    """Smoke endpoint that also proves router auto-discovery works."""
    return {"pong": True}
