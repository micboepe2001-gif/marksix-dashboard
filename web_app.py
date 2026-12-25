#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from marksix_local import (
    DB_PATH_DEFAULT,
    STRATEGY_LABELS,
    connect_db,
    generate_predictions,
    get_draw_issues_desc,
    get_latest_draw,
    get_pending_runs,
    get_picks_for_run,
    get_pool_numbers_for_run,
    get_recent_reviews,
    get_reviewed_runs_for_issue,
    get_review_stats,
    init_db,
)


def _fmt_num(n: int) -> str:
    return str(n).zfill(2)


def _pool_line(
    label: str,
    nums: list[int],
    winning_main: set[int] | None = None,
    hit_count: int | None = None,
    hit_rate: float | None = None,
    special: int | None = None,
    special_text: str | None = None,
    matched_text: str | None = None,
) -> str:
    chips = []
    for n in nums:
        cls = "pool-num pool-hit" if winning_main and int(n) in winning_main else "pool-num"
        chips.append(f"<span class='{cls}'>{_fmt_num(int(n))}</span>")
    tail = ""
    if special is not None:
        tail += f" <span class='pool-meta'>｜ 特别号 {_fmt_num(int(special))}</span>"
    if hit_count is not None:
        tail += f" <span class='pool-meta'>｜ 命中数：{hit_count}/6"
        if matched_text:
            tail += f" {html.escape(matched_text)}"
        tail += "</span>"
    if hit_rate is not None:
        tail += f" <span class='pool-meta'>｜ 命中率：{hit_rate*100:.2f}%</span>"
    if special_text:
        tail += f" <span class='pool-meta'>｜ 特别号码：{html.escape(special_text)}</span>"
    return f"<div class='pool-row'><span class='pool-label'>{html.escape(label)}：</span>{''.join(chips)}{tail}</div>"


