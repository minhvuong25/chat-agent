from dataclasses import dataclass

from sqlmodel import Field

from db.models.base import DBBaseModel


@dataclass
class ShopConfig(DBBaseModel, table=True):
    """Per-shop settings. A shop without a row gets the defaults (so old shops and 'default' keep working)."""
    __tablename__ = "shop_config"
    shop_id: str = Field(primary_key=True, max_length=40)
    domains: str = Field(default="", max_length=2000, description="websites allowed to embed the chat, one origin per line")
    bot_name: str = Field(default="", max_length=60)
    color: str = Field(default="", max_length=7, description="#RRGGBB accent colour, '' = default")
    greeting: str = Field(default="", max_length=200)
    persona: str = Field(default="", max_length=1500, description="extra instructions from the shop owner")
    suggestions: str = Field(default="", max_length=600, description="starter questions shown on the welcome screen, one per line (max 4)")
    contacts: str = Field(default="", max_length=900, description="quick contacts, one per line: 'label | value | link' (max 4)")
    daily_limit: int = Field(default=0, description="chat messages per day for the whole shop, 0 = unlimited")
    active: int = Field(default=1, description="0 = chat switched off for this shop")


@dataclass
class ShopUsage(DBBaseModel, table=True):
    """One row per shop per day. tokens stays 0 when the model provider does not report usage."""
    __tablename__ = "shop_usage"
    id: str = Field(primary_key=True, max_length=60, description="'<shop>:<YYYY-MM-DD>'")
    shop_id: str = Field(index=True, max_length=40)
    day: str = Field(index=True, max_length=10)
    messages: int = Field(default=0)
    tokens: int = Field(default=0)


@dataclass
class ShopNotify(DBBaseModel, table=True):
    """Where a shop wants staff alerts (hand-off requests, new phone numbers). Secrets are encrypted at rest."""
    __tablename__ = "shop_notify"
    shop_id: str = Field(primary_key=True, max_length=40)
    secret_enc: str = Field(default="", max_length=2000, description="encrypted JSON: tg_token, tg_chat, webhook")
    last_error: str = Field(default="", max_length=300)
