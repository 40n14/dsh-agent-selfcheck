# AI 配置自检

AI 助手的配置容易在无人察觉的情况下劣化：笔记中标注"现在"的内容可能早已过时，路径指向已删除的文件夹，多份文件之间说法矛盾，每次会话都要加载的文件不断膨胀。本插件提供 **agent-selfcheck** 技能，用于发现上述问题并以报告形式呈现。

## 用法

开始一个会话，说"自检"（或 run a self-check）。模型将：

1. 列出本机检测到的 AI 助手；
2. 按所选深度扫描配置：仅执行脚本检查项、同时评估带旧日期的条目（默认），或通读所有文件；
3. 输出报告后停止。

该技能以 DeepSeek flash 1017 校准。DeepSeek flash 及更强的模型直接开始，无需摸底测试。较弱或无法确认能力的模型会先询问是否用样例文件进行约两分钟的摸底测试。

## 检查范围

DeepSeek Harness（`~/.dsh/AGENTS.md`、技能、配置补丁、定时任务）、Claude Code、Codex、Gemini CLI、Cursor、OpenCode、Windsurf，以及共用的 `~/.agents` 文件夹和用户指定的项目文件夹。

## 安全性

- 检查过程不修改任何现有文件。脚本仅在 `~/.agent-selfcheck` 下写入自身记录。
- 名称中包含 `secrets`、`private`、`diary`、`.env`、`credentials`、`sessions` 的文件和文件夹一律不会被读取。
- 修改建议写入副本。用户查看修改前后的对照，自行执行替换命令；该命令要求三次确认。模型被明确指示不得执行该命令。
- 检查过程中模型读取的内容将发送至当前使用的模型，与正常会话一致。若本机存有其他 AI 助手的私有笔记，可通过 `--platform` 参数限定检查范围。

## 环境要求

系统 PATH 中需有 Python 3.8 及以上版本（Windows 上为 `py`，其他系统为 `python3`）。无需安装额外的包。

源码及 GitHub 版本：https://github.com/40n14/agent-selfcheck（MIT 许可）。
