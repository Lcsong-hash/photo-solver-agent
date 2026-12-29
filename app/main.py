import os

from app.common import config  # noqa: F401  必须最先导入：加载 .env

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import auth, chat, favorites, oss
from app.common.logger import logger, setup_logging
from app.db.database import check_db_connection, init_db

# 初始化日志与数据库（建表幂等）
setup_logging()
init_db()

app = FastAPI(
    title=config.APP_NAME,
    description="拍照识题 Agent：上传题目图片/输入文字 → 识别题干 → 联网搜索解题 → 结构化解题 → 收藏管理",
    version=config.APP_VERSION,
)

# 1. 配置跨域资源共享 (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. 挂载路由
app.include_router(auth.router, prefix="/api/v1")
app.include_router(chat.router, prefix="/api/v1", tags=["对话"])
app.include_router(oss.router, prefix="/api/v1", tags=["图片上传"])
app.include_router(favorites.router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["系统"])
async def health_check():
    """健康检查：服务与数据库是否正常。"""
    return {"status": "ok", "database": check_db_connection()}


# 3. 挂载前端资源（静态导出页面，可选）
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")


# 前端 fallback 路由 - 只处理非 API 请求
@app.get("/{path:path}", include_in_schema=False)
async def serve_frontend(path: str):
    # 排除 API 路径
    if path.startswith("api/"):
        return JSONResponse({"error": "Not Found"}, status_code=404)
    # 如果请求的是静态文件，直接返回
    file_path = os.path.join(static_dir, path)
    if os.path.isfile(file_path):
        return FileResponse(file_path)
    # 否则返回 index.html（SPA fallback）
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "拍照识题 Agent 服务已启动", "status": "ok"}


if __name__ == "__main__":
    import uvicorn

    logger.info("启动拍照识题 Agent 服务：http://127.0.0.1:8001")
    # 启动命令：python -m app.main
    uvicorn.run("app.main:app", host="127.0.0.1", port=8001, reload=True)
