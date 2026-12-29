"""项目统一配置：启动时加载 .env，并集中读取环境变量。

所有模块都从这里拿配置，避免各处零散地写 os.getenv / load_dotenv。
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# 项目根目录：app/common/config.py -> 上三级即仓库根目录（D:/Desktop/fastapi）
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 加载根目录下的 .env（不存在时静默跳过，测试环境可直接用系统环境变量）
load_dotenv(PROJECT_ROOT / ".env")

# ---------- 应用信息 ----------
APP_NAME = os.getenv("APP_NAME", "拍照识题 Agent API")
APP_VERSION = "1.0.0"

# ---------- 数据库（SQLite） ----------
DATABASE_PATH = Path(
    os.getenv("DATABASE_PATH", str(PROJECT_ROOT / "app" / "db" / "photo_solver.db"))
)

# ---------- JWT 登录 ----------
# 生产环境务必在 .env 里配置一个足够长的随机字符串
JWT_SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY", "photo-solver-dev-secret-key-change-me-in-production"
)
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = int(os.getenv("ACCESS_TOKEN_EXPIRE_DAYS", "7"))

# ---------- 大模型（阿里百炼 DashScope，OpenAI 兼容协议） ----------
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
DASHSCOPE_BASE_URL = os.getenv(
    "DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
)
MODEL_NAME = os.getenv("MODEL_NAME", "qwen3-omni-flash")

# ---------- 联网搜索（Tavily） ----------
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
WEB_SEARCH_MAX_RESULTS = int(os.getenv("WEB_SEARCH_MAX_RESULTS", "5"))

# ---------- 阿里云 OSS（前端直传，后端只发预签名） ----------
OSS_REGION = os.getenv("OSS_REGION", "cn-beijing")
OSS_ENDPOINT = os.getenv("OSS_ENDPOINT", f"oss-{OSS_REGION}.aliyuncs.com")
OSS_BUCKET = os.getenv("OSS_BUCKET", "")
