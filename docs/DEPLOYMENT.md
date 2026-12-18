# 部署和维护

## Linux 部署

使用独立服务账号和 Python 3.11+，为 PNG 输出安装中文字体（如 Noto Sans CJK）。在项目根目录执行：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export DUTY_DATA_DIR="$HOME/jiaobo-data"
mkdir -p "$DUTY_DATA_DIR"
chmod 700 "$DUTY_DATA_DIR"
umask 077
.venv/bin/python backend/app.py
```

首次交互启动会提示设置管理员密码。初始化后可改用进程管理服务，配置同一个 `DUTY_DATA_DIR`、项目根目录和下面的启动命令：

```bash
.venv/bin/python -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8787 --workers 1
```

首次无人值守部署通过受保护的环境变量 `DUTY_ADMIN_PASSWORD` 设置强密码，初始化后可移除。已有认证文件优先。认证文件含明文密码及令牌，限制数据目录访问，禁止公开映射或提交。JSON 存储采用单进程部署；反向代理仅转发到应用端口，启用 HTTPS。检查 `GET /api/health` 返回 `ok: true`，再检查学生页面、管理员登录和导出。

## 修改前端

推荐 Node.js 22.12+，在 `frontend` 目录运行 `npm ci`，用 `npm run dev` 开发。发布前运行 `npm run build`，将更新的 `dist` 与源码一起交付。后端直接提供静态页面。

## 更新与回退

1. 更新前暂停写入，分别备份应用版本和整个数据目录。应用版本包含源码、依赖清单和前端产物。
2. 在新目录准备独立环境，运行 `python tests/test_exact.py -v`。如需试排，使用隔离的数据副本。
3. 切换服务到新版本，保持数据路径不变，检查健康接口、时段覆盖和人员次数。
4. 如有问题，切回上版代码和虚拟环境并重启。不要覆盖更新后提交的课表。只有数据本身损坏时才单独恢复数据备份。
