from dataclasses import dataclass

from sqlmodel import Field

from db.models.base import DBBaseModel


@dataclass
class Lead(DBBaseModel, table=True):
    """A phone number a customer typed into the chat: a contact the shop owner can call back.
    Personal data: purged by the retention job and by the erase-customer endpoint."""
    __tablename__ = "lead"
    id: str = Field(primary_key=True, max_length=40)
    shop_id: str = Field(default="default", index=True, max_length=40)
    customer_id: int = Field(index=True)
    thread_key: str = Field(default="", max_length=100)
    phone: str = Field(max_length=15, description="normalized 0xxxxxxxxx")
    name: str = Field(default="", max_length=100)
    context: str = Field(default="", max_length=300, description="what the customer was asking (phone masked)")
    status: str = Field(default="new", max_length=10, description="new | done")
