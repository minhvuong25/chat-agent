from dataclasses import dataclass

from sqlmodel import Field

from db.models.base import DBBaseModel


@dataclass
class Clarification(DBBaseModel, table=True):
    """Something the shop owner must confirm: a price that differs between sources, or a stock number nobody vouches for."""
    __tablename__ = "clarification"
    id: str = Field(primary_key=True, max_length=40)
    shop_id: str = Field(default="default", index=True, max_length=40)
    kind: str = Field(max_length=20, description="price_mismatch | stock_check")
    sku: str = Field(default="", max_length=50, index=True)
    product_name: str = Field(default="", max_length=200)
    source: str = Field(default="", max_length=200, description="file the other value came from")
    catalog_value: int = Field(default=0, description="what the product list says (VND, or stock)")
    other_value: int = Field(default=0, description="what the document says (price_mismatch only)")
    excerpt: str = Field(default="", max_length=500, description="the document line, for context")
    status: str = Field(default="open", max_length=10, description="open | resolved")
    resolution: str = Field(default="", max_length=200)
