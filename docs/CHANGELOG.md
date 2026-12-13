# 更新日志

## 2026-12-13｜首次开启 AI 润色时绑定所选接口

添加第一套 API 配置后，控制中心过去只切换开关，若未手动改选模型，默认角色仍可能使用原设置。现在开启时将选中的档案、模型和开关一起写入默认角色，密钥继续从档案读取。旧版开关已开、档案缺失时，用户可关闭开关或手动绑定所选配置。

在临时配置中复测了模型列表鉴权失败、单模型接口的保存与刷新、首次开启和本地 CPU 模型流式润色。没有加载个人配置或启动听写、全局按键、剪贴板和桌面输出。未重新打包、发布或重启现有客户端。

## 2026-12-04｜修复控制中心保存字幕失败

控制中心在文件识别完成后漏导入 `ResultHandler`，导致保存时报 `NameError`。已在转写入口补回延迟导入。用同一段 7 秒音频复现错误并验证修复，再通过控制中心的转写服务调用本机 ASR 处理完整视频，生成 79 条可解析、无重叠的 SRT 字幕。此次仅在转写进程内启用 SRT；已打开的桌面窗口需重新启动控制中心以加载修复，桌面按钮操作待验收。

## 2026-11-29｜旧版收尾

用户决定结束 V1 候选验收，发行基线改为桌面快捷方式实际指向的旧版工作区。收尾范围为启动优化、Windows 打包与静态下载官网，详见[旧版收尾计划](plans/2026-11-29-legacy-windows-release.md)。

- 源码基点 `e7cc1e2`。原启动器在创建桌面窗口之前最多轮询 ASR 端口 12 次，每轮有 0.2 秒暂停。旧版界面模块独立导入实测约 5.3 秒，其中 NiceGUI 约 4.5 秒。
- 现在先创建界面进程，随后按原顺序启动服务端和听写客户端。启动顺序回归先复现旧问题再通过，与模型基础测试合计 31 条通过。真实桌面窗口与可听写的冷启动时间待测。
- 旧版 Windows x64 安装候选 `2.6.0` 由源码提交 `eee1bf0` 构建，216.09 MiB，未签名。按用户安装，无 ASR 权重，应用数据默认落在 `%LOCALAPPDATA%\CapsWriter Offline`。制品和验证回执位于本机 `%LOCALAPPDATA%\CapsWriter-Legacy-Release-20261129`，SHA-256 为 `e66fa09b2b67930f0be35db7c3d713390d76f04da33d6e8ab25a0df1c35a2b63`。
- Windows 11 build 26200 隔离实测通过当前用户安装、无模型打开原生窗口、浏览器实际模型路径提交和刷新、错误目录保护、重开后用外部 SenseVoice 识别测试音频、同版本覆盖安装和卸载后配置及测试数据保留。SenseVoice 原文件哈希保持一致。未测试其他 Windows 环境或实体麦克风输入，官网尚未实施。

## 2026-10-27 M1-A 基础架构与当前交接

本节是当前交接；以下 2026-10-25 与版本日志保留为历史记录。状态：客户端实现与限定自测完成，用户待验收。日期为 Asia/Shanghai。

### 用户已确认的范围与产品规则

- 项目进入产品化升级；本轮仅实施统一路径、模型元数据、安装状态及现有调用方适配。Windows 首发，正式安装版不预装模型，首期 SenseVoice 优先。首次安装成功自动启用、后续模型确认切换，以及单任务下载队列/续传/校验/失败恢复/旧模型保护属于后续流程，本轮未实施。
- 保留 Python 配置、旧模型目录和原有数据；不引入新依赖、不改变推理算法或第三方引擎，不推送、上传或部署，不重启业务服务。
- 网页端待讨论建议与已确认规则分开：M1-B/M1-C 的建议见下方接口，不表示实施授权。

### 实现、影响范围与接口

