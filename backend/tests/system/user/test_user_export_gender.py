"""用户导出性别映射：库内 0/1/2 对应 男/女/未知。"""

from __future__ import annotations

from io import BytesIO

from openpyxl import load_workbook

from app.modules.system.user.service import UserService


async def test_export_gender_labels_match_stored_codes() -> None:
    assert UserService._export_gender("0") == "男"
    assert UserService._export_gender("1") == "女"
    assert UserService._export_gender("2") == "未知"
    assert UserService._export_gender(None) == "未知"

    data = await UserService.export_list(
        [
            {"id": 1, "username": "m", "status": 0, "gender": "0", "is_superuser": False},
            {"id": 2, "username": "f", "status": 0, "gender": "1", "is_superuser": False},
            {"id": 3, "username": "u", "status": 0, "gender": "2", "is_superuser": False},
        ]
    )
    ws = load_workbook(BytesIO(data)).active
    assert ws is not None
    headers = [cell.value for cell in ws[1]]
    gender_idx = headers.index("性别") + 1
    assert [ws.cell(row=row, column=gender_idx).value for row in (2, 3, 4)] == ["男", "女", "未知"]