def _layout(title: str, body: str, game: str = "hk", static_mode: bool = False) -> str:
    tab_hk = 'style="background:var(--accent);color:#06281c"' if game == "hk" else ""
    tab_macau = 'style="background:var(--accent2);color:#061628"' if game == "macau" else ""
    if static_mode:
        link_hk = "index.html"
        link_macau = "新澳门预测.html"
        link_review = "复盘.html"
    else:
        link_hk = "/?game=hk"
        link_macau = "/?game=macau"
        link_review = f"/review?game={game}"
    return f"""<!doctype html>
<html lang=\"zh-HK\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      --bg:#0d1117; --bg2:#161b22; --card:#1c2333; --card2:#232c42; --line:#303b54;
      --text:#e8ecf4; --muted:#8b96ad; --accent:#3ddc97; --accent2:#5b9dff;
      --hit:#ffcf5c; --hit-special:#ff5c7a; --gold:#f5c15c;
    }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:'PingFang SC','Microsoft YaHei',-apple-system,sans-serif; background:var(--bg); color:var(--text); min-height:100vh; }}
    .wrap {{ max-width:1180px; margin:0 auto; padding:28px 18px 60px; }}
    .top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:22px; padding-bottom:16px; border-bottom:1px solid var(--line); }}
    .top h2 {{ margin:0; font-size:26px; letter-spacing:1px; }}
    .top h2 b {{ color:var(--accent); }}
    .tabs a {{ margin-left:18px; color:var(--accent2); text-decoration:none; font-weight:600; font-size:15px; padding:6px 14px; border-radius:8px; }}
    .tabs a:hover {{ background:var(--card2); }}
    .card {{ background:linear-gradient(180deg,var(--card),var(--bg2)); border:1px solid var(--line); border-radius:16px; padding:20px 22px; margin-bottom:16px; box-shadow:0 6px 20px rgba(0,0,0,.35); }}
    .card-head {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(320px,1fr)); gap:16px; }}
    .stack {{ display:flex; flex-direction:column; gap:16px; }}
    .ball {{ display:inline-flex; width:40px; height:40px; border-radius:50%; background:radial-gradient(circle at 30% 30%,#4aa3ff,#1d5fbf); color:#fff; align-items:center; justify-content:center; margin:0 6px 8px 0; font-weight:800; font-size:17px; box-shadow:0 3px 8px rgba(0,0,0,.4); }}
    .ball.special {{ background:radial-gradient(circle at 30% 30%,#ff7a95,#c02444); outline:3px solid var(--gold); outline-offset:2px; }}
    .ball.hit {{ background:radial-gradient(circle at 30% 30%,#ffd76e,#c8920a); color:#3a2700; }}
    .ball.hit-special {{ background:radial-gradient(circle at 30% 30%,#ff8aa5,#c02444); }}
    .muted {{ color:var(--muted); font-size:13px; }}
    .pool-row {{ margin-top:8px; font-size:15px; color:var(--text); line-height:1.9; }}
    .pool-label {{ color:var(--gold); font-weight:700; margin-right:6px; }}
    .pool-num {{ display:inline-block; min-width:30px; padding:1px 6px; border-radius:6px; background:#2b3550; text-align:center; margin:2px 4px 2px 0; font-weight:700; font-size:14px; }}
    .pool-hit {{ background:#ffcf5c; color:#3a2700; }}
    .pool-meta {{ color:var(--muted); font-size:13px; }}
    table {{ width:100%; border-collapse:collapse; background:transparent; }}
    th, td {{ padding:11px 10px; border-bottom:1px solid var(--line); text-align:left; font-size:14px; }}
    th {{ color:var(--gold); font-size:13px; }}
    tr:hover td {{ background:rgba(91,157,255,.06); }}
    .picker {{ display:flex; align-items:center; gap:14px; flex-wrap:wrap; }}
    .picker select, .picker button {{ font-size:18px; padding:8px 16px; border:1px solid var(--line); border-radius:10px; background:var(--card2); color:var(--text); }}
    .picker button {{ background:var(--accent); color:#06281c; font-weight:800; cursor:pointer; border:none; }}
    .picker label {{ font-size:20px; font-weight:800; }}
    .copy-btn {{ background:var(--accent); color:#06281c; border:none; border-radius:10px; padding:8px 16px; font-size:14px; font-weight:800; cursor:pointer; transition:.15s; }}
    .copy-btn:hover {{ filter:brightness(1.1); }}
    .copy-btn.copied {{ background:var(--gold); }}
    .big-num {{ font-size:22px; font-weight:800; }}
    .section-title {{ font-size:18px; font-weight:800; color:var(--accent); margin:26px 0 14px; }}
    @media (max-width: 768px) {{
      .top h2 {{ font-size:20px; }}
      .ball {{ width:34px; height:34px; font-size:15px; }}
    }}
  </style>
</head>
<body>
  <div class=\"wrap\">
    <div class=\"top\">
      <h2>🎯 <b>六合彩</b> 本地预测看板</h2>
      <div class=\"tabs\">
        <a href=\"{link_hk}\" {tab_hk}>🇭🇰 香港</a>
        <a href=\"{link_macau}\" {tab_macau}>🇲🇴 新澳门</a>
        <a href=\"{link_review}\">复盘</a>
      </div>
    </div>
    <div id="main-content"><!--MSX-BODY-START-->{body}<!--MSX-BODY-END--></div>
  </div>
  <script>
    function copyText(btn, text) {{
      navigator.clipboard.writeText(text).then(() => {{
        var old = btn.textContent;
        btn.textContent = '已复制 ✓';
        btn.classList.add('copied');
        setTimeout(() => {{ btn.textContent = old; btn.classList.remove('copied'); }}, 1500);
      }});
    }}
  </script>
</body>
</html>"""


