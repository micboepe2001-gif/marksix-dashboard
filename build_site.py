# -*- coding: utf-8 -*-
"""把看板构建成静态站点（放 GitHub Pages 可访问），支持前端切换期数查看。"""
import json
import os
import re

import web_app
from marksix_local import DB_PATH_DEFAULT, connect_db, get_draw_issues_desc, init_db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "site")
os.makedirs(OUT_DIR, exist_ok=True)

DB_MACAU = "marksix_macau.db"

# 静态页最多可回看多少期（控制网页体积，太大手机加载会慢）
MAX_ISSUES = 60


def main():
    _build_game(DB_PATH_DEFAULT, "hk", "index.html")
    _build_game(DB_MACAU, "macau", "新澳门预测.html")

    hk_review = _inject_static(web_app.render_review(DB_PATH_DEFAULT, game="hk"), "复盘.html")
    _save("复盘.html", hk_review)

    # PWA 配置（让手机可"添加到主屏幕"）
    _save("manifest.json", json.dumps({
        "name": "六合彩预测看板",
        "short_name": "六合彩",
        "start_url": "index.html",
        "display": "standalone",
        "background_color": "#0d1117",
        "theme_color": "#3ddc97",
        "icons": []
    }, ensure_ascii=False, indent=2))

    _save("README.md", "# 六合彩预测看板\n\n部署到 GitHub Pages 后即可访问。\n手机浏览器打开 → 添加到主屏幕 → 变 APP。\n")

    print(f"站点已构建到: {OUT_DIR}")
    for f in sorted(os.listdir(OUT_DIR)):
        p = os.path.join(OUT_DIR, f)
        print(f"  {f}  ({os.path.getsize(p) // 1024} KB)")


def _build_game(db_path: str, game: str, out_name: str):
    """生成一个彩种的静态页：默认显示最新期，并把各期数据内嵌供 JS 切换。"""
    conn = connect_db(db_path)
    init_db(conn)
    issues = get_draw_issues_desc(conn, limit=MAX_ISSUES)
    conn.close()
    if not issues:
        _save(out_name, _inject_static(web_app.render_home(db_path, game=game), out_name))
        return

    default_issue = issues[0]
    # 主页面（默认显示最新一期）
    page = web_app.render_home(db_path, issue_no=default_issue, game=game, static_mode=True)

    # 各期数据片段
    snippets = {}
    for issue in issues:
        full = web_app.render_home(db_path, issue_no=issue, game=game, static_mode=True)
        snippet = _extract_body(full)
        snippet = _normalize_select(snippet, issues, issue)
        snippets[issue] = snippet

    payload = json.dumps(snippets, ensure_ascii=False).replace("</", "<\\/")
    inject = (
        '<script type="application/json" id="issue-data">' + payload + "</script>"
        "<script>\n"
        "var ISSUE_DATA = JSON.parse(document.getElementById('issue-data').textContent);\n"
        "function showIssue(v){ if(ISSUE_DATA[v]){ document.getElementById('main-content').innerHTML = ISSUE_DATA[v]; } }\n"
        "</script>\n"
    )
    page = page.replace("</body>", inject + "</body>")
    page = _inject_static(page, out_name)
    _save(out_name, page)


def _extract_body(body_html: str) -> str:
    start_tag = "<!--MSX-BODY-START-->"
    end_tag = "<!--MSX-BODY-END-->"
    s = body_html.find(start_tag)
    e = body_html.find(end_tag)
    if s < 0 or e < 0:
        return body_html
    return body_html[s + len(start_tag):e]


def _normalize_select(snippet: str, issues, current: str) -> str:
    """把片段里的下拉选项统一成本页可查询的期数列表。"""
    opts = "".join(
        "<option value='%s'%s>%s</option>" % (i, " selected" if i == current else "", i)
        for i in issues
    )

    def _repl(m):
        return m.group(1) + opts + m.group(2)

    return re.sub(
        r"(<select onchange=\"showIssue\(this\.value\)\">).*?(</select>)",
        _repl,
        snippet,
        count=1,
        flags=re.S,
    )


def _inject_static(html: str, page_name: str = "index.html") -> str:
    html = html.replace('href="/?game=hk"', 'href="index.html"')
    html = html.replace('href="/?game=macau"', 'href="新澳门预测.html"')
    html = html.replace('href="/review?game=hk"', 'href="复盘.html"')
    html = html.replace('href="/review?game=macau"', 'href="复盘.html"')
    # 兼容旧模板可能残留的表单提交
    html = html.replace("action='/'", "action='%s'" % page_name)
    html = html.replace('action="/review"', "action='复盘.html'")
    html = html.replace("</head>", '<link rel="manifest" href="manifest.json"></head>')
    return html


def _save(name: str, content: str):
    with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    main()
