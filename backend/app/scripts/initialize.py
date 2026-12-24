"""FastCloud 精简版：启动时自动建表并导入系统管理种子数据。"""

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.path_conf import SCRIPT_DIR, STATIC_DIR
from app.core.base_model import MappedBase
from app.core.database import async_db_session, create_tables
from app.core.logger import logger
from app.modules.system.dept.model import DeptModel
from app.modules.system.log.model import OperationLogModel  # noqa: F401
from app.modules.system.menu.model import MenuModel
from app.modules.system.role.model import RoleModel
from app.modules.system.user.model import UserModel, UserRolesModel
from app.utils.import_util import ImportUtil

# 导入全部保留模型，确保建表时全局 MapperRegistry 的外键都能解析。
ImportUtil.find_models(MappedBase)


class InitializeData:
    """初始化 SQLite 表结构和基础数据。"""

    prepare_init_models: list[type] = [
        MenuModel,
        DeptModel,
        RoleModel,
        UserModel,
        UserRolesModel,
    ]
    _RECURSIVE_TABLES: set[str] = {"sys_menu", "sys_dept"}

    async def init_db(self) -> None:
        """建表（幂等）并导入种子数据。"""
        await create_tables()
        async with async_db_session() as session, session.begin():
            await self.__init_data(session)
        (STATIC_DIR / "upload").mkdir(parents=True, exist_ok=True)

    async def __init_data(self, db: AsyncSession) -> None:
        """按依赖顺序导入初始数据；已有数据的表整表跳过。"""
        skipped: list[str] = []
        for model in self.prepare_init_models:
            table_name = model.__tablename__
            data = self.__load_json(table_name)
            if not data:
                continue
            count = await db.execute(select(func.count()).select_from(model))
            if count.scalar():
                skipped.append(table_name)
                continue
            try:
                if table_name in self._RECURSIVE_TABLES:
                    objs = self.__create_objects_with_children(data, model)
                else:
                    objs = [model(**item) for item in data]
                if objs:
                    db.add_all(objs)
                    await db.flush()
                    logger.info(f"✅️ 已向 {table_name} 写入初始化数据")
            except Exception:
                logger.error(f"❌️ 初始化 {table_name} 表数据失败")
                raise
        if skipped:
            logger.info(f"⏭️  {len(skipped)} 张表已有数据，跳过初始化：{', '.join(skipped)}")

    @staticmethod
    def __create_objects_with_children(data: list[dict], model_class: type) -> list:
        """递归创建树形模型实例，处理嵌套 children 并注入 parent_id。"""

        def _create(obj_data: dict) -> Any:
            children_data = obj_data.pop("children", [])
            obj = model_class(**obj_data)
            if children_data:
                obj.children = [_create(child) for child in children_data]
            return obj

        return [_create(item) for item in data]

    @staticmethod
    def __load_json(filename: str) -> list[dict]:
        """读取并解析种子数据 JSON 文件（不存在则返回空列表）。"""
        json_path = SCRIPT_DIR / f"{filename}.json"
        if not json_path.exists():
            return []
        with open(json_path, encoding="utf-8") as f:
            return json.load(f)
