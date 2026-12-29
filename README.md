# 拍照识题 Agent

2601B 第二周周考技能试题 ——「拍照识题 Agent」后端实现（FastAPI + LangChain `create_agent`），配合 `photo-solver-frontend/` 的 Vue 3 前端完成前后端联调。

> 功能说明：用户上传题目图片或直接输入题目文字后，Agent 识别题干、调用联网搜索工具检索解题方法，并给出结构化 Markdown 解析；同时可以通过自定义工具把题目加入收藏、查看收藏列表、删除收藏、清空收藏。

---

## 一、功能清单（对照评分点）

| 评分点 | 实现情况 |
| --- | --- |
| git flow（主分支 / dev / 功能分支，PR 合并） | ✅ `main` 保护 + `dev` 集成分支 + 多个 `feature/*` / `fix/*` 分支，合并均经 PR |
| 注册、登录接口（10 分） | ✅ `POST /api/v1/auth/register`、`POST /api/v1/auth/login`、`GET /api/v1/auth/me`，JWT HS256（`sub` + `exp`），密码 PBKDF2-SHA256 加盐哈希 |
| 拍照识题（10 分） | ✅ `GET /api/v1/oss/presign` 拿预签名 → 前端直传 OSS → `POST /api/v1/chat/stream` 传 `image_url`，多模态消息交给 `qwen3-omni-flash` 识别题干并解题 |
| 联网搜索（10 分） | ✅ 自定义工具 `web_search`（Tavily），后端日志打印 `[web_search] query=... hits=...`；解析末尾自动补全「参考来源」链接 |
| 保存会话历史（10 分） | ✅ LangChain `SqliteSaver` 持久化 Agent 记忆 + SQLite `messages` 表保存展示历史（含 `image_url`、时间），重启/刷新不丢 |
| 登录信息作为 Context 供工具读取（10 分） | ✅ JWT 解析出的 `user_id / username / thread_id` 通过 `config["configurable"]` 注入 Agent，收藏工具用 `RunnableConfig` 读取，工具参数里没有 `user_id` |
| 自定义工具：加入收藏、查看收藏列表（10 分） | ✅ `add_favorite`、`list_favorites`，另扩展 `delete_favorite`、`clear_favorites` |
| 获取历史消息、清空历史消息接口（10 分） | ✅ `GET/DELETE /api/v1/chat/messages?thread_id=`，按 `user_id` 隔离，越权返回 404 |
| 获取个人信息接口并展示用户名（10 分） | ✅ `GET /api/v1/auth/me`；登录响应同时返回 `user`，前端顶部展示当前用户名 |
| 前后端联调正常（10 分） | ✅ 登录、注册、流式输出（纯文本 chunk 流）、当前登录用户名均已联调验证 |
| 收藏管理（列表、删除、清空） | ✅ Agent 工具 `list_favorites / delete_favorite / clear_favorites` + REST 接口 `GET /api/v1/favorites`、`DELETE /api/v1/favorites/{id}`、`DELETE /api/v1/favorites` |

---

## 二、技术栈

- **Web 框架**：FastAPI + Uvicorn
- **Agent**：LangChain `create_agent`（`langchain>=1.2`）+ LangGraph `SqliteSaver` checkpointer
- **大模型**：阿里百炼 DashScope（OpenAI 兼容协议），默认多模态模型 `qwen3-omni-flash`
- **联网搜索**：Tavily（`tavily-python`）
- **数据库**：SQLite（`users` / `threads` / `messages` / `favorites` + checkpointer 表）
- **鉴权**：PyJWT HS256，密码使用标准库 `hashlib.pbkdf2_hmac` 加盐哈希
- **图片上传**：阿里云 OSS 预签名，前端直传，后端只签名
- **前端**：Vue 3 + Vite + Element Plus + Pinia（`photo-solver-frontend/`，未修改）

---

## 三、目录结构

```
fastapi/
├── app/
│   ├── main.py                  # FastAPI 入口：CORS、路由注册、建表、健康检查
│   ├── api/
│   │   ├── deps.py              # get_current_user：解析 Bearer Token → 当前用户
│   │   └── v1/
│   │       ├── auth.py          # 注册 / 登录 / 当前用户信息
│   │       ├── chat.py          # 流式解题 / 获取历史 / 清空历史
│   │       ├── favorites.py     # 收藏列表 / 删除收藏 / 清空收藏（REST）
│   │       └── oss.py           # OSS 上传预签名（需要 JWT）
│   ├── agents/
│   │   ├── photo_solver.py      # create_agent 组装、流式解题、清空记忆
│   │   ├── tools.py             # web_search（Tavily）+ 工具注册
│   │   ├── favorite_tools.py    # add/list/delete/clear 收藏工具（读取 Context）
│   │   └── prompts.py           # 系统提示词（结构化解析格式、工具调用边界）
│   ├── services/
│   │   ├── chat_store.py        # threads / messages 数据访问
│   │   └── favorite_store.py    # favorites 数据访问（按 user_id 隔离）
│   ├── common/
│   │   ├── config.py            # 统一读取 .env 配置
│   │   ├── security.py          # 密码哈希 + JWT 签发/解析
│   │   └── logger.py            # 日志格式
│   ├── db/
│   │   ├── database.py          # SQLite 连接与建表
│   │   └── photo_solver.db      # 运行后自动生成（已 gitignore）
│   ├── models/schemas.py        # Pydantic 请求/响应模型
│   └── static/                  # 原骨架自带静态资源（保留）
├── photo-solver-frontend/       # 前端（Vue 3，按接口文档实现，无需修改）
├── requirements.txt
├── .env.example                 # 环境变量模板（复制为 .env 后填写）
└── README.md
```

