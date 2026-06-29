from app.models.database import get_db
from app.schemas.chat import ChatMessage


async def save_message(
    role: str,
    content: str,
    intent: str | None = None,
    platform: str | None = None,
    url: str | None = None,
    status: str | None = None,
) -> int:
    db = await get_db()
    cursor = await db.execute(
        """INSERT INTO chat_messages (role, content, intent, platform, url, status)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (role, content, intent, platform, url, status),
    )
    await db.commit()
    return cursor.lastrowid or 0


async def get_history(limit: int = 50) -> list[ChatMessage]:
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM chat_messages ORDER BY id DESC LIMIT ?", (limit,)
    )
    rows = await cursor.fetchall()
    return [
        ChatMessage(
            id=row["id"],
            role=row["role"],
            content=row["content"],
            intent=row["intent"],
            platform=row["platform"],
            url=row["url"],
            status=row["status"],
            created_at=row["created_at"],
        )
        for row in reversed(rows)
    ]
