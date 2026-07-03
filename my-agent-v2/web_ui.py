# web_ui.py — AI Agent Web 可视化界面服务
# 不修改任何原始代码，以子类化和独立模块方式复用现有功能

import asyncio
import json
import queue
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from config import load_config
from agent_loop import ReactAgent, _safe_parse
from llm import chat
from planner import make_plan
from tool_registry import execute_tool as run_tool
from executor import _infer_params

# ── 加载配置 ──────────────────────────────────────
load_config()

# 在主线程中预初始化 OpenAI 客户端，避免线程池竞态
from llm import _get_client
_get_client()


# ── 流式 Agent（继承 ReactAgent，不修改原始类） ──
class StreamAgent(ReactAgent):
    """继承 ReactAgent，新增流式运行方法 run_stream()。

    与父类 run() 的区别：
    - 所有 print() 改为 yield 事件字典
    - ask_user 使用 yield/send 协程模式
    - 前端可通过 WebSocket 实时看到中间过程
    """

    def run_stream(self, user_input: str):
        """逐步执行 ReAct 循环，yield 事件字典。

        用法：
            gen = agent.run_stream(input)
            for event in gen:
                if event["type"] == "ask_user":
                    reply = yield event  # gen.send(reply)
                else:
                    yield event

        事件类型：
            step_start   → {"type": "step_start", "step": N, "max": M}
            ai_thought   → {"type": "ai_thought", "content": "..."}
            tool_call    → {"type": "tool_call", "tool": "...", "params": {...}, "thought": "..."}
            tool_result  → {"type": "tool_result", "content": "..."}
            final_answer → {"type": "final_answer", "content": "..."}
            ask_user     → {"type": "ask_user", "question": "..."}
        """
        self._memory.add("user", user_input)

        for step in range(1, self.max_steps + 1):
            yield {"type": "step_start", "step": step, "max": self.max_steps}

            ai_response = chat(self._memory.to_api_format())
            yield {"type": "ai_thought", "content": ai_response}
            self._memory.add("assistant", ai_response)

            decision = _safe_parse(ai_response)
            resp_type = decision.get("type")

            if resp_type == "final_answer":
                content = decision.get("content", "（无内容）")
                yield {"type": "final_answer", "content": content}
                return content

            if resp_type == "tool_call":
                tool_name = decision.get("tool", "")
                params = decision.get("params", {})
                thought = decision.get("thought", "")
                yield {"type": "tool_call", "tool": tool_name,
                       "params": params, "thought": thought}
                result = run_tool(tool_name, params)
                yield {"type": "tool_result", "content": result}
                self._memory.add("user", f"工具 {tool_name} 返回：\n{result}")
                continue

            if resp_type == "ask_user":
                question = decision.get("question", "")
                reply = yield {"type": "ask_user", "question": question}
                self._memory.add("user", reply)
                continue

            return str(decision)

        # 步骤用完，强制收尾
        self._memory.add("user", "已达步骤上限，请立即给出最终答案。")
        final = chat(self._memory.to_api_format())
        parsed = _safe_parse(final)
        answer = parsed.get("content", final)
        self._memory.add("assistant", answer)
        yield {"type": "final_answer", "content": answer}
        return answer


# ── 流式计划执行 ──────────────────────────────────
def execute_plan_stream(plan: dict):
    """逐步执行计划，yield 事件字典。

    事件类型：
        plan_start      → 开始执行计划
        step_start      → 步骤开始
        tool_call       → 调用工具
        tool_result     → 工具返回
        ai_response     → AI 直接处理步骤
        plan_summarizing → 正在汇总结果
        plan_summary    → 最终答案
    """
    goal = plan.get("goal", "未知任务")
    steps = plan.get("steps", [])

    yield {"type": "plan_start", "goal": goal, "total_steps": len(steps)}
    results = []

    for s in steps:
        step_num = s["step"]
        desc = s["description"]
        tool_name = s.get("tool")

        yield {"type": "step_start", "step": step_num,
               "desc": desc, "tool": tool_name, "max": len(steps)}

        if tool_name:
            params = _infer_params(tool_name, desc, goal)
            yield {"type": "tool_call", "tool": tool_name, "params": params}
            result = run_tool(tool_name, params)
            yield {"type": "tool_result", "content": result}
        else:
            result = chat([{
                "role": "user",
                "content": f"请完成这个步骤：{desc}\n（这是任务「{goal}」的一部分）",
            }])
            yield {"type": "ai_response", "content": result}

        results.append(f"步骤{step_num}（{desc}）：\n{result}")

    yield {"type": "plan_summarizing"}
    summary = chat([{
        "role": "user",
        "content": (
            f"你完成了任务：{goal}\n\n"
            f"以下是每个步骤的执行结果：\n"
            f"{'=' * 20}\n"
            + "\n".join(results) +
            f"\n{'=' * 20}\n\n"
            f"请基于以上信息，给出完整、清晰、结构化的最终答案。"
        ),
    }])
    yield {"type": "plan_summary", "content": summary}
    return summary


# ── FastAPI 服务 ──────────────────────────────────
STATIC_DIR = Path(__file__).resolve().parent / "static"
app = FastAPI(title="AI Agent Web 界面")


@app.get("/")
async def root():
    """提供前端页面。"""
    html_path = STATIC_DIR / "index.html"
    if not html_path.exists():
        return HTMLResponse("<h1>index.html 未找到</h1>", status_code=404)
    return HTMLResponse(content=html_path.read_text(encoding="utf-8"))


async def _run_generator(ws: WebSocket, gen, loop: asyncio.AbstractEventLoop):
    """在线程池中运行生成器，事件通过 Queue 传回 WebSocket。"""
    q = queue.Queue()
    answer_q = queue.Queue()

    def _work():
        try:
            event = next(gen)
            while True:
                if event["type"] == "ask_user":
                    q.put(event)
                    reply = answer_q.get(timeout=300)
                    event = gen.send(reply)
                else:
                    q.put(event)
                    if event["type"] in ("final_answer", "plan_summary"):
                        break
                    event = next(gen)
        except StopIteration:
            pass
        except Exception as e:
            q.put({"type": "error", "message": str(e)})
        q.put(None)  # 结束标记

    task = loop.run_in_executor(None, _work)

    while True:
        event = await loop.run_in_executor(None, q.get)
        if event is None:
            break
        await ws.send_json(event)
        if event["type"] == "ask_user":
            resp = await ws.receive_json()
            answer_q.put(resp.get("content", ""))

    await task


@app.websocket("/ws")
async def ws_handler(ws: WebSocket):
    """WebSocket 主处理器。"""
    await ws.accept()
    agent = StreamAgent(max_steps=5)
    loop = asyncio.get_event_loop()

    try:
        while True:
            data = await ws.receive_json()
            action = data.get("action", "chat")

            if action == "chat":
                gen = agent.run_stream(data.get("content", ""))
                await _run_generator(ws, gen, loop)

            elif action == "plan":
                plan = make_plan(data.get("content", ""))
                await ws.send_json({"type": "plan", "plan": plan})

            elif action == "execute_plan":
                gen = execute_plan_stream(data.get("plan", {}))
                await _run_generator(ws, gen, loop)

            elif action == "clear":
                agent.clear_memory()
                await ws.send_json({"type": "cleared"})

    except WebSocketDisconnect:
        pass


if __name__ == "__main__":
    import uvicorn
    print("启动 Web 界面：http://localhost:8000")
    uvicorn.run("web_ui:app", host="0.0.0.0", port=8000, reload=True)
