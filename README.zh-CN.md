# Academic Lite MCP · 学术检索

[English](https://github.com/senyamiku1101/academic-lite-mcp#readme) · [更新日志](https://github.com/senyamiku1101/academic-lite-mcp/blob/main/CHANGELOG.md) · [反馈问题](https://github.com/senyamiku1101/academic-lite-mcp/issues)

一次检索 OpenAlex 与 Semantic Scholar。相同 DOI 的论文合并为一条，两个数据库的引用数分别保留。先用精简列表筛选，再按需取摘要。

六个工具均为只读，通过本机 stdio 运行。服务不开放 HTTP 端口，不下载 PDF，也不读取你的文献库。

## 快速开始

需要 [uv](https://docs.astral.sh/uv/) 和 Python 3.11+。首次运行可能需要联网下载依赖。

```sh
# 在源码目录内，现在就能用
uvx --from . academic-lite-mcp --version

# 0.2.0 在 PyPI 发布后，无需下载源码
uvx academic-lite-mcp@0.2.0 --version
```

在 MCP 客户端选择「本地命令 / stdio」。命令填 `uvx`，发布后参数填 `academic-lite-mcp@0.2.0`。支持 `mcpServers` 的客户端可参考：

```json
{
  "mcpServers": {
    "academic-lite": {
      "command": "uvx",
      "args": ["academic-lite-mcp@0.2.0"]
    }
  }
}
```

本地调试时把 `args` 改为 `["--from", "项目根目录或 wheel 的绝对路径", "academic-lite-mcp"]`。不要把 `--version` 放入长期运行的连接器，服务正常启动后会等待 MCP 输入，不显示交互菜单。

原有 `python -m academic_lite` 方式仍然可用。从源码方式切换到安装包时，移除旧 `PYTHONPATH`，避免它覆盖安装包。固定版本便于复现；`academic-lite-mcp@latest` 在启动时请求最新版本。更新和回退都需重启对应进程。

## 示例

> 在两个数据库检索 2021–2024 年关于信息检索的论文，先返回 5 篇，不要摘要。再查第一篇带 DOI 的论文摘要，对比两库的引用次数。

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

API 申请入口：[OpenAlex](https://openalex.org/settings/api) · [Semantic Scholar](https://www.semanticscholar.org/product/api)。密钥仅在客户端的环境变量设置中填写。

## 开发与测试

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv build --no-sources
uv run --locked python scripts/check_dist.py
```

本地测试不依赖学术 API 密钥。最后一条命令会在源码目录外启动实际构建的 wheel，检查 MCP 握手、工具发现和无效参数处理。

## 许可

版权所有 © 2026 Zhang Yuhan。本软件按 [MIT 许可证](https://github.com/senyamiku1101/academic-lite-mcp/blob/main/LICENSE) 分发，许可证不涵盖第三方论文或数据。项目独立于两个数据库的运营方。
