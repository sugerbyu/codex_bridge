<p align="center">
  <img src="assets/logo.png" alt="Codex Bridge Logo" width="128" />
</p>

# Codex Bridge

一个轻量的 Antigravity 插件，用于在本机打通 **Antigravity ↔ Codex（CLI / 桌面端共享会话）** 的双向协作。

## 包含内容

- **`skills/codex-bridge/SKILL.md`**：指导 Agent 何时以及如何调用本机 Codex，内置防拖延/防报告腔的调度规范（臃肿会话切换、`--crisp` 硬约束、硬件参数与实机产物二次核验）。
- **`skills/codex-bridge/scripts/codex_bridge.py`**：零依赖 Python 3 辅助脚本，支持：
  - `list`：列出最近的 Codex 会话（UUID、时间、日志体积与 `>= 2 MB` 臃肿预警、工作目录、最新消息摘要）。
  - `send`：通过 `codex queue` 向指定会话（支持 `codex://threads/<ID>`）追加消息，支持 `--crisp` 自动附加防拖延执行约束，可选 `--wait` 轮询等待并读回新回复。
  - `read`：读取指定会话 `rollout-*.jsonl` 中最近的 user / assistant 消息（展示日志体积预警并默认过滤上下文噪声标签）。
  - `exec`：通过 `codex exec` 非交互式下发独立任务（默认 `-m gpt-6.2-sol`，支持 `--crisp`、自定义模型与沙盒模式）。
  - `archive` / `unarchive`：批量归档或恢复 Codex 会话（直接兼容 `codex://threads/<ID>` 链接，完全可逆）。

## 使用前提

- 本机已安装 `codex` CLI 并完成登录（与桌面端共用 `~/.codex`）。
- 仅使用 Python 3 标准库，无需额外安装依赖。

## 管理插件

在 Antigravity 中打开 **Customizations → Installed**，找到 **Codex Bridge** 即可查看或启停。
