"""共享测试夹具：修复多个测试文件在同一 pytest 进程中互相覆盖 get_db override 的问题。

test_phase5.py / test_phase6.py 都在模块导入期设置 app.dependency_overrides[get_db]，
后导入的模块会覆盖先导入的，导致先运行的文件请求落到错误的测试库。
本夹具在每个用例执行前，把 override 重新绑定到当前测试模块自己的 override_get_db。
"""

import os
import tempfile

import pytest

from app.core.database import get_db

# 兜底隔离：即使某个测试模块未显式设置，向量库/上传目录也默认指向临时目录
os.environ.setdefault("CHROMA_PERSIST_DIR", tempfile.mkdtemp(prefix="chroma_pytest_default_"))
os.environ.setdefault("UPLOAD_DIR", tempfile.mkdtemp(prefix="upload_pytest_default_"))


@pytest.fixture(autouse=True)
def _apply_module_db_override(request):
    """每个用例前，将 get_db 覆盖为当前测试模块定义的 override（若模块未定义则清除）"""
    # 延迟导入 main，避免在测试模块设置环境变量前创建 settings / engine
    from main import app

    module = request.module
    override = getattr(module, "override_get_db", None)
    if override is not None:
        app.dependency_overrides[get_db] = override
    else:
        app.dependency_overrides.pop(get_db, None)
    yield
