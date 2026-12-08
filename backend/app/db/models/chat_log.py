from dataclasses import dataclass

from sqlmodel import Field

from db.models.base import DBBaseModel


@dataclass
class ChatLog(DBBaseModel, table=True):
    """One question/answer turn. run_id is the id the client keeps for feedback."""
    __tablename__ = "chat_log"
    run_id: str = Field(primary_key=True, max_length=40)
    shop_id: str = Field(default="default", index=True, max_length=40)
    thread_key: str = Field(index=True, max_length=100, description="'<customer_id>:<client thread id>'")
    customer_id: int = Field(index=True)
    customer_name: str = Field(default="", max_length=100)
    agent_id: str = Field(default="", max_length=50)
    model: str = Field(default="", max_length=100)
    question: str = Field(default="", max_length=4000)
    answer: str = Field(default="", max_length=20000)
    tools: str = Field(default="", max_length=300, description="comma-separated tool names used")
    latency_ms: int = Field(default=0)
    feedback: int = Field(default=0, description="1 = thumbs up, -1 = thumbs down, 0 = none")
    feedback_note: str = Field(default="", max_length=500)
    error: str = Field(default="", max_length=500)
    miss: int = Field(default=0, description="1 = a search found nothing (knowledge gap)")
    resolved: int = Field(default=0, description="1 = admin handled or dismissed it")
