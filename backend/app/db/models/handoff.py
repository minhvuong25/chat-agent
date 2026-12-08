from dataclasses import dataclass

from sqlmodel import Field

from db.models.base import DBBaseModel


@dataclass
class Handoff(DBBaseModel, table=True):
    """A customer asked to talk to a human."""
    __tablename__ = "handoff"
    id: str = Field(primary_key=True, max_length=40)
    shop_id: str = Field(default="default", index=True, max_length=40)
    thread_key: str = Field(index=True, max_length=100)
    customer_id: int = Field(index=True)
    customer_name: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=500)
    status: str = Field(default="open", max_length=10, description="open | done")
