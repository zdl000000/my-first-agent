# tools/search_ddgs.py
"""使用 ddgs 库的搜索工具（新版，真正的网页搜索）"""
from ddgs import DDGS


def web_search(query: str, max_results: int = 3) -> str:
    """使用 DuckDuckGo 网页搜索，返回标题+摘要+链接。"""
    try:
        results = list(DDGS().text(query, max_results=max_results))
    except Exception as e:
        return f"搜索出错：{e}"

    if not results:
        return f"没有找到关于「{query}」的结果"

    lines = []
    for i, r in enumerate(results, 1):
        title = r.get("title", "无标题")
        body = r.get("body", "无摘要")
        href = r.get("href", "")
        lines.append(f"{i}. {title}")
        lines.append(f"   {body}")
        if href:
            lines.append(f"   链接：{href}")
    return "\n".join(lines)
