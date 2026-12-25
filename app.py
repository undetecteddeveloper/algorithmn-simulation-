"""Giao diện Streamlit: `streamlit run app.py`."""
from __future__ import annotations

import time
from dataclasses import fields

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import report
import stats
import sweep
from config import ATTR_NAMES, GOAL_NAMES, MEMORY_NAMES, PARAM_LABELS, Config
from engine import InvariantError, Match
from preflight import all_passed, preflight
from text import EVENT_GROUPS, involves, sentence

COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac")
GRAY = "#a9a9a9"

st.set_page_config(page_title="Công ty giả lập", layout="wide")


@st.cache_data(show_spinner="Đang kiểm tra trước trận...")
def run_preflight(cfg_items: tuple):
    return preflight(Config(**dict(cfg_items)))


# ---------------------------------------------------------------- thanh bên

state = st.session_state
state.setdefault("match", None)
state.setdefault("running", False)
state.setdefault("rows", [])
state.setdefault("error", None)

with st.sidebar:
    st.header("Thiết lập trận")
    seed = st.number_input("Seed (số khởi tạo ngẫu nhiên)", 0, 10**9, 42, help="Cùng seed và tham số thì trận diễn ra y hệt.")
    defaults = Config()
    values = {}
    basic = ("n_agents", "n_turns", "role_zero_sum", "allow_rest", "help_cost")
    boxes = {True: st, False: st.expander("Tham số nâng cao (mặc định do trợ lý đề xuất)")}
    for field in sorted(fields(Config), key=lambda f: f.name not in basic):
        name = field.name
        default = getattr(defaults, name)
        box = boxes[name in basic]
        label = PARAM_LABELS.get(name, name)
        if isinstance(default, bool):
            values[name] = box.checkbox(label, default)
        elif isinstance(default, int):
            values[name] = int(box.number_input(label, min_value=0, value=default, step=1))
        else:
            values[name] = float(box.number_input(label, value=default, step=0.05, format="%.3f"))

try:
    cfg = Config(**values)
except ValueError as problem:
    st.error(f"Tham số không hợp lệ: {problem}")
    st.stop()

checks = run_preflight(tuple(sorted(cfg.to_dict().items())))
ready = all_passed(checks)


# ---------------------------------------------------------------- điều khiển


def ensure_match() -> Match:
    if state.match is None:
        state.match = Match(cfg, int(seed))
        state.rows = []
        state.error = None
    return state.match


def advance(turns: int) -> None:
    match = state.match
    goals = stats.goals_of(match)
    try:
        for _ in range(turns):
            if match.turn >= match.cfg.n_turns:
                state.running = False
                break
            state.rows.append(stats.turn_stats(match.step(), goals))
    except InvariantError as error:
        state.running = False
        state.error = str(error)
    state.follow = True  # thanh tua nhảy theo lượt mới nhất ở lần vẽ kế tiếp


def on_start():
    ensure_match()
    state.running = True


def on_pause():
    state.running = False


def on_step():
    ensure_match()
    state.running = False
    advance(1)


def on_finish():
    ensure_match()
    state.running = False
    with st.spinner("Đang chạy đến hết trận..."):
        advance(state.match.cfg.n_turns)


def on_reset():
    state.match, state.running, state.rows, state.error = None, False, [], None
    state.pop("view", None)


st.title("Công ty giả lập: ai hợp tác, ai lừa, ai tha thứ?")

failed = [c for c in checks if not c.passed]
if failed:
    st.error("Không thể bắt đầu. Mục kiểm tra bị trượt: " + "; ".join(f"{c.number}. {c.name}" for c in failed))
with st.expander(f"{'✅' if ready else '❌'} Kiểm tra trước trận: {len(checks) - len(failed)}/{len(checks)} mục đạt", expanded=bool(failed)):
    for c in checks:
        st.write(f"{'✅' if c.passed else '❌'} **{c.number}. {c.name}**: {c.detail}")

