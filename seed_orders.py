import asyncio, datetime, sys
sys.path.insert(0, "app")
from sqlmodel import SQLModel
from db.database import async_engine, async_session_maker
from db.models.order import Order

NOW = datetime.datetime.now()
rows = [  # (employee_id, product, amount VND, status, date)
 (5,"Laptop Dell Latitude",21500000,"delivered","2026-10-02"),(5,"Màn hình LG 27 inch",4800000,"shipping","2026-11-20"),(5,"Bàn phím cơ",1200000,"pending","2026-11-28"),
 (6,"Chuột Logitech MX",1900000,"delivered","2026-09-15"),(6,"Tai nghe Sony",3500000,"cancelled","2026-10-30"),
 (2,"Bộ văn phòng phẩm",650000,"delivered","2026-11-01"),
 (3,"Ghế công thái học",5200000,"shipping","2026-11-22"),(3,"Đèn bàn LED",450000,"delivered","2026-10-10"),
 (7,"Ngân sách quảng cáo Facebook",15000000,"delivered","2026-11-05"),
]
async def main():
    async with async_engine.begin() as c:
        await c.run_sync(SQLModel.metadata.create_all)
    async with async_session_maker() as s:
        for i,(e,p,a,st,d) in enumerate(rows, 1):
            s.add(Order(id=i,employee_id=e,code=f"DH{1000+i}",product=p,amount=a,status=st,order_date=d,create_time=NOW,edit_time=NOW))
        await s.commit()
    print("orders seeded:", len(rows))
asyncio.run(main())
