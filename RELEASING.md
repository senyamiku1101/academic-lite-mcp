# 发布 Academic Lite MCP

生产项目：`academic-lite-mcp`。源代码与发布产物按 MIT 许可分发。推送分支或 Git 标签不会自动发布。只有从本仓库 `main` 分支手动启动 **Publish to PyPI** 且显式启用 `publish` 的任务会请求发布权限。

## 首次绑定 PyPI

由 PyPI 项目所有者登录 [Publishing](https://pypi.org/manage/account/publishing/)，在 **Add a new pending publisher → GitHub** 设置：

| 字段 | 值 |
| --- | --- |
| PyPI Project Name | `academic-lite-mcp` |
| Owner | `senyamiku1101` |
| Repository name | `academic-lite-mcp` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

首次上传成功后，待生效的绑定会自动转为正式绑定。若已有同名项目，请通过项目管理页的 Publishing 配置，并确认项目确实归你所有。GitHub 环境 `pypi` 应只允许 `main` 部署。不要创建存放 PyPI 令牌的仓库秘密，也不要使用检索 API 密钥发布。

## 发布前检查

1. 更新 `pyproject.toml` 和兼容清单 `package.json` 的版本，补充 `CHANGELOG.md` 和双语示例。如有依赖变更，同步 `requirements.txt`。运行 `uv lock` 并审查锁文件。
2. 在干净的工作树中执行下列命令。将旧发行文件另存到项目外，`dist/` 仅放当前的一份 wheel 和一份源码包。

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv build --no-sources
uv run --locked python scripts/check_dist.py
```

3. 检查提交差异、作者、许可证和分发内容。推送到 `main`，确认 Windows、Linux 均通过。
4. 打开 [Publish to PyPI](https://github.com/senyamiku1101/academic-lite-mcp/actions/workflows/publish.yml)，选择 `main`，填写不带 `v` 的版本号。先不勾选上传，检查本次运行的 `pypi-dist` 文件以及提交。

## 正式上传

确认源码可公开、绑定完成且 `main` 仍指向审核过的提交后，重新手动启动同一工作流，勾选上传。工作流再次执行两平台测试，然后由独立作业将本次构建的两份文件上传。只有该作业具有 OIDC 权限，不检出源码。

核对 [PyPI 项目](https://pypi.org/project/academic-lite-mcp/) 的版本、署名、许可证与文件校验值。在仓库外执行 `uvx --refresh academic-lite-mcp@0.2.0 --version`（替换为实际版本）。确认一致后再标记对应的 Git 版本。

## 出错与回退

- OIDC 绑定失败时核对上面五个字段，特别是文件名与环境名。不要在日志中打印凭据。
- 若已有文件上传成功，先核对 PyPI 现状，不要覆盖、删除或盲目重复发布。PyPI 不允许重复使用同一文件名。
- 如需修复已发布的软件，使用新版本号。使用者可暂时固定到仍可下载的旧版本，或指定本地保留的旧 wheel，再重启 MCP 进程。