match = state.match
locked = not ready and match is None
done = match is not None and match.turn >= match.cfg.n_turns
c1, c2, c3, c4, c5, c6 = st.columns([1, 1, 1, 1, 1, 2])
c1.button("▶ Bắt đầu", on_click=on_start, disabled=locked or state.running or done or not ready, type="primary", width="stretch")
c2.button("⏸ Tạm dừng", on_click=on_pause, disabled=not state.running, width="stretch")
c3.button("⏭ Đi 1 lượt", on_click=on_step, disabled=not ready or done, width="stretch")
c4.button("⏩ Chạy hết", on_click=on_finish, disabled=not ready or done, width="stretch")
c5.button("↺ Làm lại", on_click=on_reset, width="stretch")
speed = c6.select_slider("Số tuần mỗi nhịp khi đang chạy", [1, 2, 5, 10, 20], 5)

if state.error:
    st.error(state.error)
if match is not None and (match.cfg != cfg or match.seed != int(seed)):
    st.warning("Seed hoặc tham số đã đổi. Trận đang xem vẫn dùng thiết lập cũ; bấm 'Làm lại' để áp dụng.")

tab_match, tab_people, tab_trend, tab_network, tab_compare = st.tabs(
    ["Trận đấu", "Cá nhân", "Diễn biến", "Quan hệ", "So sánh"]
)


def line_chart(title: str, series: list[tuple[str, list]], percent: bool = False, view: int = 0, key: str = ""):
    figure = go.Figure()
    for i, (name, data) in enumerate(series):
        figure.add_scatter(x=list(range(1, len(data) + 1)), y=data, name=name, mode="lines",
                           line={"width": 2, "color": COLORS[i % len(COLORS)]})
    if view:
        figure.add_vline(x=view, line_width=1, line_color=GRAY)
    figure.update_layout(title=title, height=300, hovermode="x unified", margin={"l": 10, "r": 10, "t": 60, "b": 10},
                         legend={"orientation": "h", "y": 1.02, "yanchor": "bottom"}, xaxis_title="Tuần")
    if percent:
        figure.update_yaxes(tickformat=".0%", rangemode="tozero")
    st.plotly_chart(figure, width="stretch", key=key or title)


view = 0
with tab_match:
    if match is None:
        st.info("Bấm **Bắt đầu** để chạy trận, hoặc **Đi 1 lượt** để xem từng tuần một.")
    elif match.turn == 0:
        st.info("Trận đã tạo, chưa đi lượt nào.")
    else:
        # Chỉ được đặt giá trị TRƯỚC khi vẽ thanh tua.
        if state.pop("follow", False):
            state.view = match.turn
        state.view = min(state.get("view", match.turn), match.turn)
        if match.turn > 1:
            view = st.slider("Tua đến tuần", 1, match.turn, key="view")
        else:
            view = 1
        st.progress(match.turn / match.cfg.n_turns, text=f"Đã chơi {match.turn}/{match.cfg.n_turns} tuần")
        row = state.rows[view - 1]
        show = lambda v: "–" if v is None else f"{v:.0%}"
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Làm thật", show(row["honest_rate"]), help="Trong các dự án tuần này, bao nhiêu phần người tham gia bỏ công thật.")
        m2.metric("Lượt đi phá", show(row["share_sabotage"]))
        m3.metric("Tha thứ", show(row["forgive_rate"]), help="Phần hành động hợp tác hướng tới người mình đang nhớ là chơi xấu.")
        m4.metric("Dự án", row["projects"])
        m5.metric("Chênh lệch tiền (Gini)", f"{row['gini']:.2f}", help="0 là đều nhau, gần 1 là rất chênh.")

        st.subheader(f"Nhật ký tuần {view}")
        f1, f2 = st.columns([3, 1])
        groups = f1.multiselect("Loại sự kiện", list(EVENT_GROUPS), [g for g in EVENT_GROUPS if g != "Đổi ghế quyền lực"])
        who = f2.number_input("Chỉ người số (bỏ trống = tất cả)", 0, match.cfg.n_agents - 1, None, step=1)
        kinds = {k for g in groups for k in EVENT_GROUPS[g]}
        lines = [sentence(e) for e in match.history[view].events
                 if e["type"] in kinds and (who is None or involves(e, int(who)))]
        with st.container(height=420):
            st.text("\n".join(lines) if lines else "Không có sự kiện nào khớp bộ lọc.")