def render_home(db_path: str, issue_no: str = "", game: str = "hk", static_mode: bool = False) -> str:
    conn = connect_db(db_path)
    init_db(conn)
    latest = get_latest_draw(conn)
    if latest:
        # Ensure next issue always has full strategy set (including pattern_mined_v1).
        try:
            generate_predictions(conn)
        except Exception:
            pass
    issues = get_draw_issues_desc(conn, limit=400)
    selected_issue = issue_no if issue_no in issues else (issues[0] if issues else "")

    selected_draw = None
    if selected_issue:
        selected_draw = conn.execute(
            "SELECT issue_no, draw_date, numbers_json, special_number FROM draws WHERE issue_no = ?",
            (selected_issue,),
        ).fetchone()
    selected_runs = (
        conn.execute(
            """
            SELECT
              id, issue_no, strategy, status,
              hit_count, hit_rate,
              hit_count_10, hit_rate_10,
              hit_count_14, hit_rate_14,
              hit_count_20, hit_rate_20,
              COALESCE(special_hit, 0) AS special_hit
            FROM prediction_runs
            WHERE issue_no = ?
            ORDER BY strategy ASC
            """,
            (selected_issue,),
        ).fetchall()
        if selected_issue
        else []
    )
    pending_all = get_pending_runs(conn, limit=40)
    next_issue = str(pending_all[0]["issue_no"]) if pending_all else ""
    next_runs = [r for r in pending_all if str(r["issue_no"]) == next_issue]

    latest_html = "<p class='muted'>暂无开奖数据</p>"
    if latest:
        nums = json.loads(latest["numbers_json"])
        latest_html = (
            f"<div class='card'><div><b>最新开奖:</b> {html.escape(latest['issue_no'])} {html.escape(latest['draw_date'])}</div>"
            f"<div style='margin-top:8px'>"
            + "".join(f"<span class='ball'>{_fmt_num(int(n))}</span>" for n in nums)
            + f"<span class='ball special'>{_fmt_num(int(latest['special_number']))}</span>"
            + "</div><div class='muted'>最后一个红球为特别号</div></div>"
        )

    options_html = "".join(
        f"<option value='{html.escape(i)}' {'selected' if i == selected_issue else ''}>{html.escape(i)}</option>"
        for i in issues
    )
    if static_mode:
        picker_html = (
            "<div class='card'><div class='picker'>"
            "<label>选择开奖期数：</label>"
            f"<select onchange=\"showIssue(this.value)\">{options_html}</select>"
            "</div></div>"
        )
    else:
        picker_html = (
            f"<div class='card'><form method='get' action='/?game={game}' class='picker'>"
            "<label>选择开奖期数：</label>"
            f"<select name='issue'>{options_html}</select>"
            "<button type='submit'>查看</button>"
            "</form></div>"
        )

    draw_html = "<div class='card'>暂无该期开奖数据</div>"
    winning_main: set[int] = set()
    winning_special: int | None = None
    selected_date_text = ""
    selected_is_latest = bool(latest and selected_issue and str(latest["issue_no"]) == str(selected_issue))
    if selected_is_latest:
        latest_html = ""
    if selected_draw:
        nums = [int(n) for n in json.loads(selected_draw["numbers_json"])]
        winning_main = set(nums)
        winning_special = int(selected_draw["special_number"])
        selected_date_text = str(selected_draw["draw_date"])
        balls = "".join(f"<span class='ball'>{_fmt_num(n)}</span>" for n in nums)
        draw_html = (
            f"<div class='card'><b>开奖期号:</b> {html.escape(selected_draw['issue_no'])} "
            f"<span class='muted'>{html.escape(selected_draw['draw_date'])}</span>"
            f"<div style='margin-top:8px'>{balls}<span class='ball special'>{_fmt_num(winning_special)}</span></div></div>"
        )

    cards = []
    for r in selected_runs:
        mains, special = get_picks_for_run(conn, int(r["id"]))
        pool6 = [int(n) for n in mains]
        pool10 = [int(n) for n in (get_pool_numbers_for_run(conn, int(r["id"]), 10) or pool6)]
        pool14 = [int(n) for n in (get_pool_numbers_for_run(conn, int(r["id"]), 14) or pool6)]
        pool20 = [int(n) for n in (get_pool_numbers_for_run(conn, int(r["id"]), 20) or pool6)]
        strategy_name = STRATEGY_LABELS.get(r["strategy"], r["strategy"])
        matched = sorted([int(n) for n in pool6 if int(n) in winning_main])
        matched_text = "｜".join(_fmt_num(n) for n in matched) if matched else "--"
        special_hit = special is not None and winning_special is not None and int(special) == winning_special
        if str(r["status"]) == "REVIEWED":
            hit_count = int(r["hit_count"] or 0)
            hit_rate: float | None = float(r["hit_rate"] or 0)
            hit_rate_10: float | None = None if r["hit_rate_10"] is None else float(r["hit_rate_10"])
            hit_rate_14: float | None = None if r["hit_rate_14"] is None else float(r["hit_rate_14"])
            hit_rate_20: float | None = None if r["hit_rate_20"] is None else float(r["hit_rate_20"])

            # Fallback: for old reviewed records without pool-rate columns, recompute from saved pools.
            if winning_main:
                if hit_rate_10 is None:
                    hit_rate_10 = len([n for n in pool10 if int(n) in winning_main]) / 6.0 if pool10 else None
                if hit_rate_14 is None:
                    hit_rate_14 = len([n for n in pool14 if int(n) in winning_main]) / 6.0 if pool14 else None
                if hit_rate_20 is None:
                    hit_rate_20 = len([n for n in pool20 if int(n) in winning_main]) / 6.0 if pool20 else None
            hit_count_10 = len([n for n in pool10 if int(n) in winning_main]) if winning_main else None
            hit_count_14 = len([n for n in pool14 if int(n) in winning_main]) if winning_main else None
            hit_count_20 = len([n for n in pool20 if int(n) in winning_main]) if winning_main else None
            pool_rows = (
                _pool_line(
                    "6号池",
                    pool6,
                    winning_main=winning_main if winning_main else None,
                    hit_count=hit_count,
                    hit_rate=hit_rate,
                    special=special,
                    special_text=("命中" if int(r["special_hit"] or 0) == 1 else "未中"),
                    matched_text=matched_text,
                )
                + _pool_line(
                    "10号池",
                    pool10,
                    winning_main=winning_main if winning_main else None,
                    hit_count=hit_count_10,
                    hit_rate=hit_rate_10,
                    special=special,
                    special_text=("命中" if int(r["special_hit"] or 0) == 1 else "未中"),
                )
                + _pool_line(
                    "14号池",
                    pool14,
                    winning_main=winning_main if winning_main else None,
                    hit_count=hit_count_14,
                    hit_rate=hit_rate_14,
                    special=special,
                    special_text=("命中" if int(r["special_hit"] or 0) == 1 else "未中"),
                )
                + _pool_line(
                    "20号池",
                    pool20,
                    winning_main=winning_main if winning_main else None,
                    hit_count=hit_count_20,
                    hit_rate=hit_rate_20,
                    special=special,
                    special_text=("命中" if int(r["special_hit"] or 0) == 1 else "未中"),
                )
            )
        else:
            pool_rows = (
                _pool_line("6号池", pool6, special=special, special_text="待开奖")
                + _pool_line("10号池", pool10, special=special, special_text="待开奖")
                + _pool_line("14号池", pool14, special=special, special_text="待开奖")
                + _pool_line("20号池", pool20, special=special, special_text="待开奖")
            )
        special_str2 = _fmt_num(int(special)) if special is not None else "--"
        copy_str2 = f"{strategy_name} [{r['issue_no']}] 6号池: {' '.join(_fmt_num(n) for n in pool6)} | 特别号: {special_str2}"
        cards.append(
            "<div class='card'>"
            "<div class='card-head'>"
            f"<div><b style='font-size:17px'>{html.escape(strategy_name)}</b></div>"
            f"<button class='copy-btn' onclick=\"copyText(this,'{html.escape(copy_str2)}')\">📋 复制</button>"
            "</div>"
            f"<div class='muted'>期号: {html.escape(r['issue_no'])}</div>"
            f"{pool_rows}</div>"
        )

    if not cards:
        cards.append("<div class='card'>该期暂无预测记录，请先执行 sync/backtest。</div>")

    next_cards = []
    for r in next_runs:
        mains, special = get_picks_for_run(conn, int(r["id"]))
        pool6 = [int(n) for n in mains]
        pool10 = [int(n) for n in (get_pool_numbers_for_run(conn, int(r["id"]), 10) or pool6)]
        pool14 = [int(n) for n in (get_pool_numbers_for_run(conn, int(r["id"]), 14) or pool6)]
        pool20 = [int(n) for n in (get_pool_numbers_for_run(conn, int(r["id"]), 20) or pool6)]
        strategy_name = STRATEGY_LABELS.get(r["strategy"], r["strategy"])
        pool_rows = (
            _pool_line("6号池", pool6, special=special, special_text="待开奖")
            + _pool_line("10号池", pool10, special=special, special_text="待开奖")
            + _pool_line("14号池", pool14, special=special, special_text="待开奖")
            + _pool_line("20号池", pool20, special=special, special_text="待开奖")
        )
        special_str = _fmt_num(int(special)) if special is not None else "--"
        copy_str = f"{strategy_name} [{r['issue_no']}] 6号池: {' '.join(_fmt_num(n) for n in pool6)} | 特别号: {special_str}"
        next_cards.append(
            "<div class='card'>"
            "<div class='card-head'>"
            f"<div><b style='font-size:17px'>{html.escape(strategy_name)}</b></div>"
            f"<button class='copy-btn' onclick=\"copyText(this,'{html.escape(copy_str)}')\">📋 复制</button>"
            "</div>"
            f"<div class='muted'>期号: {html.escape(r['issue_no'])}（下期预测）</div>"
            f"{pool_rows}"
            "</div>"
        )

    conn.close()
    next_section = ""
    if next_cards:
        next_section = (
            f"<div class='card'><b>下期预测：{html.escape(next_issue)}</b></div>"
            + "<div class='stack'>"
            + "".join(next_cards)
            + "</div>"
        )
    body = (
        picker_html
        + latest_html
        + draw_html
        + f"<div class='card'><b>{html.escape(selected_date_text) if selected_date_text else '本期'} 回测结果</b></div>"
        + "<div class='stack'>"
        + "".join(cards)
        + "</div>"
        + next_section
    )
    return _layout(("新澳门预测看板" if game == "macau" else "香港预测看板"), body, game=game, static_mode=static_mode)


