import json, urllib.request
B = "http://localhost:8001"
import datetime
NOW = datetime.datetime.now().isoformat(timespec="seconds")
def post(path, body):
    body = {**body, "create_time": NOW, "edit_time": NOW}
    r = urllib.request.Request(B + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r))

depts = [
    (1, "Ban Giám đốc", 0, 1), (2, "Phòng Nhân sự", 1, 2), (3, "Phòng Kỹ thuật", 1, 4),
    (4, "Phòng Marketing", 1, 6), (5, "Phòng Kế toán", 1, 8),
]
OFF = 1  # id 1 already used by repo sample data
for i, n, p, m in depts:
    post("/department/add", {"id": i + OFF, "name": n, "parent_id": p + OFF if p else 0, "manager_id": m + OFF})

emps = [
    (1, "NV001", "Nguyễn Văn An", 1, 1, "Giám đốc", "0901000001", "an.nguyen@example.com", 2, "2019-01-02"),
    (2, "NV002", "Trần Thị Bình", 2, 2, "Trưởng phòng Nhân sự", "0901000002", "binh.tran@example.com", 2, "2020-03-15"),
    (3, "NV003", "Lê Hoàng Cường", 1, 2, "Chuyên viên tuyển dụng", "0901000003", "cuong.le@example.com", 2, "2022-06-01"),
    (4, "NV004", "Phạm Minh Đức", 1, 3, "Trưởng phòng Kỹ thuật", "0901000004", "duc.pham@example.com", 2, "2020-08-10"),
    (5, "NV005", "Võ Thị Hà", 2, 3, "Lập trình viên", "0901000005", "ha.vo@example.com", 2, "2023-02-20"),
    (6, "NV006", "Đặng Quốc Huy", 1, 4, "Trưởng phòng Marketing", "0901000006", "huy.dang@example.com", 2, "2021-05-05"),
    (7, "NV007", "Bùi Thu Lan", 2, 4, "Chuyên viên quảng cáo", "0901000007", "lan.bui@example.com", 1, "2025-09-01"),
    (8, "NV008", "Hoàng Văn Nam", 1, 5, "Kế toán trưởng", "0901000008", "nam.hoang@example.com", 2, "2019-11-11"),
    (9, "NV009", "Ngô Thị Oanh", 2, 5, "Kế toán viên", "0901000009", "oanh.ngo@example.com", 2, "2022-10-17"),
    (10, "NV010", "Đỗ Thanh Phong", 1, 3, "Kỹ sư DevOps", "0901000010", "phong.do@example.com", 3, "2021-01-18"),
]
keys = "id employee_no name gender department_id position phone email status entry_date".split()
for e in emps:
    d = dict(zip(keys, e)); d["id"] += OFF; d["department_id"] += OFF
    post("/employee/add", d)
print("seeded", len(depts), "departments,", len(emps), "employees")