with tab_people:
    if match is None:
        st.info("Chưa có trận.")
    else:
        turn = view or match.turn
        record = match.history[turn]
        memory = stats.memory_at(match.history, turn)
        seen = [[0, 0, 0] for _ in match.agents]
        for m in memory:
            for about, value in m.items():
                seen[about][value] += 1
        table = pd.DataFrame(
            {
                "Người": range(len(match.agents)),
                "Mục tiêu": [GOAL_NAMES[a.goal] for a in match.agents],
                **{ATTR_NAMES[k].capitalize(): [a[k] for a in record.attrs] for k in range(3)},
                "Tiền": [round(v, 1) for v in record.money],
                "Được nhớ là tử tế": [s[1] for s in seen],
                "Được nhớ là chơi xấu": [s[2] for s in seen],
            }
        )
        st.caption(f"Trạng thái ở tuần {turn}. Bấm tiêu đề cột để sắp xếp; chọn một dòng để xem chi tiết.")
        chosen = st.multiselect("Lọc theo mục tiêu", GOAL_NAMES, list(GOAL_NAMES))
        shown = table[table["Mục tiêu"].isin(chosen)]
        picked = st.dataframe(shown, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="people")
        rows = picked.selection.rows
        if rows and rows[0] < len(shown):
            i = int(shown.iloc[rows[0]]["Người"])
            own = list(memory[i].values())
            st.subheader(f"Người #{i} — mục tiêu: {GOAL_NAMES[match.agents[i].goal]}")
            st.write(
                f"Đang nhớ **{own.count(1)}** người là {MEMORY_NAMES[1].lower()}, **{own.count(2)}** người là "
                f"{MEMORY_NAMES[2].lower()}, **{len(match.agents) - 1 - len(own)}** người {MEMORY_NAMES[0].lower()}."
            )
            past = match.history[1 : turn + 1]
            left, right = st.columns(2)
            with left:
                line_chart("Chỉ số theo tuần", [(ATTR_NAMES[k].capitalize(), [r.attrs[i][k] for r in past]) for k in range(3)], key="one-attrs")
            with right:
                line_chart("Tiền theo tuần", [("Tiền", [r.money[i] for r in past])], key="one-money")
            good, bad = stats.friends_and_enemies(match.history, i, turn)
            left, right = st.columns(2)
            left.markdown("**Bạn** (đối xử tốt với người này nhiều nhất)")
            left.dataframe(pd.DataFrame(good, columns=["Người", "Số lần"]), hide_index=True)
            right.markdown("**Thù** (gian hoặc phá người này nhiều nhất, kể cả lần không bị phát hiện)")
            right.dataframe(pd.DataFrame(bad, columns=["Người", "Số lần"]), hide_index=True)

