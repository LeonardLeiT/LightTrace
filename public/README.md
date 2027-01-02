# 公共能力

## 已实现

- `api/app.py` 组装 FastAPI 应用并拒绝跨源 API 请求；`api/web.py` 提供页面与静态资源；`api/agents.py` 读取智能体注册表；`api/configuration.py` 管理配置与密钥；`api/models.py` 处理模型同步与连接检查；`api/replacements.py` 在内存中暂存待验证的替换密钥。
- `config/paths.py` 以源码目录为根定义 workspace 与 data 的路径；`config/model_config.py` 校验服务商、模型与默认项，初始化标记表示已完成首次配置；`config/providers.py` 读取并校验 `workspace/registry/providers.json` 中的内置服务商定义。
- `storage/config.py` 将公开配置保存到 `data/lighttrace.db`，内置服务商只记录用户改动的字段；`config/secrets.py` 按服务商、协议和地址读写系统凭据。
- `api/` 按资源分成多个模块，由 `api/app.py` 统一注册：`common.py`（各接口共用的参数模型、错误转换、对话序列化与事件编码）、`workspace.py`（侧栏列表与搜索）、`projects.py`（项目）、`chats.py`（对话的创建、读取、重命名、删除）、`messages.py`（发送、停止、流式回复、重新生成、修改提问、切换版本、重新接入，以及后台生成的记录），另有 `attachments.py`（附件上传、预览、下载和项目文件接口）、`configuration.py` 与 `models.py`（模型服务商与模型配置）、`web_search.py`（联网搜索设置）、`agents.py`（智能体注册）。`GET /api/workspace` 只返回对话的摘要字段（不含记录，另带 `generating` 表示该对话正在生成回复），`GET /api/workspace/search?q=` 在当前作用域内按标题或当前分支的文字搜索对话，对话的完整记录在打开时通过 `GET /api/chats/{id}` 读取。流式回复立即推送首个片段，随后按约 50 毫秒合并文字和思考片段，长回复的推送次数从数万次降到一千次左右。

回复在服务端后台线程中生成（`runtime/live.py`），与请求它的连接无关：浏览器关闭或页面刷新后生成继续进行并照常保存。每个生成中的对话保留一份事件记录，`GET /api/chats/{id}/stream?after=N` 跳过已接收的 N 帧后推送这份记录并跟随到结束，供重新加载的页面接上进度；回复结束后该接口返回 404。对话详情返回 generating，供断线后核对状态。