---

## 四、快速开始

### 1. 准备环境变量

在项目根目录复制 `.env.example` 为 `.env`，填入自己的密钥：

```dotenv
JWT_SECRET_KEY=请换成一个足够长的随机字符串
DASHSCOPE_API_KEY=sk-xxxx
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
MODEL_NAME=qwen3-omni-flash
TAVILY_API_KEY=tvly-xxxx
OSS_ACCESS_KEY_ID=LTAIxxxx
OSS_ACCESS_KEY_SECRET=xxxx
OSS_BUCKET=your-bucket
OSS_REGION=cn-beijing
```

> ⚠️ `.env` 已在 `.gitignore` 中，不会被提交到仓库。

### 2. 安装依赖并启动后端

```bash
cd fastapi
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt

# 启动（默认 8001 端口，与前端代理一致）
uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

启动后：

- 接口文档：<http://127.0.0.1:8001/docs>
- 健康检查：<http://127.0.0.1:8001/api/v1/health>

### 3. 启动前端并联调

```bash
cd photo-solver-frontend
npm install
npm run dev
```

打开终端输出的地址，访问 `http://localhost:5173/login` 注册并登录（前端路由守卫默认注释，未登录直接访问 `/chat` 不会自动跳转，请手动进入 `/login`）。

---

## 五、接口一览

统一前缀 `/api/v1`；除注册、登录外均需请求头 `Authorization: Bearer <access_token>`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/auth/register` | 注册（用户名 3~20 位、密码 6~32 位），201 |
| POST | `/auth/login` | 登录，返回 `access_token / token_type / user` |
| GET | `/auth/me` | 当前登录用户 `{id, username}` |
| GET | `/oss/presign?filename=` | 获取 OSS 直传预签名 `{uploadUrl, contentType, accessUrl}` |
| POST | `/chat/stream` | 流式解题（`text/event-stream`，纯文本 chunk 流） |
| GET | `/chat/messages?thread_id=` | 获取当前对话历史消息 |
| DELETE | `/chat/messages?thread_id=` | 清空当前对话历史与 Agent 记忆 |
| GET | `/favorites` | 当前用户收藏列表 |
| DELETE | `/favorites/{id}` | 删除一条收藏（不存在或越权返回 404） |
| DELETE | `/favorites` | 清空当前用户全部收藏 |
| GET | `/health` | 健康检查 |

### 流式格式说明

与课堂「AI 私厨」案例一致：生成器里直接 `yield` 文本片段，不包装 `event:` / `data:` 帧，响应头 `Content-Type: text/event-stream; charset=utf-8`；出错时 `yield` 一句中文提示，前端自动按纯文本流解析并逐段渲染 Markdown。

---

## 六、登录信息注入 Agent 上下文（Context）

`POST /chat/stream` 通过 `get_current_user` 拿到当前用户后，在 `app/agents/photo_solver.py` 中组装 `config`：

```python
agent_config = {
    "configurable": {
        "thread_id": thread_id,
        "user_id": user["id"],
        "username": user["username"],
        "turn_state": turn_state,   # 本轮流式状态（解析文本 / 搜索引用）
    }
}
```

收藏工具（`app/agents/favorite_tools.py`）通过 `RunnableConfig` 读取：

```python
@tool
def list_favorites(config: RunnableConfig) -> str:
    """查看当前登录用户的收藏列表。"""
    user_id = config["configurable"]["user_id"]
    username = config["configurable"]["username"]
    ...
```

- 工具参数里**没有** `user_id`，模型无法伪造/越权；
- 工具日志会打印 `[add_favorite] user_id=1 username=student01 ...` 等，便于验收；
- `messages`、`favorites`、`threads` 全部按 `user_id` 隔离，跨用户访问返回 404。

---

## 七、Agent 工具

| 工具 | 参数（暴露给模型） | 说明 | 日志关键字 |
| --- | --- | --- | --- |
| `web_search` | `query` | Tavily 联网搜索解题方法/知识点，返回标题、链接、摘要 | `[web_search] query=... hits=...` |
| `add_favorite` | 无 | 把本对话最近一次结构化解题（题干 + 解析 + 图片）写入当前用户收藏 | `[add_favorite] user_id=... favorite_id=...` |
| `list_favorites` | 无 | 查看当前用户收藏列表 | `[list_favorites] user_id=... count=...` |
| `delete_favorite` | `favorite_id?`、`keyword?` | 按 ID / 关键词删除；都不传时删除最近一条收藏 | `[delete_favorite] ...` |
| `clear_favorites` | 无 | 清空当前用户全部收藏 | `[clear_favorites] ... deleted=...` |

结构化解析输出格式（Markdown）：`## 题目识别` → `## 涉及知识点` → `## 解题思路` → `## 详细步骤` → `## 最终答案` → `## 易错点与举一反三` → `## 参考来源`。若模型未把搜索链接写入正文，后端会根据 `web_search` 记录自动补全参考来源列表。