with tab_trend:
    if not state.rows:
        st.info("Chưa có lượt nào.")
    else:
        rows = state.rows
        smooth = lambda key: stats.rolling([r[key] for r in rows], 10)
        goal_series = lambda f: [(f"Mục tiêu {GOAL_NAMES[g]}", smooth(f"goal{g}_{f}")) for g in range(3)]
        st.caption("Các đường là trung bình 10 tuần gần nhất. Vạch dọc là tuần đang tua.")
        actions = [("Giúp", "share_help"), ("Rủ làm chung", "share_invite"), ("Phá", "share_sabotage"), ("Tự rèn", "share_train")]
        if match.cfg.allow_rest:
            actions.append(("Nghỉ", "share_rest"))
        charts = [
            ("Mọi người dùng lượt làm gì", [(n, smooth(k)) for n, k in actions], True),
            ("Tỷ lệ làm thật trong dự án", [("Làm thật", smooth("honest_rate"))], True),
            ("Phá hoại (số vụ mỗi tuần)", [("Ra tay", smooth("sabotage")), ("Thành công", smooth("sabotage_ok")), ("Bị phát hiện", smooth("sabotage_detected"))], False),
            ("Tha thứ", [("Tỷ lệ tha thứ", smooth("forgive_rate"))], True),
            ("Bất bình đẳng tiền (Gini)", [("Gini", smooth("gini"))], False),
            ("Tiền trung bình", [("Tiền", smooth("money_mean"))], False),
            ("Chỉ số trung bình", [(ATTR_NAMES[k].capitalize(), smooth(key)) for k, key in enumerate(("skill_mean", "comm_mean", "role_mean"))], False),
            ("Ba nhóm mục tiêu: tiền", goal_series("money"), False),
            ("Ba nhóm mục tiêu: vai trò", goal_series("role"), False),
            ("Ba nhóm mục tiêu: tổng chỉ số", goal_series("total"), False),
        ]
        columns = st.columns(2)
        for n, (title, series, percent) in enumerate(charts):
            with columns[n % 2]:
                line_chart(title, series, percent, view)
        st.subheader("Được rủ thì người ta làm gì, tuỳ theo đang nhớ gì về người rủ")
        responses = stats.response_table(match.history[: (view or match.turn) + 1])
        figure = go.Figure()
        for choice, name, color in ((1, "Làm thật", COLORS[0]), (2, "Gian", COLORS[1]), (0, "Từ chối", GRAY)):
            shares = [responses[m][choice] / max(1, sum(responses[m])) for m in range(3)]
            figure.add_bar(y=list(MEMORY_NAMES), x=shares, name=name, orientation="h", marker_color=color,
                           text=[f"{s:.0%}" for s in shares], textposition="inside")
        figure.update_layout(barmode="stack", height=260, margin={"l": 10, "r": 10, "t": 30, "b": 10},
                             legend={"orientation": "h", "y": 1.02, "yanchor": "bottom"})
        figure.update_xaxes(tickformat=".0%")
        st.plotly_chart(figure, width="stretch", key="responses")

