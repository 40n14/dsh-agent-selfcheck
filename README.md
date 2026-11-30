# dsh-agent-selfcheck

[中文](#中文)

A DeepSeek Harness plugin that adds the **agent-selfcheck** skill: a read-only self-check of the instruction files, memory notes, skills, scheduled tasks and settings of the AI agents on your computer (DeepSeek Harness, Claude Code, Codex, Gemini CLI, Cursor, OpenCode, Windsurf, `~/.agents`). It writes a report and changes nothing; fixes are made on copies that you review and replace yourself.

The skill inside (`skill/agent-selfcheck/`) is the same as the GitHub edition: https://github.com/40n14/agent-selfcheck. Requires Python 3.8 or newer.

## Install

**From the plugin market** (DSH's custom plugin indexes are an experimental feature):

1. In DSH open **Plugins**, and under **Experimental plugins** switch on **Custom plugin indexes**.
2. In the **Discover** tab add this index source:
   `https://raw.githubusercontent.com/40n14/dsh-agent-selfcheck/main/index.json`
3. Install **Agent self-check**.

**From a local folder:**

```
git clone https://github.com/40n14/dsh-agent-selfcheck
```

Then in DSH open **Plugins** > **Add plugin** and choose the cloned folder.

**Without the plugin:** copy the skill folder into `~/.dsh/skills/` (or `~/.agents/skills/`). DSH picks it up without a restart.

## Use

Start a session and say "run a self-check". The model scans at the depth you choose and writes a report. The skill was calibrated with DeepSeek flash 1017, so no practice round is run for DeepSeek flash or stronger models; a weaker model asks you first.

## Licence

MIT. See `LICENSE`.

---

## 中文

DeepSeek Harness 插件，加上 **agent-selfcheck** 技能：对这台电脑上各家 AI（DeepSeek Harness、Claude Code、Codex、Gemini CLI、Cursor、OpenCode、Windsurf、`~/.agents`）的说明文件、记忆、技能、定时任务和配置做只读自检，写成报告，什么都不改；修改只在副本上做，由你审核、由你替换。

里面的技能（`skill/agent-selfcheck/`）和 GitHub 版相同：https://github.com/40n14/agent-selfcheck 。需要 Python 3.8 以上。

### 安装

**从插件市场装**（DSH 的自定义插件索引还是实验功能）：

1. 在 DSH 里打开「插件」，在「实验性插件」下打开「自定义插件索引」。
2. 在「发现」页添加这个索引源：
   `https://raw.githubusercontent.com/40n14/dsh-agent-selfcheck/main/index.json`
3. 安装「AI 配置自检」。

**从本地文件夹装：** 先 `git clone https://github.com/40n14/dsh-agent-selfcheck`，再在 DSH 的「插件 → 添加插件」里选这个文件夹。

**不装插件：** 把技能文件夹拷进 `~/.dsh/skills/`（或 `~/.agents/skills/`），DSH 不用重启就能认出来。

### 用法

开一个会话，说「自检」。模型按你选的深度扫描，最后写出报告。这个技能用 DeepSeek flash 1017 校准，DeepSeek flash 和更强的模型不做摸底；更弱的模型会先问你要不要做。

### 许可

MIT，见 `LICENSE`。