def render_review(db_path: str, game: str = "hk") -> str:
    conn = connect_db(db_path)
    init_db(conn)
    stats = get_review_stats(conn)
    recents = get_recent_reviews(conn, limit=30)

    stat_rows = "".join(
        (
            "<tr>"
            f"<td>{html.escape(STRATEGY_LABELS.get(s['strategy'], s['strategy']))}</td>"
            f"<td>{int(s['c'])}</td>"
            f"<td>{float(s['avg_hit'] or 0):.2f}</td>"
            f"<td>{float(s['avg_rate'] or 0) * 100:.2f}%</td>"
            f"<td>{float(s['avg_rate_10'] or 0) * 100:.2f}%</td>"
            f"<td>{float(s['avg_rate_14'] or 0) * 100:.2f}%</td>"
            f"<td>{float(s['avg_rate_20'] or 0) * 100:.2f}%</td>"
            f"<td>{float(s['special_rate'] or 0) * 100:.2f}%</td>"
            f"<td>{float(s['hit1_rate'] or 0) * 100:.2f}%</td>"
            f"<td>{float(s['hit2_rate'] or 0) * 100:.2f}%</td>"
            "</tr>"
        )
        for s in stats
    )

    recent_rows = "".join(
        (
            "<tr>"
            f"<td>{html.escape(r['issue_no'])}</td>"
            f"<td>{html.escape(STRATEGY_LABELS.get(r['strategy'], r['strategy']))}</td>"
            f"<td>{int(r['hit_count'] or 0)}</td>"
            f"<td>{float(r['hit_rate'] or 0) * 100:.2f}%</td>"
            f"<td>{'命中' if int(r['special_hit'] or 0) == 1 else '未中'}</td>"
            "</tr>"
        )
        for r in recents
    )

    if not stat_rows:
        stat_rows = "<tr><td colspan='10'>暂无复盘数据</td></tr>"
    if not recent_rows:
        recent_rows = "<tr><td colspan='5'>暂无复盘记录</td></tr>"

    conn.close()
    body = (
        "<div class='card'><b>策略总览</b><table style='margin-top:8px'><thead><tr>"
        "<th>策略</th><th>次数</th><th>平均命中</th><th>命中率6</th><th>命中率10</th><th>命中率14</th><th>命中率20</th><th>特别号</th><th>≥1命中</th><th>≥2命中</th>"
        "</tr></thead><tbody>"
        + stat_rows
        + "</tbody></table></div>"
        "<div class='card'><b>最近复盘</b><table style='margin-top:8px'><thead><tr>"
        "<th>期号</th><th>策略</th><th>命中数</th><th>命中率</th><th>特别号</th>"
        "</tr></thead><tbody>"
        + recent_rows
        + "</tbody></table></div>"
    )
    return _layout(("新澳门复盘" if game == "macau" else "香港复盘"), body, game=game)


