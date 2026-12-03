from sqlalchemy import ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class GoogleConnection(Base):
    __tablename__ = "google_connections"
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    refresh_token_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
