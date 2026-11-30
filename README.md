# dsh-agent-selfcheck

[中文](#中文)

A DeepSeek Harness plugin that adds the **agent-selfcheck** skill — a read-only self-check of the instruction files, memory notes, skills, scheduled tasks, and settings of the AI agents on this computer (DeepSeek Harness, Claude Code, Codex, Gemini CLI, Cursor, OpenCode, Windsurf, `~/.agents`). The check produces a report without modifying any existing files; all proposed fixes are written to copies for the user to review and apply manually.

The skill included in this plugin (`skill/agent-selfcheck/`) is identical to the GitHub edition: https://github.com/40n14/agent-selfcheck. Requires Python 3.8 or newer.

## Install

**From the plugin market** (DSH's custom plugin indexes are an experimental feature):

1. In DSH, open **Plugins** and enable **Custom plugin indexes** under **Experimental plugins**.
2. In the **Discover** tab, add the following index source:
   `https://raw.githubusercontent.com/40n14/dsh-agent-selfcheck/main/index.json`
3. Install **Agent self-check**.

**From a local folder:**

```
git clone https://github.com/40n14/dsh-agent-selfcheck
```

In DSH, open **Plugins** > **Add plugin** and select the cloned folder.

**Without the plugin:** Copy the skill folder to `~/.dsh/skills/` (or `~/.agents/skills/`). DSH recognizes it without a restart.

## Use

Start a session and ask the model to run a self-check. It scans the configuration at the depth you choose and writes a report. The skill was calibrated with DeepSeek flash 1017; DeepSeek flash and stronger models proceed without a practice round, while a weaker model will ask whether to run one first.

## Licence

MIT. See `LICENSE`.

---

## 中文

DeepSeek Harness 插件，提供 **agent-selfcheck** 技能：对本机各 AI 助手（DeepSeek Harness、Claude Code、Codex、Gemini CLI、Cursor、OpenCode、Windsurf、`~/.agents`）的说明文件、记忆笔记、技能、定时任务和配置进行只读自检，生成报告，不修改任何现有文件；所有修改建议均写入副本，由用户审核后自行替换。

插件中包含的技能（`skill/agent-selfcheck/`）与 GitHub 版本相同：https://github.com/40n14/agent-selfcheck 。需要 Python 3.8 及以上版本。

### 安装

**从插件市场安装**（DSH 的自定义插件索引目前为实验性功能）：

1. 在 DSH 中打开「插件」，在「实验性插件」下启用「自定义插件索引」。
2. 在「发现」页添加以下索引源：
   `https://raw.githubusercontent.com/40n14/dsh-agent-selfcheck/main/index.json`
3. 安装「AI 配置自检」。

**从本地文件夹安装：** 先执行 `git clone https://github.com/40n14/dsh-agent-selfcheck`，然后在 DSH 中通过「插件」>「添加插件」选择该文件夹。

**不安装插件：** 将技能文件夹复制到 `~/.dsh/skills/`（或 `~/.agents/skills/`），DSH 无需重启即可识别。

### 用法

开始一个会话，要求模型执行自检。模型按所选深度扫描配置，完成后输出报告。该技能以 DeepSeek flash 1017 校准；DeepSeek flash 及更强的模型直接开始，无需摸底测试；较弱的模型会先询问是否进行摸底。

### 许可

MIT，见 `LICENSE`。
