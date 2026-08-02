"""一键备份业务数据：SQLite 数据库 + 上传文档 + 向量库。

用法：
    python scripts/backup_data.py [目标目录]

默认输出到 data/backups/backup_YYYYMMDD_HHMMSS/。
恢复：把备份目录里的 enterprise_ai.db 与 data/ 内容放回项目对应位置即可。
"""

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        project_root / "data" / "backups" / datetime.now().strftime("backup_%Y%m%d_%H%M%S")
    )
    target.mkdir(parents=True, exist_ok=True)

    copied = []
    data_dir = project_root / "data"

    # 1) 业务 SQLite（根目录（非容器）或 data/ 下（Docker 部署））
    db_file = project_root / "enterprise_ai.db"
    docker_db_file = data_dir / "enterprise_ai.db"
    if db_file.exists():
        shutil.copy2(db_file, target / db_file.name)
        copied.append(db_file.name)
    elif docker_db_file.exists():
        shutil.copy2(docker_db_file, target / docker_db_file.name)
        copied.append(f"data/{docker_db_file.name}")

    # 2) 上传文档 + 向量库（data/ 目录）
    if data_dir.exists():
        for name in ("uploads", "chroma_db"):
            src = data_dir / name
            if src.exists():
                shutil.copytree(src, target / name, dirs_exist_ok=True)
                copied.append(f"data/{name}")

    if not copied:
        print("未找到可备份的数据（enterprise_ai.db 或 data/uploads|chroma_db）")
        return

    print(f"备份完成：{target}")
    for item in copied:
        print(f"  - {item}")


if __name__ == "__main__":
    main()
