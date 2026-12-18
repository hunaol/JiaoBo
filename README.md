# 教博值班排班系统 · JiaoBo

面向校园新媒体团队的周值班工具。学生用手机提交教务课表，管理员集中排班、微调和导出。后端使用 FastAPI 和 SciPy，前端使用 Vue 3 和 Vite。仓库内附已构建的前端，无需安装 Node.js 即可运行。

## 本地运行

推荐 Python 3.11 或 3.12。在项目根目录打开 Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe backend/app.py
```

首次启动在终端设置至少 12 位管理员密码。若已激活虚拟环境，也可以直接运行 `启动.bat`。打开 [学生端](http://127.0.0.1:8787/) 或 [管理端](http://127.0.0.1:8787/#/admin)。默认只在本机监听。

## 使用顺序

1. 学生选择部门，上传教务系统导出的 `.xls` 或 `.xlsx`，保留文件名中的学号。检查姓名、年级和有课时段，再提交。
2. 管理员核对缺交名单、部门和年级。暂不参加排班的成员标记为“不排”。
3. 在排班调整页设置搭档偏好，点击生成。锁定岗位可保留当前名单；锁定空岗位也会阻止填入人员。
4. 手动调整后检查时段与周次数，保存方案后导出 PNG 或 Excel。历史方案不会自动重新排班。

## 项目结构

- `backend/`：接口、课表解析、整数规划排班与导出。
- `frontend/src/`、`frontend/public/`：Vue 页面与图片素材；`frontend/dist/` 为构建产物。
- `tests/test_exact.py`：排班回归测试。运行 `python tests/test_exact.py -v`。
- [排班规则及排错](docs/SCHEDULING.md) · [部署、开发与回退](docs/DEPLOYMENT.md)

此发行版不附带任何在用站点的账号、课表或历史数据。与原部署版相比，首次管理员密码由部署者设置，不再内置默认值。
