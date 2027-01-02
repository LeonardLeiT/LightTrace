# 平台架构

广场前端 → 平台 API / 智能体注册 → 独立智能体工作台。

每个智能体放在 agents/<名称>/ 下，拥有自己的前端、API、核心代码和项目数据。MLPagent 内部架构见 agents/MLPagent/docs/architecture.md。

workspace/registry/providers.json 定义内置模型服务商的名称、默认地址、协议和申请密钥的链接。SQLite 只保存内置服务商的 ID、启用状态、模型和用户覆盖的地址。自定义服务商保留自己的连接定义。

workspace/registry/agents.json 记录标识、目录和开发状态。未来新增智能体通过注册接入，不提前创建没有明确用途的占位项目。

对话与项目以文件形式保存在 `data/`：个人对话位于 `data/chats/<id>/`，项目位于 `data/projects/<id>/`，其中 `project.json`、`chats/` 和 `files/` 由平台管理，其余目录由智能体写入；每个对话文件夹内保存 `meta.json`（标题、当前位置、更新时间）、`entries.jsonl`（逐行追加的记录）和 `attachments/`（对话附件）。项目文件由 `public/storage/project_files.py` 管理，跨对话复用时只传附件 ID 和文件名。SQLite 只保存配置。上传文件由 `public/files` 按内容分类并抽取文本，原件保留。

模型通过工具调用循环使用工具，运行时记录每次调用并在回答中附上来源。平台工具目前是联网搜索和读取网页，由 `public/web` 提供，模型根据问题自行决定是否调用；智能体的领域工具按同一协议注册。

## 共享层

`public/config` 负责配置模型、内置服务商定义和系统凭据库，`public/storage` 负责 SQLite 持久化。`public/llm` 提供模型发现、连接检查及模型调用，统一由 `client.py` 基于 httpx 传输，支持 OpenAI 兼容、Anthropic 和 Gemini 三种协议，不依赖 OpenAI SDK 或 LangChain；图像生成仅支持 OpenAI 兼容服务商。网页和智能体通过 `public/llm/resolver.py` 选择已保存的模型，`available_models()` 查询本地配置，`discover_models()` 查询远程目录。通用运行时和工具协议已接入，详细职责见 public/README.md。

依赖方向为平台和各智能体调用 public；public 不导入具体智能体。MLPagent 的领域工具由 MLPagent 注册到共享运行时，运行时按统一协议调用，不内置 VASP 或 LAMMPS 逻辑。

平台负责统一入口、模型配置管理、项目作用域和智能体注册。模型参数的公共默认值可由平台提供，各智能体只声明所需能力和必要覆盖项；密钥不写入配置文件或前端。

## MLPagent 的边界

MLPagent 保留结构生成、数据集处理、训练框架适配、性质测试、计算任务提交、科学结果解析和补数据决策。其 workflows 是科学计算流程，区别于 public/runtime 的模型与工具调用循环。

原始计算结果和训练数据保留在 `data/projects/<项目 ID>/` 下由 MLPagent 管理的目录中。共享层提供存储机制，不解释领域数据。通用对话状态由共享运行时管理，科学计算任务状态由 MLPagent 管理。

当前广场可查看智能体介绍和工作流。共享层已支持使用网页配置的默认助手调用模型，MLPagent 的计算流程和工具执行仍待实现。