同一对话的提交、分支变更和删除共用 runtime/live.py 的 idle_chat。生成期间删除对话或所属项目返回 409。项目锁保护检查与删除的整个过程，并与项目内的对话创建和回复注册互斥。
- `contracts/workspace.py` 定义项目、对话、消息条目、工具条目、附件、引用与用量的数据模型，供存储、接口与运行时共用。条目以 `type` 区分（`message` 与 `tool_call`）。对话的条目构成一棵树：每条条目用 `parent` 记住它在自己的分支上接在哪一条后面，`head` 是当前显示分支的最后一条；重新生成和修改提问都是新增一个兄弟条目，而不是覆盖旧记录。`contracts/branches.py` 据此找出当前分支（`active_entries`）、从某条记录延伸的分支末尾（`branch_leaf`）和最后一个问题。
- `storage/projects.py` 与 `storage/chats.py` 以文件保存项目与对话：个人对话是 `data/chats/<id>/` 文件夹，项目位于 `data/projects/<id>/`（`project.json`、`chats/` 和智能体写入的工作目录），项目对话是其中的 `chats/<id>/` 文件夹。每个对话文件夹里有 `meta.json`（标题、当前位置 `head`、更新时间、首条提问的预览等字段）、`entries.jsonl`（每条记录一行，只在末尾追加）以及按需创建的附件目录 `attachments/`。追加记录不再重写已有内容；读取时若最后一行因进程中断而未写完则跳过，中间出现损坏行则报错。`list_chats` 只读取各对话的 `meta.json`，因此侧栏的开销随对话数量增长，与记录数量无关。`storage/jsonio.py` 提供原子 JSON 写入、按键锁与 UTC 时间。`append_entries` 把一组条目接成一条链：第一条接在 `after` 指定的条目之后（未指定时接在当前 `head` 之后），并把 `head` 移到链的最后一条；`set_head` 把显示位置移到某条记录，`select_entry` 则移到该记录所在分支的末尾。
- `storage/project_files.py` 将显式保存的附件存入项目的 `files/<附件ID>/`，原件和抽取文本独立于原对话。发送、预览和模型上下文统一按附件 ID 查找，优先读取当前对话的附件，再查同一项目的文件。删除项目文件前检查所有对话分支和任务记录。
- `files/` 处理上传文件：按文件内容而非客户端声明判定图片、PDF、文本或不支持；文本以 UTF-8 优先、GB18030 兜底解码，PDF 用 pypdf 逐页抽取；抽取文本超过 50,000 字符时截断并标记。原件始终保留，文本与 PDF 另存派生文本 `<id>.extracted.txt`；文本类的 MIME 类型来自固定映射，不依赖系统注册表。
- `llm/resolver.py` 的 `resolve_model()` 统一处理网页聊天和智能体调用。它检查服务商是否启用、模型是否已保存、类型是否匹配，并在模型明确不支持视觉输入时拒绝带图请求。模型引用只按第一个斜杠分割，例如 `siliconflow/deepseek/model` 的模型 ID 是 `deepseek/model`。
- `llm/providers/` 按协议拆分为 `openai.py`、`anthropic.py`、`gemini.py` 三个编码器，负责模型列表、聊天、向量检查和图像生成请求的构造与响应解析；`llm/client.py` 是它们统一的门面，基于 httpx，`complete()` 可携带系统提示和多轮历史并支持图片。平台不依赖 OpenAI SDK 或 LangChain。
- 推理强度由总函数的 `effort` 参数统一表达（`"low"`、`"high"` 或不传表示服务商默认），每个编码器各自翻译成对应协议的字段：OpenAI 兼容协议按服务商配置的 `reasoning_style` 决定写法（`openai` 发送 `reasoning_effort`，`deepseek` 通过 `thinking.type` 开关思考，`none` 不控制），Anthropic 使用思考 token 预算，Gemini 使用 `thinkingConfig.thinkingBudget`。内置服务商在注册表中写明写法，自定义服务商默认为 `openai`。对 `deepseek` 写法的服务商，回放含工具调用的助手消息时会补上空的 `reasoning_content` 字段，因为该服务在思考模式下要求该字段存在。模型已知不支持推理时忽略该参数。接口的消息体可带可选的 `effort`，前端尚未提供设置入口。
- `llm/capabilities.py` 解析服务商目录；`llm/model_registry.py` 提供两个入口。
  - `available_models(provider)` 只读取启用服务商的已选模型，不访问凭据库或网络。
  - `discover_models(provider)` 主动查询启用服务商的远程目录，包含未选模型，不修改配置。设置页 Sync 使用同一套目录解析规则，支持尚未启用的服务商。