| 文件 | 本轮改动及原因 |
| --- | --- |
| `core/paths.py` | 新增 `AppPaths`、`Layout`、`resolve_paths()`、`get_paths()`；统一资源、用户数据、模型、下载缓存、日志、历史、私有配置、转写及备份路径；解析不创建目录、不迁移数据 |
| `config_server.py` | `ModelPaths.model_dir` 和服务端热词路径接统一路径，保留现有各模型文件名、嵌套结构与 Python 参数配置 |
| `run_app.py`、`web_gui/process_manager.py`、`core/logger.py` | 日志和 PID 目录接统一接口；不改变启动、退出或端口探测策略 |
| `web_gui/config_manager.py`、`web_gui/private_config.py` | 用户配置、私有配置和备份/导出目录接统一路径；保留 AST 读写与原有备份机制 |
| `core/client/output/input_history.py`、`web_gui/transcription_service.py`、`web_gui/transcription_history.py`、`core/ui/modern_overlay/pill_overlay.py` | 历史、转写和浮层配置路径接接口；默认源码/便携地址不变 |
| `core/models/__init__.py`、`catalog.py`、`status.py` | 四类 ASR 元数据、Qwen 旧版/Q4/Q5 独立身份、文件状态检查及旧调用兼容适配器；无下载、引擎初始化或状态标记写入 |
| `core/server/worker/check_model.py` | 使用 `inspect_engine()`；旧模型待验证时允许原流程继续并警告；缺失、部分或损坏时保留原退出/等待策略 |
| `web_gui/app.py` | 复用统一文件列表与状态；明确显示待验证/损坏等状态，保存前重新检查文件；模型目录、日志、热词、备份等入口引用统一路径，资源仍从代码目录读取；无新增页面 |
| `tests/test_model_foundation.py` | 路径、状态、配置模块接线、GUI/服务端适配和本机旧模型只读识别测试 |
| `AGENTS.md` | 当前交接指向本节，状态更新为已确认的产品化 M1-A 范围 |

接口约定：

