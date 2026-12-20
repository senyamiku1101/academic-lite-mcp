# Academic Lite MCP

一个通过标准输入输出（stdio）运行的学术检索服务。用六个工具查询 OpenAlex 和 Semantic Scholar，合并重复 DOI，分别保留两库的引用次数。服务只读，不访问本地文献库或 PDF，也不启动 HTTP 端口。

## 在发布前使用本地版本

需要 [uv](https://docs.astral.sh/uv/) 和 Python 3.11+。在项目根目录运行：

```sh
uvx --from . academic-lite-mcp --version
uvx --from . academic-lite-mcp
```

第一条命令打印版本后退出。第二条进入 MCP 协议，等待客户端输入；没有菜单或启动横幅是正常现象。首次使用需要下载依赖，建议先执行版本检查。

**已用 `python -m academic_lite` 接入的用户不必修改配置。** 从源码启动时，更新代码后需重启对应的 MCP 进程；如果有新依赖，请先更新运行环境。

### 在任意 MCP 客户端中使用

选本地命令 / stdio，而不是 URL。注册名称可用 `academic-lite`。使用本地目录时，按顺序将下列内容作为独立参数传入：

| 字段 | 值 |
| --- | --- |
| 命令 | `uvx`（找不到时填其可执行文件的绝对路径） |
| 参数 1 | `--from` |
| 参数 2 | 本项目根目录的绝对路径，或已构建的 `.whl` 文件绝对路径 |
| 参数 3 | `academic-lite-mcp` |
| 环境变量 | `OPENALEX_API_KEY`、`SEMANTIC_SCHOLAR_API_KEY`，在客户端单独填写 |

`--from` 指向绝对路径时不需要额外的工作目录或 `PYTHONPATH`。从旧的源码入口切换到安装包时，请去掉旧 `PYTHONPATH`，以免它覆盖安装包。不要把 `--version` 放进连接器的常驻参数。工具加载策略由客户端决定。

### 发布后的版本选择

只有在维护者确认已将项目发布到 PyPI，并确认项目名和发布者后，才使用下列不带路径的命令。下列版本号仅为示例：

```sh
# 固定版本，适合可重复的研究流程
uvx academic-lite-mcp@0.2.0
# 启动时请求最新可用版本
uvx academic-lite-mcp@latest
# 限定版本范围
uvx --from "academic-lite-mcp>=0.2.0,<0.3.0" academic-lite-mcp
```

更新或回退时需要重新启动服务进程。固定版本不会自动升级。若旧版本仍可安装，可改回其版本号，或直接指定已保存的旧 wheel。切换版本不需要把密钥写入包或命令。

## 工具和示例

| 工具 | 示例参数 | 行为 |
| --- | --- | --- |
| `search_papers` | `{"query":"information retrieval","year":"2021-2024","source":"both","limit":5}` | 按相关性检索；可选 `sort: citations / date` |
| `get_paper` | `{"id":"10.1145/3065386","source":"both"}` | 论文元数据和可用摘要 |
| `get_citations` | `{"id":"W2919115771","direction":"references"}` | `references` 是该文引用的文献；默认 `citations` 是引用该文的论文 |
| `get_related` | `{"id":"W2919115771","limit":3}` | 相关工作或推荐论文 |
| `get_author` | `{"query":"A5108093963","papers":2}` | h 指数、论文数、被引数；可附 0–5 篇论文。姓名查询每库仅返回首位候选，请用作者 ID 核实同名者 |
| `analyze_trends` | `{"query":"information retrieval","year":"2020-2024","group_by":"year"}` | OpenAlex 按 `year / venue / institution / country` 分组；年份从新到旧，其余按数量降序 |

- `source`：`auto` 默认优先 OpenAlex，出错或无结果再查 Semantic Scholar。`openalex` 和 `semantic` 强制单库；`both` 并发查两库。趋势只使用 OpenAlex。指定数据库内部 ID 时用 `auto` 或对应单库。论文双源查询用 DOI；还支持 DOI URL、OpenAlex W 号、Semantic 40 位 ID、`ArXiv:1706.03762` 和 `PMID:…`。
- `limit`：列表默认 5，范围 1–20。`year` 为字符串 `YYYY` 或闭区间 `YYYY-YYYY`。年份分组也受 `limit` 限制，长区间请分段统计。国家和机构可有重叠，分组计数不能直接相加。
- `mode`：列表默认 `compact`，保留标题、第一作者、年份、来源期刊、分库引用数和 DOI（缺失时给内部 ID）。`get_paper` 默认 `standard`，增加作者、链接和可用摘要；`full` 还选取类型、开放链接、参考文献数等，**不是原始 JSON 或全文**。标准/完整模式最多 20/100 位作者、1600/6000 字符摘要；过长输出标注截断。
- 合并按规范化 DOI 去重，不仅凭标题合并。相关性按两库名次交替排列；按引用数排序使用各库可用值的最大值，不将两库次数相加。Semantic 的日期/引用排序仅在相关性前 50 条中重排，结果会标注。若某库失败，查看 `warnings`；全部失败为 MCP 错误，空数组则表示成功但没有匹配记录。
- 每次调用只返回一块紧凑 JSON 文本，避免在 `content` 和 `structuredContent` 中重复传输。程序化客户端可以解析 `content[0].text`。

## 隐私和配额

检索词和标识符会发送至所选服务；自动回退可能把同一查询发给另一个服务。仅将服务商的密钥传给对应服务。请勿把密钥放入源码、命令行、日志、提交或 Issue。匿名请求可能限流，HTTP 429 时可稍后重试或使用自己的额度。小响应在当前进程内缓存 5 分钟，最多 64 条，不落盘。

## 开发与测试

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv build --no-sources
uv run --locked python scripts/check_dist.py
```

单元测试不查询上游数据库，不需要 API Key。最后一步检查源码包和 wheel，并在项目目录外用 `uvx` 启动 wheel 进行真实 stdio 握手。依赖下载可能需要联网。开发环境使用 `uv.lock`；其他客户端通过 PyPI 安装时按项目的依赖范围解析。

源码仓库内的 `CHANGELOG.md` 记录版本变化，`RELEASING.md` 说明如何发布。GitHub 工作流只测试和构建，不上传到 PyPI。