- `llm/default_chat.py` 的 `ask_default_model()` 使用工作区默认助手，`llm/text_to_text.py` 的 `generate_text()` 用指定模型生成文本，`llm/image_to_text.py` 的 `describe_image()` 发送本地图片与提示词。三者都走 `llm/client.py`，支持全部三种协议，返回 `str`。
- `llm/prompts.py` 保存所有对话共用的通用提示：回答用的系统提示和把首个问题概括成标题的提示。系统提示由运行时填入当前模型身份（设置里配置的服务商名称和模型 ID），以事实陈述的方式写明，不作“要求声明”式的约束，回答语言跟随用户的语言。标题提示要求只概括用户的提问而不作答，并给出示例。领域提示留在具体智能体。
- `contracts/messages.py` 定义运行时与协议编码器之间的归一化消息：`Message` 由文本或图片片段组成，助手消息可携带工具调用，工具消息携带一次调用的结果；`ModelReply` 带回复文本、工具调用和 token 用量。`contracts/tools.py` 定义工具定义、工具调用、工具结果和执行上下文；对话记录中的 `ToolEntry` 保存每次调用的参数、状态、输出和来源。
- `llm/streaming.py` 把流式事件组装成文本、用量和完整的工具调用；三个协议的编码器都支持工具定义、响应中的工具调用解析，以及历史中工具消息的编码。
- `tools/registry.py` 注册模型可调用的工具：参数用 Pydantic 模型定义并校验，JSON Schema 由模型自动生成；参数错误、未知工具和执行异常都转成错误记录回传给模型，不中断回复。
- `tools/web.py` 把联网能力做成两个平台工具：`web_search`（搜索，每次回复最多 2 次）和 `web_fetch`（读取网页正文，最多 1 次），每次搜索最多 5 条结果。`web/search.py` 按 DuckDuckGo、Google 的顺序尝试搜索并各自重试，DuckDuckGo 免费且无需密钥，Google 通过 SerpAPI 实现，密钥保存在系统凭据库（也可用环境变量 `SERPAPI_API_KEY`），没有密钥时只使用 DuckDuckGo。`web/fetch.py` 读取网页正文：只接受 http/https，拒绝本机和内网地址（含重定向目标），限制大小、超时和重定向次数，用 trafilatura 抽取正文，最多保留 15,000 字；无法抽取正文时去掉脚本和样式后取可见文字，仍过短则按无法阅读处理。
- `tools/lookup.py` 提供一组不需要搜索引擎的速查工具。`lookup_reference` 使用 `lookup/reference.py` 中的本地数据（当前日期时间，可按地点换算时区；118 种元素的标准原子量；常用物理常数；各国公共节假日，由 `holidays` 库在本地计算，可查单日或一次列出全年）；`find_papers` 和 `resolve_doi` 使用 `lookup/papers.py` 查询公开的学术索引（Crossref、OpenAlex、arXiv，依次尝试；DOI 解析先用 Crossref 再用 OpenAlex），返回标题、作者、期刊、年份和 DOI 等简洁元数据。`get_weather`、`get_location`、`get_exchange_rates` 和 `get_news` 使用 `lookup/live.py` 访问无需密钥的免费服务：天气以 Open-Meteo 为主、wttr.in 为备（中文地名自动按中文查询地理编码）；位置以 ip-api.com 为主、ipwho.is 为备（仅到城市级别，来自公网 IP）；汇率以 jsDelivr CDN 上的每日参考数据为主、open.er-api.com 为备；新闻为 Hacker News 头条。结果在内存中缓存（地理编码和位置一天、天气 10 分钟、汇率 1 小时、新闻 15 分钟），避免重复请求。
- `web/policy.py` 用规则判断一条消息是否需要联网，不调用模型：用户明确要求联网、消息里有链接，或问题带有时效性线索时才提供联网工具；带附件的提问默认不联网；其余问题只提供速查工具。运行时据此决定交给模型的工具，并在系统提示里附上对应的说明。
- `api/web_search.py` 提供联网搜索的设置接口：查看配置、验证并保存 SerpAPI 密钥（保存前用一次真实搜索验证，密钥不回传）、删除密钥，以及逐个测试搜索引擎的连通性。
- 停止生成：`POST /api/chats/{id}/stop` 与项目对话的对应接口通知运行时停止该对话正在生成的回复。运行时在每个流式事件和每轮工具调用之前检查停止请求，收到后关闭对模型的请求，把已生成的文字保存为带 `stopped` 标记的助手回复（没有文字时只保留用户消息），并以 `stopped` 事件结束流。回复结束后自动忽略迟到的停止请求。
- 重新生成：`POST /api/chats/{id}/regenerate` 与项目对话的对应接口再次回答最后一个问题，事件格式与消息流相同，前面多一个 `chat` 事件（`head` 已移回该问题，新回答会接在它下面，成为另一个版本）。新回复没有产生答案（失败或在产生文字前被停止）时，服务端把 `head` 退回原来的回答并发送最后一个 `chat` 事件。
- 修改提问：`POST /api/chats/{id}/messages/{entry_id}/edit` 与项目对话的对应接口把一条用户消息替换为修改后的版本：新消息接在原消息的同一个分支点，成为它的兄弟条目，`head` 移到新消息，随后像消息流一样返回回答事件（前面同样是 `chat` 事件，没有 `user` 事件）。请求体与发送消息相同，`attachments` 是修改后保留的全部附件。
- 切换版本：`POST /api/chats/{id}/entries/{entry_id}/select` 把 `head` 移到某条记录所在分支的末尾，因此会显示该版本及其后面的全部对话。同一对话正在生成回复时，重新生成、修改提问和切换版本的接口都返回 409。
- `runtime/context.py` 把对话条目组装成模型输入，图片作为图片数据发送，文档作为抽取出的文本发送，工具调用还原为各协议要求的消息；`llm/resolver.py` 按用户所选或默认模型解析服务商，并在模型明确不支持图片时拒绝带图消息；`runtime/reply.py` 执行工具调用循环：模型要求调用工具时执行并记录，再继续调用模型，同一轮里的多个调用并行执行；每次回复最多若干轮且每个工具有调用上限，轮次用尽后不再提供工具以强制作答；之后生成标题。回复为流式：模型思考时产生 `thought` 事件，每次工具调用前产生 `tool_start` 事件，工具完成后产生带有所存条目的 `step` 事件；思考内容只推送给界面显示，不写入对话文件。每次请求的输出额度由平台决定：配置了 `max_output_tokens` 的模型用该值，否则能推理的模型为 16384、其他模型为 4096；服务商因额度高于模型上限而拒绝请求（HTTP 400 且错误中提到额度）时自动退回 4096 重试一次。回复读取模型给出的停止原因，推理用完全部额度而没有写出回答时报错说明原因，而不是笼统地提示没有返回文字。
- `llm/text_to_image.py` 的 `generate_image()` 调用 OpenAI Images 接口，返回 `dict`，其 `data` 列表中每项含 `url` 或 `b64_json`；仅支持 OpenAI 兼容服务商，对 Anthropic 或 Gemini 服务商调用会抛出 `ValueError`。
- `llm/__init__.py` 延迟导入子模块。智能体从 `public.llm` 导入公共函数。

