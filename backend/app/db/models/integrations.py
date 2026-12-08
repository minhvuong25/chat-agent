from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Field

from db.models.base import DBBaseModel


@dataclass
class WebSource(DBBaseModel, table=True):
    """A page or sitemap of the shop's own website that the bot should read."""
    __tablename__ = "web_source"
    id: str = Field(primary_key=True, max_length=40)
    shop_id: str = Field(default="default", index=True, max_length=40)
    url: str = Field(max_length=500)
    status: str = Field(default="new", max_length=10, description="new | ok | error")
    error: str = Field(default="", max_length=300)
    pages: int = Field(default=0)
    last_fetched: datetime | None = Field(default=None)


@dataclass
class ShopConnector(DBBaseModel, table=True):
    """Live product/price/stock feed from the shop's selling platform (one per shop)."""
    __tablename__ = "shop_connector"
    shop_id: str = Field(primary_key=True, max_length=40)
    platform: str = Field(max_length=20, description="woocommerce | haravan | sapo | shopify")
    base_url: str = Field(max_length=300, description="store address, https://...")
    secret_enc: str = Field(default="", description="Fernet-encrypted JSON of the API credentials")
    last_sync: datetime | None = Field(default=None)
    last_status: str = Field(default="", max_length=300)
    last_count: int = Field(default=0)


@dataclass
class ShopChannel(DBBaseModel, table=True):
    """Messenger page / Zalo OA credentials of one shop (the shop 'default' may use the .env values instead)."""
    __tablename__ = "shop_channel"
    shop_id: str = Field(primary_key=True, max_length=40)
    channel: str = Field(primary_key=True, max_length=20, description="messenger | zalo")
    secret_enc: str = Field(default="", description="Fernet-encrypted JSON of the credentials")
    token_expires: datetime | None = Field(default=None, description="zalo access token expiry")
    last_error: str = Field(default="", max_length=300)
