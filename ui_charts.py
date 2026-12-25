"""Charts, flowcharts and section artwork for the Streamlit app.

Kept apart from app.py so the page code stays about inputs and results. Charts use Altair
(bundled with Streamlit); flowcharts are Graphviz DOT strings, which Streamlit renders in the
browser without a system Graphviz install.
"""
from __future__ import annotations

import base64

import altair as alt
import pandas as pd
import streamlit as st

TEAL, MINT, SLATE, ROSE, AMBER, INDIGO = "#0f766e", "#5eead4", "#cbd5e1", "#f43f5e", "#f59e0b", "#6366f1"
INK, MUTED = "#0f172a", "#64748b"


def _rs(v: float) -> str:
    """Indian digit grouping, no decimals."""
    s = f"{abs(round(v)):d}"
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-Rs " if v < 0 else "Rs ") + s


def _base(chart: alt.Chart) -> alt.Chart:
    chart = chart.properties(autosize=alt.AutoSizeParams(type="fit-x", contains="padding", resize=True))
    return (chart.configure_view(strokeWidth=0)
            .configure_axis(labelColor=MUTED, titleColor=MUTED, gridColor="#eef2f7", domainColor="#e2e8f0",
                            labelFont="Inter", titleFont="Inter")
            .configure_legend(labelColor=MUTED, titleColor=MUTED, labelFont="Inter", orient="bottom")
            .configure_title(font="Inter", fontSize=14, fontWeight=600, color=INK, anchor="start"))


def donut(parts: dict[str, float], colors: list[str], title: str, center: str = "", height: int = 190) -> None:
    """Share-of-total ring with the headline figure in the middle."""
    df = pd.DataFrame([{"Part": k, "Amount": max(v, 0)} for k, v in parts.items()])
    if df["Amount"].sum() <= 0:
        return
    df["Label"] = df["Amount"].map(_rs)
    df["Share"] = (df["Amount"] / df["Amount"].sum() * 100).round(1).astype(str) + "%"
    ring = alt.Chart(df).mark_arc(innerRadius=52, outerRadius=80, cornerRadius=4, padAngle=0.015).encode(
        theta=alt.Theta("Amount:Q", stack=True),
        color=alt.Color("Part:N", scale=alt.Scale(domain=list(parts), range=colors[:len(parts)]), title=None,
                        legend=alt.Legend(orient="bottom", columns=2, labelLimit=180, symbolType="circle")),
        tooltip=["Part", "Label", "Share"])
    mid = alt.Chart(pd.DataFrame({"t": [center]})).mark_text(font="Inter", fontSize=15, fontWeight=700,
                                                              color=INK).encode(text="t:N")
    st.altair_chart(_base((ring + mid).properties(title=title, height=height, padding={"top": 10, "left": 6,
                                                                                    "right": 6, "bottom": 4})),
                    width="stretch", theme=None)


def bars(rows: list[tuple[str, float]], title: str, signed: bool = False, color: str = TEAL,
         height: int | None = None) -> None:
    """Horizontal bars with the value printed at the end. signed=True colours gains teal and losses rose."""
    df = pd.DataFrame([{"Item": k, "Amount": v, "Label": _rs(v)} for k, v in rows])
    if df.empty or not df["Amount"].abs().sum():
        return
    df["Kind"] = df["Amount"].map(lambda v: "Gain or income" if v >= 0 else "Loss")
    enc_color = (alt.Color("Kind:N", scale=alt.Scale(domain=["Gain or income", "Loss"], range=[TEAL, ROSE]),
                           legend=None) if signed else alt.value(color))
    lo, hi = float(min(df["Amount"].min(), 0)), float(max(df["Amount"].max(), 0))
    pad = (hi - lo) * 0.28 or 1
    base = alt.Chart(df).encode(y=alt.Y("Item:N", sort=None, title=None, axis=alt.Axis(labelLimit=220)),
                                x=alt.X("Amount:Q", title=None, axis=None,
                                        scale=alt.Scale(domain=[lo - (pad if lo < 0 else 0), hi + pad])))
    bar = base.mark_bar(cornerRadiusEnd=4, height=18).encode(color=enc_color, tooltip=["Item", "Label"])
    txt = (base.transform_filter("datum.Amount >= 0").mark_text(align="left", dx=6, font="Inter", fontSize=12,
                                                                 color=INK).encode(text="Label:N")
           + base.transform_filter("datum.Amount < 0").mark_text(align="right", dx=-6, font="Inter", fontSize=12,
                                                                color=INK).encode(text="Label:N"))
    h = height or 34 * len(df) + 20
    rule = alt.Chart(pd.DataFrame({"z": [0]})).mark_rule(color="#cbd5e1").encode(x="z:Q")
    layers = bar + txt + rule if lo < 0 else bar + txt
    st.altair_chart(_base(layers.properties(title=title, height=h, padding={"top": 8, "left": 4, "right": 8})),
                    width="stretch", theme=None)


