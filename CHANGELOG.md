# 更新日志

## 0.2.0

- 署名 Zhang Yuhan，采用 MIT 许可证。补齐中英文使用指南与项目链接。
- 增加仅手动触发的 PyPI 可信发布流程。推送和拉取请求只执行测试。
- 支持通过本地源码、wheel 或安装后的 `academic-lite-mcp` 控制台命令启动；新增 `--version`。
- 保持 `python -m academic_lite`、两个 API Key 环境变量、六个工具名及输入输出兼容。
- 统一 Python 包、MCP 握手和上游 User-Agent 使用的版本号。
- 增加依赖锁定、构建产物检查和跨平台 GitHub Actions 测试，不自动发布。

## 0.1.0

- 首个本地版本：双源检索、论文详情、引用关系、相似推荐、作者与 OpenAlex 统计。
- 支持 DOI 去重、来源区分、精简输出、内存缓存和单库失败回退。
