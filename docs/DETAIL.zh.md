# AI 配置自检

AI 的配置会悄悄变坏：笔记里说「现在」的事几个月前就变了，路径指向删掉的文件夹，两份文件说法不一，每次都要读的文件越攒越大。这个插件加上 **agent-selfcheck** 技能，把这些问题找出来交给你。

## 怎么用

开一个会话，说「自检」（或 run a self-check）。模型会：

1. 列出这台电脑上有哪些 AI；
2. 按你选的深度扫描：只做脚本的检查、再判断带旧日期的句子（默认）、或者每个文件都通读；
3. 写出报告，然后停下。

这个技能用 DeepSeek flash 1017 校准，所以 DeepSeek flash 和更强的模型直接开始，不用测。比它弱、或者拿不准的模型，会先问你要不要用样例文件做两分钟摸底。

## 查什么

DeepSeek Harness（`~/.dsh/AGENTS.md`、技能、配置补丁、定时任务）、Claude Code、Codex、Gemini CLI、Cursor、OpenCode、Windsurf，以及共用的 `~/.agents`，还有你点名的项目文件夹。

## 安全

- 检查什么都不改。脚本只往 `~/.agent-selfcheck` 里写自己的记录。
- 名字里带 `secrets`、`private`、`diary`、`.env`、`credentials`、`sessions` 的一律不打开。
- 修改只在副本上做。你看改前改后的对照，再自己运行替换命令，它会问你三遍；模型被要求永远不运行它。
- 模型读到的内容会发给你用的那个模型，和平常的会话一样。如果这台电脑上放着别家 AI 的私人笔记，用 `--platform` 限定只查哪一家。

## 需要

系统路径上有 Python 3.8 以上（Windows 用 `py`，其他系统用 `python3`），不用装别的东西。

源码和 GitHub 版：https://github.com/40n14/agent-selfcheck（MIT 许可）。