---

## 八、验收自测（curl）

```bash
BASE=http://127.0.0.1:8001/api/v1

# 1. 注册 & 登录
curl -s -X POST $BASE/auth/register -H 'Content-Type: application/json' \
  -d '{"username":"student01","password":"pass123456"}'
TOKEN=$(curl -s -X POST $BASE/auth/login -H 'Content-Type: application/json' \
  -d '{"username":"student01","password":"pass123456"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# 2. 当前用户
curl -s $BASE/auth/me -H "Authorization: Bearer $TOKEN"

# 3. 流式解题（文字）
curl -N -s -X POST $BASE/chat/stream \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -H 'Accept: text/event-stream' \
  -d '{"message":"解方程 x^2 - 5x + 6 = 0","image_url":null,"thread_id":"demo-thread-1"}'

# 4. 图片题：先拿预签名 → PUT 直传 OSS → 带 image_url 请求 chat/stream
curl -s "$BASE/oss/presign?filename=photo-solver/test.png" -H "Authorization: Bearer $TOKEN"
# 用返回的 uploadUrl 执行：curl -X PUT "$UPLOAD_URL" -H "Content-Type: image/png" --data-binary @question.png

# 5. 对话内收藏
curl -N -s -X POST $BASE/chat/stream \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -H 'Accept: text/event-stream' \
  -d '{"message":"帮我把刚才这道题加入到我的收藏","image_url":null,"thread_id":"demo-thread-1"}'
curl -N -s -X POST $BASE/chat/stream \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -H 'Accept: text/event-stream' \
  -d '{"message":"查看我的收藏列表","image_url":null,"thread_id":"demo-thread-1"}'

# 6. 收藏 REST：列表 / 删除 / 清空
curl -s $BASE/favorites -H "Authorization: Bearer $TOKEN"
curl -s -X DELETE $BASE/favorites/1 -H "Authorization: Bearer $TOKEN"
curl -s -X DELETE $BASE/favorites -H "Authorization: Bearer $TOKEN"

# 7. 历史消息 & 清空
curl -s "$BASE/chat/messages?thread_id=demo-thread-1" -H "Authorization: Bearer $TOKEN"
curl -s -X DELETE "$BASE/chat/messages?thread_id=demo-thread-1" -H "Authorization: Bearer $TOKEN"

# 8. 未带 Token 应返回 401
curl -s -i "$BASE/chat/messages?thread_id=demo-thread-1"
```

验收时看后端控制台日志：出现 `[web_search] query=...` 说明 Agent 调用了联网搜索；出现 `[add_favorite] ... user_id=1 username=...` 说明工具从上下文正确读取了登录用户。

---

## 九、Git Flow 说明

- `main`：主分支，禁止直接推送，只通过 PR 合入；
- `dev`：集成分支，各功能分支开发完成后合并到 `dev`；
- 功能分支（从 `dev` 切出）：
  - `feature/auth-jwt`：SQLite 数据层、注册 / 登录 / JWT、OSS 预签名鉴权
  - `feature/agent-core`：`create_agent` 组装、`web_search`、流式解题、历史消息、Context 注入
  - `feature/favorites`：收藏数据层、4 个收藏工具、收藏 REST 接口
  - `fix/agent-stability`：温度调整、提示词边界、参考来源补全、图片题收藏题干提取
  - `feature/docs-config`：依赖清单、配置模板与 README
- 所有功能开发完成后将 `dev` 推送远程，并提交 `dev → main` 的 PR 进行合并。

---

## 十、常见问题

- **页面提示无法连接后端**：确认后端已在 8001 端口启动，前端 `vite.config.js` 默认代理到 `http://localhost:8001`。
- **流式输出一次性出现**：确认使用 `uvicorn` 直接启动并走 Vite 代理（已配置 `X-Accel-Buffering: no` 与 `no-transform`）。
- **登录后刷新掉登录**：检查 `.env` 中 `JWT_SECRET_KEY` 是否固定（每次启动若变化会导致旧 Token 失效）。
- **上传图片 403/CORS**：OSS Bucket 需开启公共读，并配置 CORS 允许来源 `http://localhost:5173`、方法 `PUT`、Header `Content-Type`。
- **未配置 OSS**：`/oss/presign` 返回 500，请检查 `OSS_BUCKET / OSS_ACCESS_KEY_ID / OSS_ACCESS_KEY_SECRET / OSS_REGION`。
- **测试数据清理**：删除 `app/db/photo_solver.db*` 后重启即可重新建库。