PART_COLORS = {"Tax on salary and other income": TEAL, "Tax on capital gains": INDIGO, "Surcharge and cess": MINT}


def compare_stack(df: pd.DataFrame, title: str, parts: list[str] | None = None) -> None:
    """Stacked bars, one per regime: columns Regime, Part, Amount. `parts` are the part names in colour order
    (pass translated names when the page is not in English)."""
    parts = parts or list(PART_COLORS)
    df = df[df["Amount"] > 0].copy()
    if df.empty:
        return
    df["Label"] = df["Amount"].map(_rs)
    totals = df.groupby("Regime", as_index=False)["Amount"].sum()
    totals["Label"] = totals["Amount"].map(_rs)
    y = alt.Y("Regime:N", title=None, scale=alt.Scale(paddingInner=0.35), axis=alt.Axis(labelFontSize=12))
    bar = alt.Chart(df).mark_bar(cornerRadiusEnd=4).encode(
        y=y, x=alt.X("sum(Amount):Q", title=None, axis=None,
                     scale=alt.Scale(domain=[0, float(totals["Amount"].max()) * 1.25])),
        color=alt.Color("Part:N", scale=alt.Scale(domain=parts, range=list(PART_COLORS.values())[:len(parts)]),
                        title=None, legend=alt.Legend(orient="bottom", columns=2, labelLimit=220)),
        tooltip=["Regime", "Part", "Label"])
    txt = alt.Chart(totals).mark_text(align="left", dx=6, font="Inter", fontWeight=600, color=INK).encode(
        y=y, x="Amount:Q", text="Label:N")
    st.altair_chart(_base((bar + txt).properties(title=title, height=130)), width="stretch", theme=None)


def grouped(df: pd.DataFrame, title: str, series: list[str], colors: list[str]) -> None:
    """Side-by-side bars: columns Item, Series, Amount."""
    if df.empty:
        return
    df = df.copy()
    df["Label"] = df["Amount"].map(_rs)
    ch = alt.Chart(df).mark_bar(cornerRadiusEnd=3, height=12).encode(
        y=alt.Y("Item:N", title=None, sort=None, axis=alt.Axis(labelLimit=220)),
        yOffset=alt.YOffset("Series:N", sort=series),
        x=alt.X("Amount:Q", title=None, axis=alt.Axis(format="~s", tickCount=5),
                scale=alt.Scale(domain=[0, float(df["Amount"].max()) * 1.05])),
        color=alt.Color("Series:N", scale=alt.Scale(domain=series, range=colors), title=None),
        tooltip=["Item", "Series", "Label"])
    st.altair_chart(_base(ch.properties(title=title, height=max(120, 34 * df["Item"].nunique()),
                                        padding={"top": 8, "right": 12})), width="stretch", theme=None)


def rates(rows: list[tuple[str, float]], title: str, bar: float | None = None) -> None:
    """Horizontal bars of rates (0 to 1), worst first. Bars below `bar` are rose, the rest teal; `bar` is drawn as a line."""
    df = pd.DataFrame([{"Item": k, "Rate": v, "Label": f"{v:.0%}",
                        "Status": "Below the bar" if bar is not None and v < bar else "Meets the bar"} for k, v in rows])
    if df.empty:
        return
    y = alt.Y("Item:N", title=None, sort=None, axis=alt.Axis(labelLimit=170, labelPadding=6))
    ch = alt.Chart(df).mark_bar(cornerRadiusEnd=4, height=16).encode(
        y=y, x=alt.X("Rate:Q", title=None, scale=alt.Scale(domain=[0, 1.12]),
                     axis=alt.Axis(format="%", values=[0, .25, .5, .75, 1])),
        color=alt.Color("Status:N", scale=alt.Scale(domain=["Meets the bar", "Below the bar"], range=[TEAL, ROSE]),
                        legend=None),
        tooltip=["Item", "Label"])
    txt = alt.Chart(df).mark_text(align="left", dx=6, font="Inter", fontSize=12, color=INK).encode(
        y=y, x="Rate:Q", text="Label:N")
    layers = ch + txt
    if bar is not None:
        layers += alt.Chart(pd.DataFrame({"b": [bar]})).mark_rule(strokeDash=[4, 4], color=INK, opacity=.6).encode(x="b:Q")
    st.altair_chart(_base(layers.properties(title=title, height=max(120, 30 * len(df)), padding={"top": 8, "right": 12, "left": 10})),
                    width="stretch", theme=None)


