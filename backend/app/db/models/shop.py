from dataclasses import dataclass

from sqlmodel import Field

from db.models.base import DBBaseModel


@dataclass
class Customer(DBBaseModel, table=True):
    __tablename__ = "customer"
    id: int = Field(primary_key=True, index=True)
    shop_id: str = Field(default="default", index=True, max_length=40)
    code: str = Field(max_length=30, index=True, description="customer code used to log in (demo)")
    name: str = Field(max_length=100)
    phone: str = Field(max_length=20)
    email: str = Field(max_length=100)
    address: str = Field(max_length=300)


@dataclass
class Product(DBBaseModel, table=True):
    __tablename__ = "product"
    id: int = Field(primary_key=True, index=True)
    shop_id: str = Field(default="default", index=True, max_length=40)
    sku: str = Field(max_length=50, index=True)
    name: str = Field(max_length=200)
    category: str = Field(max_length=100)
    price: int = Field(description="VND")
    stock: int = Field(default=0)
    description: str = Field(default="", max_length=2000)
    url: str = Field(default="", max_length=300)
    image: str = Field(default="", max_length=300, description="optional image URL")
    search_text: str = Field(default="", description="diacritic-free name+category+description for search")


@dataclass
class ShopOrder(DBBaseModel, table=True):
    __tablename__ = "shop_order"
    id: int = Field(primary_key=True, index=True)
    shop_id: str = Field(default="default", index=True, max_length=40)
    customer_id: int = Field(index=True)
    code: str = Field(max_length=30, index=True)
    items: str = Field(max_length=1000, description="e.g. '2 x Áo thun basic (M, trắng)'")
    total: int = Field(description="VND")
    status: str = Field(max_length=30, description="pending | packing | shipping | delivered | cancelled")
    order_date: str = Field(max_length=20)
    shipping_address: str = Field(max_length=300)
    tracking: str = Field(default="", max_length=100)


@dataclass
class Shop(DBBaseModel, table=True):
    """A tenant. `secret` signs that shop's tokens (its website backend + admin); the key 'default' is
    synthesized from .env (CHAT_JWT_SECRET / ADMIN_PASSWORD) so single-shop installs keep working."""
    __tablename__ = "shop"
    key: str = Field(primary_key=True, max_length=40, description="lowercase slug, also the knowledge folder name")
    name: str = Field(max_length=100)
    secret: str = Field(max_length=100)
    admin_hash: str = Field(max_length=200, description="scrypt hash of the shop admin password")