```python
from public.llm import available_models, generate_text, resolve_model

provider, model = resolve_model()
choices = available_models(provider.id)
answer = generate_text(provider.id, model.id, "Explain the role of reference data in MLP training.")
```

`resolve_model(kind="embedding")` 读取默认嵌入模型。图像生成需要显式指定已保存的 Image 模型。

## 后续规划

| 目录 | 职责 |
| --- | --- |
| `runtime` | 在现有文本回复之上实现工具调用循环、流式输出、取消与调用预算 |
| `tools` | 在现有联网工具之上增加智能体的领域工具，以及执行前确认 |
| `contracts` | 在现有 `workspace.py`、`messages.py` 与 `tools.py` 之上补充运行时事件的数据定义 |
| `storage` | 对话与项目已采用文件存储；如需其他通用存储再扩展。领域数据解析不放在此处 |
| `observability` | 日志、调用追踪、模型用量统计与敏感信息脱敏 |
| `ui` | 通用聊天、流式消息、工具调用状态等前端组件 |

共享代码不依赖任何具体智能体。`public` 通过 `config/paths.py` 定位 `workspace/` 中的注册表与前端产物，因此项目需在源码目录内以可编辑方式安装并运行。不同项目的对话、文件和凭据需按项目作用域隔离；共用能力不等于共用用户数据。
