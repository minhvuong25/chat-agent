import asyncio, datetime, sys
sys.path.insert(0, "app")
from db.database import async_session_maker
from db.models.department import Department
from db.models.employee import Employee

NOW = datetime.datetime.now()
depts = [(2,"Ban Giám đốc",0,2),(3,"Phòng Nhân sự",2,3),(4,"Phòng Kỹ thuật",2,5),(5,"Phòng Marketing",2,7),(6,"Phòng Kế toán",2,9)]
emps = [
 (2,"NV001","Nguyễn Văn An",1,2,"Giám đốc","0901000001","an.nguyen@example.com",2,"2019-01-02"),
 (3,"NV002","Trần Thị Bình",2,3,"Trưởng phòng Nhân sự","0901000002","binh.tran@example.com",2,"2020-03-15"),
 (4,"NV003","Lê Hoàng Cường",1,3,"Chuyên viên tuyển dụng","0901000003","cuong.le@example.com",2,"2022-06-01"),
 (5,"NV004","Phạm Minh Đức",1,4,"Trưởng phòng Kỹ thuật","0901000004","duc.pham@example.com",2,"2020-08-10"),
 (6,"NV005","Võ Thị Hà",2,4,"Lập trình viên","0901000005","ha.vo@example.com",2,"2023-02-20"),
 (7,"NV006","Đặng Quốc Huy",1,5,"Trưởng phòng Marketing","0901000006","huy.dang@example.com",2,"2021-05-05"),
 (8,"NV007","Bùi Thu Lan",2,5,"Chuyên viên quảng cáo","0901000007","lan.bui@example.com",1,"2025-09-01"),
 (9,"NV008","Hoàng Văn Nam",1,6,"Kế toán trưởng","0901000008","nam.hoang@example.com",2,"2019-11-11"),
 (10,"NV009","Ngô Thị Oanh",2,6,"Kế toán viên","0901000009","oanh.ngo@example.com",2,"2022-10-17"),
 (11,"NV010","Đỗ Thanh Phong",1,4,"Kỹ sư DevOps","0901000010","phong.do@example.com",3,"2021-01-18"),
]
ek = "id employee_no name gender department_id position phone email status entry_date".split()
async def main():
    async with async_session_maker() as s:
        for i,n,p,m in depts:
            s.add(Department(id=i,name=n,parent_id=p,manager_id=m,create_time=NOW,edit_time=NOW))
        for e in emps:
            s.add(Employee(**dict(zip(ek,e)),create_time=NOW,edit_time=NOW))
        await s.commit()
    print("seeded", len(depts), "departments,", len(emps), "employees")
asyncio.run(main())