with tab_network:
    if not state.rows:
        st.info("Chưa có lượt nào.")
    else:
        turn = view or match.turn
        a, b, c = st.columns(3)
        kind = a.radio("Xem", ["Hợp tác (cả hai làm thật)", "Phá hoại"], horizontal=True)
        window = b.select_slider("Số tuần gần nhất", [10, 50, 100, "Cả trận"], 50)
        limit = c.slider("Số cặp mạnh nhất được vẽ", 10, 500, 120, step=10)
        start = 1 if window == "Cả trận" else max(1, turn - window + 1)
        cooperate, sabotage = stats.relations(match.history, start, turn)
        edges = (cooperate if kind.startswith("Hợp") else sabotage).most_common(limit)

        # Bố cục tính lại mỗi 50 tuần để hình không nhảy liên tục.
        layout_key = (match.seed, match.cfg, len(match.agents), turn // 50)
        if state.get("layout_key") != layout_key:
            state.layout_key, state.layout = layout_key, report.layout(match)
        pos = state.layout

        figure = go.Figure()
        top = edges[0][1] if edges else 1
        for (x, y), count in edges:
            figure.add_scatter(x=[pos[x][0], pos[y][0]], y=[pos[x][1], pos[y][1]], mode="lines", hoverinfo="skip",
                               line={"width": 1 + 2 * count / top, "color": GRAY}, showlegend=False)
        record = match.history[turn]
        for g in range(3):
            members = [i for i, a_ in enumerate(match.agents) if a_.goal == g]
            figure.add_scatter(
                x=[pos[i][0] for i in members], y=[pos[i][1] for i in members], mode="markers",
                name=f"Mục tiêu {GOAL_NAMES[g]}",
                marker={"color": COLORS[g], "size": [8 + record.attrs[i][2] for i in members]},
                text=[f"#{i} · vai trò {record.attrs[i][2]} · tiền {record.money[i]:.0f}" for i in members],
                hoverinfo="text",
            )
        figure.update_layout(height=620, margin={"l": 0, "r": 0, "t": 30, "b": 0},
                             legend={"orientation": "h", "y": 1.0, "yanchor": "bottom"})
        figure.update_xaxes(visible=False)
        figure.update_yaxes(visible=False)
        st.plotly_chart(figure, width="stretch", key="network")
        st.caption(f"Chấm to hơn là vai trò cao hơn; đường đậm hơn là lặp lại nhiều hơn. Tuần {start}–{turn}.")
        head = ["Người A", "Người B", "Số dự án"] if kind.startswith("Hợp") else ["Kẻ phá", "Nạn nhân", "Số lần"]
        st.table(pd.DataFrame([(f"#{x}", f"#{y}", n) for (x, y), n in edges[:10]], columns=head))

with tab_compare:
    st.write("Chạy nhiều trận với nhiều seed để xem kết luận có còn đúng không. Mỗi trận cỡ 100 người x 500 tuần mất vài giây.")
    labels = {PARAM_LABELS[n]: n for n in Config.field_names() if n not in ("n_agents", "role_zero_sum", "allow_rest")}
    a, b, c = st.columns([2, 2, 1])
    label = a.selectbox("Quét tham số", list(labels), index=list(labels.values()).index("noise"))
    name = labels[label]
    raw = b.text_input("Các giá trị, cách nhau bằng dấu phẩy", "0, 0.03, 0.15" if name == "noise" else str(getattr(cfg, name)))
    count = int(c.number_input("Số seed", 2, 30, 5))
    if st.button("Chạy quét tham số", disabled=not ready):
        try:
            cast = type(getattr(cfg, name))
            points = [cast(v.strip()) for v in raw.split(",") if v.strip()]
            with st.spinner(f"Đang chạy {len(points) * count} trận..."):
                state.sweep = (label, sweep.sweep(cfg, name, points, list(range(int(seed), int(seed) + count))))
        except ValueError as problem:
            st.error(str(problem))
    if state.get("sweep"):
        swept_label, results = state.sweep
        frame = pd.DataFrame(results)
        metric = st.selectbox("Số đo", list(sweep.METRIC_LABELS), format_func=sweep.METRIC_LABELS.get)
        grouped = frame.groupby("value")[metric].agg(["mean", "min", "max"]).reset_index()
        figure = go.Figure()
        figure.add_scatter(x=grouped["value"], y=grouped["max"], mode="lines", line={"width": 0}, showlegend=False, hoverinfo="skip")
        figure.add_scatter(x=grouped["value"], y=grouped["min"], mode="lines", line={"width": 0}, fill="tonexty",
                           fillcolor="rgba(37,125,224,0.15)", name="Khoảng nhỏ nhất – lớn nhất")
        figure.add_scatter(x=grouped["value"], y=grouped["mean"], mode="lines+markers", name="Trung bình",
                           line={"width": 2, "color": COLORS[0]}, marker={"size": 8})
        figure.update_layout(height=340, xaxis_title=swept_label, yaxis_title=sweep.METRIC_LABELS[metric])
        st.plotly_chart(figure, width="stretch", key="sweep")
        st.dataframe(grouped, hide_index=True)

    st.subheader("Kết luận nào còn đứng vững?")
    st.caption("Đổi các giả định do trợ lý đặt ra, chạy lại nhiều seed, và so với trận 'chọn bừa' (không học).")
    robust_seeds = int(st.number_input("Số seed cho mỗi biến thể", 2, 30, 5))
    if st.button("Kiểm độ vững", disabled=not ready):
        with st.spinner(f"Đang chạy {len(sweep.variants(cfg)) * robust_seeds * 2} trận..."):
            state.robust = sweep.robustness(cfg, list(range(int(seed), int(seed) + robust_seeds)))
    if state.get("robust"):
        out = state.robust
        table = []
        for row in out["conclusions"]:
            line = {"Kết luận": row["text"], "Đánh giá": row["verdict"]}
            line.update({v: f"{c['held']}/{c['of']}" for v, c in zip(out["variants"], row["cells"])})
            rnd = row["random"]
            line["Chọn bừa cũng đạt"] = f"{rnd['held']}/{rnd['of']}" if rnd else "(so trực tiếp)"
            table.append(line)
        st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")

if state.running:
    advance(speed)
    time.sleep(0.15)
    st.rerun()