def growth(df: pd.DataFrame, title: str) -> None:
    """SIP value against money put in: columns Year, Invested, Value."""
    long = df.melt("Year", var_name="Series", value_name="Amount")
    long["Label"] = long["Amount"].map(_rs)
    ch = alt.Chart(long).mark_area(line={"strokeWidth": 2}, opacity=0.35, interpolate="monotone").encode(
        x=alt.X("Year:Q", title="Years", axis=alt.Axis(tickMinStep=1, format="d")),
        y=alt.Y("Amount:Q", title=None, stack=None, axis=alt.Axis(format="~s", tickCount=5)),
        color=alt.Color("Series:N", scale=alt.Scale(domain=["Value", "Invested"], range=[TEAL, "#94a3b8"]), title=None,
                        legend=alt.Legend(orient="bottom")),
        order=alt.Order("Series:N", sort="descending"), tooltip=["Year", "Series", "Label"])
    st.altair_chart(_base(ch.properties(title=title, height=230, padding={"top": 8, "right": 14})),
                    width="stretch", theme=None)


# ---- Flowcharts ---------------------------------------------------------------------------------

def _node(name: str, label: str, on: bool = False, shape: str = "box", tone: str = TEAL) -> str:
    fill, font, pen = (tone, "white", tone) if on else ("#ffffff", INK, "#cbd5e1")
    return (f'{name} [label="{label}", shape={shape}, style="rounded,filled", fillcolor="{fill}", '
            f'fontcolor="{font}", color="{pen}", penwidth=1.4];')


def flow(nodes: list[str], edges: list[str], rankdir: str = "LR") -> None:
    dot = ("digraph G {\n"
           f'graph [rankdir={rankdir}, bgcolor="transparent", nodesep=0.35, ranksep=0.45, pad=0.2];\n'
           'node [fontname="Inter", fontsize=11, margin="0.18,0.08"];\n'
           f'edge [color="#94a3b8", arrowsize=0.7, fontname="Inter", fontsize=10, fontcolor="{MUTED}"];\n'
           + "\n".join(nodes + edges) + "\n}")
    st.graphviz_chart(dot, width="content")


def itr_flow(form: str) -> None:
    """Decision tree for the ITR forms, with the user's form filled in."""
    f = form.upper().replace(" ", "")
    nodes = [
        _node("q1", "Business or\nfreelance income?", shape="box"),
        _node("q2", "Presumptive\n(44AD / 44ADA)?"),
        _node("q3", "Capital gains, 2+ houses,\nforeign assets, income\nover Rs 50 lakh?"),
        _node("i1", "ITR-1\nSahaj", "ITR-1" in f, "ellipse"),
        _node("i2", "ITR-2", "ITR-2" in f, "ellipse"),
        _node("i3", "ITR-3", "ITR-3" in f, "ellipse"),
        _node("i4", "ITR-4\nSugam", "ITR-4" in f, "ellipse"),
    ]
    edges = ['q1 -> q2 [label="yes"];', 'q1 -> q3 [label="no"];', 'q2 -> i4 [label="yes"];',
             'q2 -> i3 [label="no"];', 'q3 -> i2 [label="yes"];', 'q3 -> i1 [label="no"];']
    flow(nodes, edges, "TB")


def holding_flow(months_held: int, lt_months: int | None, result: str, slab_always: bool) -> None:
    """Bought -> held N months -> short- or long-term, for the fund-type page."""
    if slab_always:
        nodes = [_node("b", "Bought"), _node("h", f"Held {months_held} months"),
                 _node("r", "Slab rate\nwhatever the holding period", True, tone=AMBER)]
        edges = ["b -> h;", "h -> r;"]
    else:
        lt = months_held > (lt_months or 0)
        nodes = [_node("b", "Bought"), _node("h", f"Held {months_held} months"),
                 _node("t", f"More than\n{lt_months} months?", shape="diamond"),
                 _node("s", "Short-term", not lt), _node("l", "Long-term", lt),
                 _node("r", result, True, tone=INDIGO)]
        edges = ["b -> h;", "h -> t;", 't -> s [label="no"];', 't -> l [label="yes"];',
                 ("l" if lt else "s") + " -> r;"]
    flow(nodes, edges)


