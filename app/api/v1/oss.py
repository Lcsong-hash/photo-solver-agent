"""图片上传预签名接口（前端直传阿里云 OSS，后端只负责签名）。

对应课堂「AI 私厨」案例的 app/api/v1/oss.py，这里补充了 JWT 登录校验。
"""

import os
from datetime import timedelta

import alibabacloud_oss_v2 as oss
from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.common.config import OSS_BUCKET, OSS_ENDPOINT, OSS_REGION
from app.common.logger import logger

router = APIRouter(tags=["图片上传"])

# 从环境变量中加载凭证信息，用于身份验证
credentials_provider = oss.credentials.EnvironmentVariableCredentialsProvider()

# 加载 SDK 默认配置，并设置凭证提供者与地域
cfg = oss.config.load_default()
cfg.credentials_provider = credentials_provider
cfg.region = OSS_REGION

# 使用配置好的信息创建 OSS 客户端
client = oss.Client(cfg)


@router.get("/oss/presign")
def presign_image(filename: str, user: dict = Depends(get_current_user)):
    """获取图片上传预签名 URL（PUT 直传 OSS），返回 uploadUrl / contentType / accessUrl。"""
    if not OSS_BUCKET:
        raise HTTPException(
            status_code=500,
            detail="服务端未配置 OSS（缺少 OSS_BUCKET / OSS_ACCESS_KEY_ID / OSS_ACCESS_KEY_SECRET）",
        )

    # 根据文件扩展名判断 Content-Type，前端直传时必须带同样的 Content-Type
    content_type_map = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "gif": "image/gif",
        "webp": "image/webp",
        "bmp": "image/bmp",
    }
    ext = filename.split(".")[-1].lower() if "." in filename else "jpg"
    content_type = content_type_map.get(ext, "application/octet-stream")

    try:
        pre_result = client.presign(
            oss.PutObjectRequest(
                bucket=OSS_BUCKET,
                key=filename,
                content_type=content_type,
            ),
            expires=timedelta(seconds=3600),
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("生成 OSS 预签名失败: %s", exc)
        raise HTTPException(status_code=500, detail="生成上传签名失败，请检查 OSS 配置")

    access_url = f"https://{OSS_BUCKET}.{OSS_ENDPOINT}/{filename}"
    logger.info("[oss] 用户 %s 申请上传签名: %s", user["username"], filename)

    # 返回上传 URL 和可访问的图片路径
    return {
        "uploadUrl": pre_result.url.strip('"'),
        "contentType": content_type,
        "accessUrl": access_url,
    }