def render_issue_review(db_path: str, issue_no: str, game: str = "hk") -> str:
    conn = connect_db(db_path)
    init_db(conn)

    issues = get_draw_issues_desc(conn, limit=400)
    selected_issue = issue_no if issue_no in issues else (issues[0] if issues else "")
    reviewed_runs = get_reviewed_runs_for_issue(conn, selected_issue) if selected_issue else []
    draw = None
    if selected_issue:
        draw = conn.execute(
            "SELECT issue_no, draw_date, numbers_json, special_number FROM draws WHERE issue_no = ?",
            (selected_issue,),
        ).fetchone()

    options_html = "".join(
        f"<option value='{html.escape(i)}' {'selected' if i == selected_issue else ''}>{html.escape(i)}</option>"
        for i in issues
    )
    form_html = (
        f"<div class='card'><form method='get' action='/review?game={game}'>"
        "<label><b>选择开奖期数：</b></label> "
        f"<select name='issue'>{options_html}</select> "
        "<button type='submit'>查看</button>"
        "</form></div>"
    )

    draw_html = "<div class='card'>暂无该期开奖数据</div>"
    if draw:
        nums = json.loads(draw["numbers_json"])
        balls = "".join(f"<span class='ball'>{_fmt_num(int(n))}</span>" for n in nums)
        draw_html = (
            f"<div class='card'><b>开奖期号:</b> {html.escape(draw['issue_no'])} "
            f"<span class='muted'>{html.escape(draw['draw_date'])}</span>"
            f"<div style='margin-top:8px'>{balls}<span class='ball special'>{_fmt_num(int(draw['special_number']))}</span></div></div>"
        )

    cards: list[str] = []
    for run in reviewed_runs:
        mains, special = get_picks_for_run(conn, int(run["id"]))
        balls = "".join(f"<span class='ball'>{_fmt_num(int(n))}</span>" for n in mains)
        sball = f"<span class='ball special'>{_fmt_num(int(special))}</span>" if special is not None else ""
        strategy_name = STRATEGY_LABELS.get(run["strategy"], run["strategy"])
        special_str3 = _fmt_num(int(special)) if special is not None else "--"
        copy_str3 = f"{strategy_name} [{run['issue_no']}] 6号池: {' '.join(_fmt_num(int(n)) for n in mains)} | 特别号: {special_str3}"
        cards.append(
            "<div class='card'>"
            "<div class='card-head'>"
            f"<div><b style='font-size:16px'>{html.escape(strategy_name)}</b></div>"
            f"<button class='copy-btn' onclick=\"copyText(this,'{html.escape(copy_str3)}')\">📋 复制</button>"
            "</div>"
            f"<div style='margin-top:8px'>{balls}{sball}</div>"
            f"<div class='muted'>命中数: {int(run['hit_count'] or 0)} / 6 | 命中率: {float(run['hit_rate'] or 0)*100:.2f}% | "
            f"特别号: {'命中' if int(run['special_hit'] or 0)==1 else '未中'}</div>"
            "</div>"
        )

    if not cards:
        cards.append("<div class='card'>该期暂无回测结果，请先执行同步或 backtest。</div>")

    conn.close()
    body = form_html + draw_html + "<div class='grid'>" + "".join(cards) + "</div>"
    return _layout(("新澳门按期复盘" if game == "macau" else "香港按期复盘"), body, game=game)


