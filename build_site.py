# -*- coding: utf-8 -*-
"""把看板构建成完整静态站点（可直接放 GitHub Pages），含 PWA 配置。"""
import json
import os
import web_app
from marksix_local import DB_PATH_DEFAULT

# 站点输出目录：项目下的 site/
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "site")
os.makedirs(OUT_DIR, exist_ok=True)

DB_MACAU = "marksix_macau.db"


def main():
    hk_home = _inject_static(web_app.render_home(DB_PATH_DEFAULT, issue_no="", game="hk"))
    macau_home = _inject_static(web_app.render_home(DB_MACAU, issue_no="", game="macau"))
    hk_review = _inject_static(web_app.render_review(DB_PATH_DEFAULT, game="hk"))

    # index.html 默认放香港首页
    _save("index.html", hk_home)
    _save("新澳门预测.html", macau_home)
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

    # 简单说明
    _save("README.md", "# 六合彩预测看板\n\n部署到 GitHub Pages 后即可访问。\n手机浏览器打开 → 添加到主屏幕 → 变 APP。\n")

    print(f"站点已构建到: {OUT_DIR}")
    for f in sorted(os.listdir(OUT_DIR)):
        p = os.path.join(OUT_DIR, f)
        print(f"  {f}  ({os.path.getsize(p)//1024} KB)")


def _inject_static(html: str) -> str:
    html = html.replace('href="/?game=hk"', 'href="index.html"')
    html = html.replace('href="/?game=macau"', 'href="新澳门预测.html"')
    html = html.replace('href="/review?game=hk"', 'href="复盘.html"')
    html = html.replace('href="/review?game=macau"', 'href="复盘.html"')
    # 注入 manifest 引用
    html = html.replace("</head>",
        '<link rel="manifest" href="manifest.json"></head>')
    return html


def _save(name: str, content: str):
    with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    main()
