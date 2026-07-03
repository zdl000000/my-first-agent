# 我的 AI Agent 系统 🤖

一个基于 ReAct（推理+行动）范式的智能助手系统，支持工具调用、多轮对话记忆和任务规划执行。

## 功能特性

| 模式 | 说明 |
|------|------|
| **对话模式** | 直接输入问题，AI 自动判断是否使用工具，保留对话记忆 |
| **规划模式** | 输入 `/plan <任务>`，AI 先制定执行计划，确认后再逐步执行 |

### 内置工具

- 🔍 **网页搜索** — 搜索互联网信息（新闻、事实、最新资讯）
- 🌤 **天气查询** — 查询城市天气（当前为模拟数据）
- 🧮 **数学计算** — 计算数学表达式
- 🕐 **日期时间** — 获取当前日期和时间

## 快速开始

### 1. 环境要求

- Python 3.10+
- 一个 OpenAI 兼容的 API Key（支持 OpenAI、DeepSeek 等）

### 2. 安装

```bash
# 克隆项目
git clone https://github.com/YOUR_USERNAME/YOUR_REPO.git
cd YOUR_REPO

# 安装依赖
pip install -r requirements.txt

# 配置 API Key
cp .env.example .env
# 编辑 .env 文件，填入你的 API Key
```

### 3. 配置

编辑 `.env` 文件：

```ini
OPENAI_API_KEY=sk-your-api-key-here
OPENAI_BASE_URL=https://api.deepseek.com    # 可选，不填则使用 OpenAI
OPENAI_MODEL=deepseek-chat                  # 可选，默认 gpt-4o-mini
```

> **国内用户**：建议使用 DeepSeek 或 API 中转服务，将 `OPENAI_BASE_URL` 设为对应地址即可。

### 4. 运行

```bash
python main.py
```

### 使用方法

```
你：北京今天天气怎样，适合跑步吗？
你：帮我计算 (1234 + 5678) * 3
你：/plan 帮我调研最近 AI 编程工具的发展动态，写一份简要报告
你：/clear          ← 清除对话记忆
你：/help           ← 显示帮助
你：/quit           ← 退出
```

## 项目结构

```
.
├── main.py              # 程序入口
├── config.py            # 配置加载
├── llm.py               # LLM 调用封装
├── agent_loop.py        # ReAct 对话循环
├── planner.py           # 任务规划器
├── executor.py          # 计划执行器
├── tool_registry.py     # 工具注册中心
├── memory/
│   └── short_term.py    # 短期记忆（对话历史管理）
├── tools/
│   ├── search.py        # 网页搜索
│   ├── weather.py       # 天气查询（模拟）
│   ├── calculator.py    # 数学计算
│   └── datetime_tool.py # 日期时间
├── .env.example         # 环境变量模板
├── .gitignore
└── requirements.txt     # Python 依赖
```

## 扩展指南

### 添加新工具

1. 在 `tools/` 目录下创建新文件，实现工具函数
2. 在 `tool_registry.py` 中注册：

```python
from tools.your_tool import your_function

TOOLS = {
    # ... 已有工具 ...
    "your_tool_name": {
        "function": your_function,
        "description": "工具功能描述",
        "parameters": {
            "param_name": "参数说明"
        },
    },
}
```

Agent 会自动识别并使用新工具。

## 许可证

MIT
