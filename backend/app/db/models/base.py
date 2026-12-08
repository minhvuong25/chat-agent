from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String
from sqlmodel import SQLModel
from sqlmodel import Field


class DBBaseModel(SQLModel):
    """
    DB base model
    """
    create_time: datetime | None = Field(default_factory=datetime.now, title="create time")
    edit_time: datetime | None = Field(default_factory=datetime.now, title="edit time")
    # create_by: str | None = Field(default="", title="创建者")
    # update_by: str | None = Field(default="", title="更新者")
