# 智能体广场

统一展示多个独立智能体，目前规划 MLPagent，其他智能体以后按需加入。

- workspace/：工作区前端、智能体注册信息。
- agents/MLPagent/：独立的势函数开发智能体。
- public/：平台 API、大模型接入、通用运行时、工具协议、存储、日志和公共 UI。
- docs/：平台架构。

## 启动

安装依赖：`python -m pip install -e .`（可编辑安装。`public/config/paths.py` 以源码目录定位 `workspace/` 与 `data/`，请始终在源码目录内运行。）

在根目录运行 `python main.py`，访问 http://127.0.0.1:2575/ 。可使用 `--port 8001` 修改端口。
缺少前端构建文件时，启动脚本会自动执行 `pnpm build`，必要时先按锁文件安装依赖。首次构建需要 Node.js 和 pnpm。
修改前端源码后，在 `workspace/web` 运行 `pnpm build` 更新已有构建。

FastAPI 提供前端与 API。初始化配置保存于 `data/lighttrace.db`，密钥存入操作系统凭据库。模型同步和连接测试调用真实 Provider，共享客户端位于 `public/llm`。初始化完成后直接进入广场。

当前面向本机单用户使用，各智能体计算功能待实现。API 文档：`/api/docs`。