DB_MACAU = "marksix_macau.db"


def _parse_cookie_game(cookie_header: str) -> str:
    for part in (cookie_header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == "game" and v in ("hk", "macau"):
            return v
    return "hk"


def _resolve_game(query: dict, cookie_header: str) -> str:
    if "game" in query and query["game"]:
        g = query["game"][0]
        return g if g in ("hk", "macau") else "hk"
    return _parse_cookie_game(cookie_header)


def _resolve_db(game: str) -> str:
    return DB_MACAU if game == "macau" else DB_PATH_DEFAULT


class Handler(BaseHTTPRequestHandler):
    db_path = DB_PATH_DEFAULT

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        cookie_header = self.headers.get("Cookie", "")
        game = _resolve_game(query, cookie_header)
        db = _resolve_db(game)
        set_game = game if "game" in query else None
        if parsed.path == "/":
            issue = (query.get("issue") or [""])[0]
            self._send_html(render_home(db, issue_no=issue, game=game), set_game=set_game)
            return
        if parsed.path == "/review":
            issue = (query.get("issue") or [""])[0]
            if issue:
                self._send_html(render_issue_review(db, issue, game=game), set_game=set_game)
            else:
                self._send_html(render_review(db, game=game), set_game=set_game)
            return
        self.send_response(404)
        self.end_headers()

    def _send_html(self, content: str, set_game: str | None = None) -> None:
        encoded = content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        if set_game:
            self.send_header("Set-Cookie", f"game={set_game}; Path=/; Max-Age=2592000")
        self.end_headers()
        self.wfile.write(encoded)


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Mark Six dashboard web server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", type=int, default=8080, help="Bind port")
    parser.add_argument("--db", default=DB_PATH_DEFAULT, help="SQLite db path")
    args = parser.parse_args()

    Handler.db_path = args.db
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Web running: http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