def deadline_flow(status: str) -> None:
    """Where the user is on the AY 2026-27 filing timeline."""
    stage = {"on_time": "a", "belated": "b", "itr_u_only": "c"}.get(status, "a")
    nodes = [_node("a", "On time\nby 31 Jul / 31 Aug 2026", stage == "a"),
             _node("b", "Belated return\nby 31 Dec 2026\nRs 1,000 to 5,000 fee", stage == "b", tone=AMBER),
             _node("c", "Updated return (ITR-U)\nup to 4 years\nextra 25-70% tax", stage == "c", tone=ROSE)]
    flow(nodes, ["a -> b;", "b -> c;"])


def notice_flow(urgency: str) -> None:
    """A generic path through an income-tax notice."""
    expert = urgency == "expert"
    nodes = [_node("n", "Notice\nreceived"), _node("v", "Check it on the\ne-filing portal", True),
             _node("c", "Compare with\nAIS and your return"),
             _node("r", "Respond online\nbefore the due date", True),
             _node("e", "Involve a CA" if expert else "Revise or accept\nif you agree", expert, tone=ROSE)]
    flow(nodes, ["n -> v;", "v -> c;", "c -> r;", "r -> e;"])


def assistant_flow(mode: str) -> None:
    reader = "Claude reads it\n(no maths)" if mode == "claude" else "Keyword rules\nread it (no AI)"
    nodes = [_node("q", "Your question"), _node("x", reader, True, tone=INDIGO),
             _node("c", "Tax engine\ncomputes", True), _node("k", "Rule notes\n(38, dated)"),
             _node("a", "Answer with\nsources", True, tone=INDIGO)]
    flow(nodes, ["q -> x;", "x -> c;", "x -> k;", "c -> a;", "k -> a;"])


# ---- Section artwork ------------------------------------------------------------------------------

def art(group: str, fg: str) -> str:
    """A light line illustration for the right side of each page header."""
    o = f'fill="none" stroke="{fg}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
    s = {
        "Filing": (f'<rect x="40" y="18" width="70" height="92" rx="8" {o}/><path d="M54 42h42M54 56h42M54 70h28" {o}/>'
                   f'<circle cx="112" cy="96" r="20" fill="{fg}" opacity=".12"/><path d="M103 96l7 7 12-14" {o}/>'
                   f'<rect x="128" y="30" width="54" height="70" rx="8" {o} opacity=".45"/>'),
        "Mutual funds": (f'<path d="M20 108h170" {o} opacity=".35"/><path d="M28 96l34-26 28 16 36-40 30 18 26-34" {o}/>'
                         f'<circle cx="182" cy="30" r="5" fill="{fg}"/><circle cx="62" cy="70" r="4" fill="{fg}" opacity=".6"/>'
                         f'<circle cx="126" cy="46" r="4" fill="{fg}" opacity=".6"/>'
                         f'<path d="M28 108V96l34-26 28 16 36-40 30 18 26-34v74z" fill="{fg}" opacity=".08"/>'),
        "Stocks and trading": "".join(
            f'<path d="M{x} {y1}v{h1}" {o}/><rect x="{x - 7}" y="{y2}" width="14" height="{h2}" rx="2" '
            f'fill="{fg}" opacity="{op}"/>' for x, y1, h1, y2, h2, op in
            ((40, 40, 60, 54, 30, .9), (72, 30, 56, 38, 34, .35), (104, 50, 52, 60, 26, .9),
             (136, 22, 60, 32, 36, .35), (168, 14, 56, 22, 30, .9))),
        "After filing": (f'<path d="M110 14l44 16v30c0 28-20 46-44 54-24-8-44-26-44-54V30z" {o}/>'
                         f'<path d="M110 14l44 16v30c0 28-20 46-44 54-24-8-44-26-44-54V30z" fill="{fg}" opacity=".08"/>'
                         f'<path d="M92 62l13 13 24-26" {o}/>'),
        "Ask": (f'<rect x="30" y="20" width="96" height="52" rx="14" {o}/><path d="M50 72l-8 16 22-16" {o}/>'
                f'<rect x="96" y="56" width="92" height="48" rx="14" fill="{fg}" opacity=".12"/>'
                f'<circle cx="124" cy="80" r="3.5" fill="{fg}"/><circle cx="142" cy="80" r="3.5" fill="{fg}"/>'
                f'<circle cx="160" cy="80" r="3.5" fill="{fg}"/><path d="M50 40h56M50 54h36" {o}/>'),
        "Team only": (f'<path d="M30 100V60M62 100V40M94 100V70M126 100V30M158 100V50" {o} stroke-width="10" opacity=".5"/>'),
    }.get("After filing" if group == "About" else group, "")
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 210 124" width="210" height="124">{s}</svg>'
    return f'<img class="hero-art" alt="" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}"/>'

