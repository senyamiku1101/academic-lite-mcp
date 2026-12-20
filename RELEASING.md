# 维护者发布清单

本项目使用 Git 管理版本、GitHub 运行检查、PyPI 分发，三者互相独立。**本地构建和推送 Git 标签都不会触发 PyPI 发布。**

## 1. 首次公开之前

- 确认代码、图标和文档有权公开，选择合适的许可证并更新分发元数据。没有明确许可前保持仓库私有。
- 核对 PyPI 项目名 `academic-lite-mcp` 可用且归属正确。查询不到不等于已经保留；若改名，请同步调整命令、测试与文档。
- 使用自己的 GitHub 账户建立仓库。只提交审核过的源码、文档、工作流、测试和 `uv.lock`。检查 `git status --short` 与 `git diff --cached`，不要上传本地密钥、缓存或虚拟环境。
- 配置 PyPI 账户和双因素认证。发布凭据与 OpenAlex / Semantic Scholar 的检索密钥无关，不要写入仓库、命令参数或 MCP 客户端。

## 2. 每个版本

1. 在 `pyproject.toml` 设置新版本，同步仓库内兼容用的私有 `package.json` 版本号。补充 `CHANGELOG.md`。若修改依赖，同步 `requirements.txt`，运行 `uv lock` 并审查锁文件变化。
2. 在干净的工作树执行以下检查，确保 `dist/` 只有本次的一份源码包和一份 wheel。保留旧 wheel 时应另存到仓库外。

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv build --no-sources
uv run --locked python scripts/check_dist.py
```

3. 检查 GitHub Actions 的 Windows 与 Linux 结果。人工审查发布说明、包内容和工具定义变化，并记录发布提交对应的 Git 标签（例如 `v0.2.0`）。
4. **仅在确认发布时**，在可信终端通过 `uv publish` 发布上一步检查过的两个文件。显式列出两个文件路径，不要通配上传旧版本。凭据通过安全的交互输入或受保护的发布环境提供。

```sh
# 示例：需替换为本次确切文件名，未获确认时不要运行
uv publish dist/academic_lite_mcp-0.2.0.tar.gz dist/academic_lite_mcp-0.2.0-py3-none-any.whl
```

5. 发布成功后在仓库外运行 `uvx --refresh academic-lite-mcp@0.2.0 --version`（替换实际版本），核对 PyPI 页面、版本和 MCP 工具列表。

## 3. 升级和回退

PyPI 上相同文件名不能覆盖。修复已发布版本请使用新版本号。出现回归时可让用户临时固定上个可用版本或本地旧 wheel，并重启 MCP 进程。不要依赖删除旧版本来回滚。更改工具名、默认值、返回格式、凭据名称时应说明兼容影响和迁移方式。
