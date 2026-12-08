from dataclasses import dataclass

from sqlmodel import Field

from db.models.base import DBBaseModel


@dataclass
class Order(DBBaseModel, table=True):
    """order placed by an employee (sample data for 'my orders')"""
    __tablename__ = "orders"
    id: int = Field(primary_key=True, index=True)
    employee_id: int = Field(index=True, description="owner (employee.id)")
    code: str = Field(max_length=50, description="order code")
    product: str = Field(max_length=200)
    amount: int = Field(description="amount in VND")
    status: str = Field(max_length=30, description="pending | shipping | delivered | cancelled")
    order_date: str = Field(max_length=20)