- 默认源码模式不变；冻结程序默认仍为便携模式。`legacy_root` 保留各原调用方的目录根，包括原有 `internal/` 布局，不擅自修复或搬迁其数据。
- 仅显式 `CAPSWRITER_LAYOUT=installed` 启用安装布局，默认用户根为 `%LOCALAPPDATA%/CapsWriter`；隔离验证可用 `CAPSWRITER_DATA_DIR` 指定绝对路径。`resolve_paths(model_root=...)` 支持显式模型根，未自动写入用户配置。资源和数据根独立，无可用安装根时明确报错，不回退写入程序目录。
- `ModelSpec` 包括模型/引擎 ID、变体、版本、目录、文件、语言、后端、能力、来源、包大小/哈希、许可及布局/软件版本兼容字段。未知版本、许可、解压后单文件哈希保留 `None`；没有据当前用户文件推断可信哈希。
- SenseVoice ZIP 的来源、433798984 字节和 SHA-256 `3948b5761f12db1c01d7a7e596294b43b0316aa5c7a8df77981e78573997dcbb` 于本轮从[上游 Release API](https://api.github.com/repos/HaujetZhao/CapsWriter-Offline/releases/tags/models)核对，仅为包元数据；未下载包、验证内部结构或许可。其他模型未知的资产字段未编造。
- `inspect_model(spec, models_root, verify_hashes=False, ...)` 为只读检查；`inspect_engine(engine_id, ModelPaths)` 保留用户原有逐文件配置路径。目录穿越、越界目录链接、零字节、非普通文件、已知大小/哈希不符及读取错误有明确失败结果。
- 状态为 `not_installed`、`partial`、`pending_verification`、`verified`、`corrupt_or_incompatible`。只有实际读取并匹配所有可信单文件哈希才能 verified；压缩包哈希或所有文件存在都不够。没有写入或信任持久化“已验证”标记。
- `legacy_usable` 仅表示待验证/已验证文件可进入旧加载流程，不保证推理可用。GUI 兼容字段 `installed` 沿用这个含义，完整性必须看 `integrity_verified`。Qwen 旧目录不猜 Q4/Q5，特定变体通过 `variant_identified` 区分是否确认；本轮不实现多变体共存。
- `RuntimeState` 单独定义 stopped/loading/ready/failed，未由文件状态或端口推导。现有诊断区端口即模型就绪的问题仍待后续真实运行状态接线，本轮没有假装修复。
- 复用选择：沿用现有 Python 配置与标准库 pathlib/dataclasses/hashlib，新增窄接口；不引入目录管理库、下载 SDK 或新的完整框架。NiceGUI 测试启动参数已查询 Context7，并核对本机 3.15.0；未升级依赖。

### 本轮验证证据

基点 `master / d122f8454ad7ddfb96590b521e9b15e31fead45e`，初始暂存区为空。本轮交付版本通过 `git log -1 --oneline -- core/paths.py` 定位；仅本轮明确文件独立本地提交。

- `python -B -m unittest tests.test_model_foundation -v`：30/30 通过。覆盖三布局、中文路径、解析不落盘、空/部分/零字节/非文件、真实散列匹配/篡改、未知散列、布局/软件不兼容、目录越界、Qwen 变体不误认，以及真实配置模块在临时安装根的路径一致性。权限拒绝用 mock 注入，不声称做过 Windows ACL 集成测试。
- 本机现存 SenseVoice、Qwen 路径均可只读识别，状态为待验证，未加载引擎、未散列多 GB 真实权重、未变更文件。该可选本机检查在无本地权重的机器允许跳过，临时文件测试不依赖真实模型。
- `python -B -m tests.e2e.test_runner --json-report .agentspec/backups/20261027-m1a/e2e-report.json`：本轮 118/118 通过，退出码 0，约 59.42 秒；范围仍为原有模拟 LLM/配置等分层测试，不替代 ASR 实测。
- 隔离真实浏览器：`python -B .agentspec/backups/20261027-m1a/browser_probe.py` 最终退出码 0。临时安装根、模拟非空模型文件、独立 GUI 测试进程及本机 Chrome/CDP；验证实际浏览器事件发送（8 帧）、Python 配置保存、刷新重读、待验证文案，以及页面打开后损坏模拟权重会阻止保存且不覆盖旧配置。测试 GUI/浏览器已退出，未启动 ASR、未操作现有服务。
- 浏览器探针初次出现切页超时、第二次出现 DOM 尚未建立的读取竞态；修正探针滚动定位与等待后通过。Python/Node Playwright 在本机不可用，未安装，使用已有 Chrome 与 websockets；没有将早期失败算作通过。
- 本轮内存 AST 检查覆盖根 Python 入口、core、web_gui 和新增测试共 306 个文件，无语法错误；`git diff --check` 通过，当前入口/交接的 5 处本地文件链接有效。静态检查及原有改动保护核对见本机证据目录 `.agentspec/backups/20261027-m1a/`；测试报告、截图、原始改动指纹及本轮修改前源码备份仅留本机，不入 Git。

### 兼容限制、验收与下一步

- 本轮保证默认源码/便携路径不迁移；正式安装仅完成路径接口、相关存储接线及隔离 GUI 验证。安装器、初始用户 Python 配置供应、运行时导入用户配置的启动引导和升级迁移尚未实现，不应对日常运行环境设置 installed 模式来代替正式安装。
- 录音/日记写入仍沿用原有相对工作目录策略；完整安装版需要后续统一其运行工作目录/写入根。本轮未改变这些业务数据写入行为。原 Full 包目录拍平、旧 ZIP 排除嵌套模型、发布许可处理等 M0 问题也未在本轮修改。
- 原有 11 项改动（`.gitignore`、README、两个工具脚本删除、未跟踪 build.spec/开发指南/五个测试）逐项核对状态与 SHA-256，保持原样，不暂存、不混入提交。没有移动、重命名或删除真实权重，没有写入原有热词、API Key、历史或备份。
- 验收方法：先运行上述 unittest；查看本机 browser-report.json 与截图，确认保存/刷新/失败分支证据。后续用户自行打开现有控制中心“语音识别与硬件”时，旧模型应显示“待验证（旧模型兼容）”且仍可选择；本轮不代用户启动或重启业务，也不代用户确认验收。
- M1-B 建议复用 `AppPaths.download_cache_dir/models_dir`、目录清单和 `inspect_model()`，实现单任务下载、续传、可信校验、临时区提交与旧模型保护。安装激活策略与变体确认由后续流程负责，本轮未实现自动启用。
- M1-C 建议基于既有接口接首次向导/实际运行就绪状态，并完成安装包、配置初始化、许可与升级验证；硬件推荐需单独确认范围。本轮没有提前实施这些模块。

## 2026-10-25 本地恢复与当前交接

本节为 2026-10-25 历史恢复快照，当前状态以上方 M1-A 交接为准。下方 v2.6 及更早条目为历史版本说明；用户文档不是待办或实施授权。日期均为 Asia/Shanghai。

### 当前范围与阶段

- 目标：维护 Windows 离线听写与桌面控制中心，包括快捷键、浮层、历史、热词、转写、可选 AI 和配置管理。依据 README 与代码恢复现有范围，不将所有可选方向当成已批准需求。
- 本轮明确授权：读取与核对、可恢复的工作区整理、相关验证和只包含本轮文件的本地提交。没有推送、上传、部署或业务服务重启授权。
- 阶段：已完成项目的维护接续，P0 恢复 → P5 有限验证 → P7 文档交付，待用户验收。用户在本轮明确更正：项目已经完成，目前处于维护状态，因此没有业务实施计划或待办；这不是阻塞，也不据此创建新功能任务。没有既有项目交接，当前事实在本节接续。
- 网页端方案：本轮未提供；用户已确认决定：维护状态及本轮恢复与整理边界；客户端事实：以下检查、修改与证据。用户所述项目完成与本轮真实环境未验收分别记录，建议不视为已确认决定。

### Git 与原有改动

恢复基点：项目根 `D:\Project\CapsWriter-Offline-Dev`，分支 `master`，HEAD `3a99d8939b25052291ee4415d4ceeae57dc60b55`；进入本轮时暂存区为空。该提交之后的原有工作区状态独立保留：

- 修改：`.gitignore`、`readme.md`。
- 删除：`tools/build_release_variants.py`、`tools/enhance_small_icon.py`，均在进入本轮前已删除，不是本轮删除成果。
- 未跟踪：`build.spec`、`docs/开发指南.md`、`tests/e2e/test_runner.py`、四个 `test_tier*.py`。没有把这些原有文件纳入本轮提交。

### 已实现与证据边界

- 已阅读启动器 `run_app.py`、配置管理、转写服务/历史、快捷键浮层接线及 WebSocket 连接实现。代码具备服务/客户端/GUI 协调、设置和历史入口、模型配置、热词、文件转写和可选 AI 能力；这是实现存在的证据，不能替代运行验收。
- 历史上已经修改的历史条数限制、默认保留历史和冷启动连接重试在当前代码中仍有实现，不重复开发。此处没有将旧提交信息或历史日志作为本轮测试通过。
- 本轮环境：Windows，Python 3.11.9。已用 `importlib.util.find_spec` 检查 httpx、openai、rich、nicegui、webview、numpy、sounddevice、sherpa_onnx 可发现；未据此宣称模型可加载或环境全量通过。
- 本轮执行 `python -B -m tests.e2e.test_runner --json-report .agentspec/backups/20261025-context-recovery/e2e-report.json`：退出码 0，118/118 通过，约 64.45 秒。使用现有未跟踪测试、回环 HTTP/SSE 模拟服务、临时配置及部分测试辅助实现；覆盖 LLM/上下文等有限范围，不是完整桌面端到端验收。
- 本轮 AST 检查：对 core、web_gui、LLM、tests、tools 和三个启动入口的 310 个 Python 文件进行内存解析，未发现语法错误；不导入业务启动器，不生成字节码。文档检查复核相对链接并处理 URL 编码，不把 `%20` 误判为失效链接。
- 本轮整理校验命令：`python -B .agentspec/backups/20261025-context-recovery/verify_recovery.py`，原有 11 项状态/字节不变、13 份备份哈希一致、27 处本地文档链接有效，无控制字符或语法错误。脚本和 `final-audit.json` 仅留本机；`git diff --check` 通过。本次改动仅涉及文档，不重复运行已通过且未受影响的业务测试。
- 未验证：真实浏览器设置保存/刷新/异常提示、真实模型/麦克风/听写上屏、转写输出、真实 AI 服务、原生窗口行为、打包与用户验收。本轮没有修改网页或业务行为，也没有启动/重启服务。

### 整理与 Skill 可读性

- 根 `AGENTS.md` 原先不存在；新增轻量导航，当前交接映射到本节，沿用现有 CHANGELOG 记录，不复制一套 spec/plan/tasks。
- AgentSpec 核心位于共享 `D:\Project\_expertise\skills\agentspec\SKILL.md`，核心、用户协作习惯、开发流程、技能选择和交接与证据均已实际读取。核心未在当前宿主技能清单单列，使用方式是显式读取，不宣称自动发现或钩子加载已验证。
- `docs` 在技能选择中登记为候选，本机入口 `C:\Users\reina\.agents\skills\docs\SKILL.md` 存在、当前 Codex 清单暴露且已实际读取，用于文档导航；其中其他项目的目录不适用于本项目。`git-workflow` 的 `C:\Users\reina\.cc-switch\skills\git-workflow\SKILL.md` 同样可用且已读取，用于隔离本地提交。可读不等于业务执行效果通过；未安装或启用扩展。缺失时按基础文件/Git 工具降级并说明限制。
- 检查了 docs、代码、运行目录和打包调用关系。当前没有 `doc/`、`.venv/`、`.agentspec/` 既有目录或独立需求素材；没有据名称或年龄删除内容。保留 docs 中的使用说明与历史资料，通过本入口分清用途，不移动它们以免破坏引用。
- 修复 `docs/显卡加速的若干问题.md` 的缺失截图引用，保留历史性能说法并明确未在本轮复测。
- 开发指南中的泛称路径需按代码解读：转写结果是 `web_gui/outputs/`，配置备份/导出是 `web_gui/config_backups/`、`web_gui/config_exports/`。未修改该原有未跟踪指南；指南对两个已删除脚本的描述不构成本轮已核验删除安全的结论。
- 没有从活跃目录移除文件。原有 11 项改动的当前字节（原有删除项保存 HEAD 字节）、两份本轮修改文档的原字节、路径、大小、SHA-256、初始 Git 状态和恢复说明保存在本机 `.agentspec/backups/20261025-context-recovery/`，逐项哈希校验；`manifest.json` 与 `RESTORE.txt` 指明恢复来源。不要整批覆盖后续改动，也不要将 `deleted-head/` 当作原先仍在磁盘的文件。
- 本机 `.git/info/exclude` 增加 `/.agentspec/`，原排除文件已备份，`git check-ignore` 确认生效。快照、日志、测试报告与私有配置不入库、不上传。

### 下一步与验收

1. 用户检查根 AGENTS 的导航及本节事实；确认原有改动仍在。文档验收无需启动服务，预期各相对链接可定位到正确文件，历史与本轮证据分开。
2. 保持维护状态，目前没有业务实施待办。后续按用户报告的具体问题恢复相关代码与证据、最小修复并回归；不为填补计划而新增功能。无需用户补交并不存在的实施计划。
3. 原有未提交整理和五个测试文件如需纳入后续交付，先单独审查其来源、覆盖生产实现的程度及删除项恢复证据，不混入本轮文档提交。
4. 本轮代码版本为上述基点加本轮文档提交；使用 `git log -1 --oneline -- AGENTS.md docs/CHANGELOG.md` 定位交付提交。提交只包含根 AGENTS、本节及缺失图片说明。状态为客户端自检完成、用户未验收，提交不代表用户接受。

## v2.6

- **GPU 预加速**：服务端新配置（默认关闭），适用于 Nvidia 独显，录音开始时主动锁定显存高频率，大幅降低模型转录延迟至 0.1s
- **标点处理优化**：仅对 8 词以内的结果去除末尾标点，长句不再误伤；可通过配置 config_client.py 指定某些程序强制去除标点
- **带延迟的附加回车**：用于同花顺等场景，输入股票名后等待 0.5s 自动回车切换，可在 config_client.py 配置
- **角色功能简化**：角色功能简化为单一开关；默认角色改用 DeepSeek API，方便新用户填入密钥后直接体验
- **ITN 增强**：连续多数字转换更鲁棒
- **活动窗口日志**：每次识别后通过 debug 日志输出当前活动窗口名，方便用户配置 paste_apps
- **标点模型容错**：取消强制检查，加载失败时静默回退，避免启动受阻
- **热词使用体验**：右键菜单点击「热词」直接打开 hot.txt 文件，不再弹窗
- **重启菜单**：托盘右键新增「重启」选项，便于修改配置后快速重启生效
- **集成显卡兼容**：加入调试性配置项，集显出问题时可通过禁用 feature 解决
- **Windows Terminal 适配**：支持隐藏 Windows Terminal 控制台窗口

## v2.5

- **引入 [Qwen3-ASR-1.7B](https://github.com/HaujetZhao/Qwen3-ASR-GGUF)**：140ms 极速推理，准确率夯爆。Decoder Vulkan 加速默认打开，需占 1.6GB 显存。显卡空闲时，会降低显存频率，冷启动转录延迟升至 300ms。若用管理员权限运行 `nvidia-smi -lmc 9000` 锁定显存不降频，实测 RTX5050 转录延迟可降至 100ms
- **集成 Force Aligner**：辅助 Qwen3-ASR 支持时间戳，按需加载、超时释放，仅文件转录时占用资源
- **热词别名**：热词支持用 `|` 分隔定义多个别名，
- **角色别名**：`name` 用 `|` 分隔定义多个别名，解决 ASR 对角色名识别不准的问题
- **移除纠错历史**：热词别名已能覆盖纠错历史的需求，移除 `hot-rectify.txt` 及相关逻辑
- **文件转录支持热词**：文件转录现在也可以使用热词功能
- **语言配置**：`config_client.py` 新增 `language` 选项，支持指定识别目标语言
- **架构重构**：进行了大量重构，方便后续维护
- **日志优化**：只保留一份日志文件

## v2.4

- **改进 [Fun-ASR-Nano-GGUF](https://github.com/HaujetZhao/Fun-ASR-GGUF) 模型，使 Encoder 支持通过 DML 用显卡（独显、集显均可）加速推理，Encoder 和 CTC 默认改为 FP16 精度，以便更好利用显卡算力**，短音频延迟最低可降至 200ms 以内。
  - 若用管理员权限运行 `nvidia-smi -lmc 9000` 锁定显存不降频，实测 RTX5050 转录延迟可降至 100ms
- 服务端 Fun-ASR-Nano 使用单独的热词文件 hot-server.txt ，只具备建议替换性，而客户端的热词具有强制替换性，二者不再混用
- 可以在句子的开头或结尾说「逗号、句号、回车」，自动转换为对应标点符号，支持说连续多个回车。
- Fun-ASR-Nano 加入采样温度，避免极端情况下的因贪婪采样导致的无限复读
- 服务端字母拼写合并处理

## v2.3

- **引入 [Fun-ASR-Nano-GGUF](https://github.com/HaujetZhao/Fun-ASR-GGUF) 模型支持，推理更轻快**
- 重构了大文件转录逻辑，采用异步流式处理
- 优化中英混排空格
- 增强了服务端对异常断连的清理逻辑

## v2.2

- **改进热词检索**：将每个热词的前两个音素作为索引进行匹配，而非只用首音素索引。
- **UDP广播和控制**：支持将结果 UDP 广播，也可以通过 UDP 控制客户端，便于做扩展。
- **Toast窗口编辑**：支持对角色输出的 Toast 窗口内容进行编辑。
- **多快捷键**：支持设置多个听写键，以及鼠标快捷键，通过 pynput 实现。
- **繁体转换**：支持输出繁体中文，通过 zhconv 实现。

## v2.1

- **更强的模型**：内置多种模型可选，速度与准确率大幅提升。
- **更准的 ITN**：重新编写了数字 ITN 逻辑，日期、分数、大写转换更智能。
- **RAG 检索增强**：热词识别不再死板，支持音素级的 fuzzy 匹配，就算发音稍有偏差也能认出。
- **LLM 角色系统**：集成大模型，支持润色、翻译、写作等多种自定义角色。
- **纠错检索**：可记录纠错历史，辅助LLM润色。
- **托盘化运行**：新增托盘图标，可以完全隐藏前台窗口。
- **完善的日志**：全链路日志记录，排查问题不再抓瞎。


## v1.0 

- 通过分段识别和去重，实现了支持无限时长语音的转写
- 客户端支持转写音视频文件为 srt 字幕，只需将音视频文件拖动到客户端 exe 上打开即可

## v0.6 


- 新增日记功能，将每日的录音结果保存在一个 Markdown 文件中
- 新增关键词日记功能，每日的以关键词开头的录音结果会保存在特别的 Markdown 文件中
- 新建录音文件夹的时候，会复制一个 Python 辅助脚本，用于清理没有被 Markdown 文件引用的附件，这样一来，通过编辑 Markdown 日记就可以清理不需要保存的录音
- 新增定义录音文件保存目录
- 默认保存48000采样率高品质录音录音，如果用户安装了 FFmpeg 则保存为 mp3 格式，否则保存为 wav 格式
- 输入方式改为模拟 Ctrl + V 粘贴，粘贴完后恢复剪贴板内容
- 使用 rich 库输出彩色文字，尽量在各种终端达到一致的显示效果

## v0.5 

- 修改热词文件后，不用重启客户端，就可以动态更新热词了。

## v0.4

- 为客户端加入了三种热词功能：中文、英文、自定义
- 改进了对中文数字的搜索，当数字的左侧或者右侧有英文时，就一定会被选中。
- 改进了中英空格排版，能够正常输出 iPhone 4s 这样的词语。


## v0.3 

- 客户端当音频设备名不可 utf-8 解码时，不再闪退
- 客户端添加配置可以编辑修改，要消除识别结果末尾哪些标点
- 客户端添加配置可以修改快捷键
- 客户端添加配置可以修改快捷键触发的时间阈值
- 客户端连接中断会自动进行重试
- 客户端提示当前所用的快捷键
- 服务端对识别结果，中英文混排进行空格校正
- 当地址无法被绑定时提示问题，而不是直接闪退


## 起源

**2020年10月**，因手机上的语音输入法很好用，但电脑上却没有足够好用的语音输入法，我手写了一个工具 **[CapsWriter](https://github.com/HaujetZhao/CapsWriter)**，通过长按大写锁定键录音，松开后，调用阿里云的一句话识别 API，识别后上屏。12月的时候，还加入图形化界面。但当时大学宿舍的校园网经常抽风，没有稳定的网络环境，转录延迟飘忽不定。有时候说完话了，等了好几秒，才发现 WiFi 没有连接，毁心态。但是当时并没有识别率能满足要求的离线中文 ASR 模型。

后来 Whisper 发布，中文识别率确实不错，但是模型延迟很高，无法满足本地语音输入。

到了**2023年5月**，在B站看到了 [极客湾](https://space.bilibili.com/25876945) 的视频 [我们做了个能对话的AI派蒙，免费给大家玩！](https://www.bilibili.com/video/BV1bm4y117ba/) ，他们实现的效果非常好，其中提到 ASR 模型用了阿里 [FunASR](https://github.com/modelscope/FunASR) 团队发布的开源 [Paraformer](https://www.modelscope.cn/models/iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8358-tensorflow1) 模型，于是就拿来测试了下，果然识别准确率很棒、延迟超低，于是弃坑 **[CapsWriter](https://github.com/HaujetZhao/CapsWriter)** ，立马新开了 **[CapsWriter-Offline](https://github.com/HaujetZhao/CapsWriter-Offline)** ，用 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 调用 Paraformer 进行转录，效果非常好。

**2025年12月09日**，我看到阿里 [FunASR](https://github.com/modelscope/FunASR) 团队开源了 [Fun-ASR-Nano](https://www.modelscope.cn/models/FunAudioLLM/Fun-ASR-Nano-2512) 模型，拿来一测，果然准确率又上一个台阶，在 sherpa_onnx 支持后，我赶紧更新了 CapsWriter-Offline v2.1，一次性加入了 SenseVoice-Small 和 Fun-ASR-Nano 模型的支持。但问题是当时 sherpa_onnx 是用 ONNX 实现的 Fun-ASR-Nano，速度有些慢。

我研究了 Fun-ASR-Nano 的架构，发现它的 Decoder 是 LLM 架构，而推理 LLM 最快的是 [LLama.cpp](https://github.com/ggml-org/llama.cpp) 。随后实现了 [Fun-ASR-GGUF](https://github.com/HaujetZhao/Fun-ASR-GGUF)，用 onnx 和 gguf 格式混合运行 Fun-ASR-Nano，并用 [LLama.cpp](https://github.com/ggml-org/llama.cpp) 加速它的 LLM Decoder 部分，在我的笔记本上实现了最快的推理速度：

| 设备 | RTF |
|------|-----|
| GPU RTX5050  | 0.025 |
| CPU U9-285H  | 0.1 |

**2026年01月21日**，[Qwen3-TTS](https://www.modelscope.cn/collections/Qwen/Qwen3-TTS) 开源发布了，生成效果极其优异，让我特别想要，但官方版本推理速度很慢，于是基于 [Fun-ASR-GGUF](https://github.com/HaujetZhao/Fun-ASR-GGUF) 的加速推理经验，又实现了 [Qwen3-TTS-GGUF](https://github.com/HaujetZhao/Qwen3-TTS-GGUF) ，也是用 [LLama.cpp](https://github.com/ggml-org/llama.cpp) 加速它的 LLM Decoder 部分。

**2026年01月28日**，间隔没几天，[Qwen3-ASR](https://www.modelscope.cn/collections/Qwen/Qwen3-ASR) 开源发布了，本来没抱太大预期的，但下载 1.7B 一测后，又给我震惊了，准确率竟比 Fun-ASR-Nano 还上一个台阶，能吊打闭源模型！于是在 [Qwen3-TTS-GGUF](https://github.com/HaujetZhao/Qwen3-TTS-GGUF) 经验的帮助下，我马不停蹄地实现了 [Qwen3-ASR-GGUF](https://github.com/HaujetZhao/Qwen3-ASR-GGUF) 加速推理，实现了最快的推理速度：

| 设备 | RTF |
|------|-----|
| GPU RTX5050  | 0.05 |
| CPU U9-285H  | 0.2 |

这就是 CapsWriter-Offline 大致的来路。总体就是这几个组件：

- 模型推理
- 热词替换
- 按键监听与录音

当前主要提供 Windows 打包，是因为本项目目前围绕 Windows 桌面听写、快捷键监听和托盘控制进行适配；其他系统需要根据各自的输入法、全局快捷键和桌面通知机制做额外调整。
