"""
Reusable Plotly chart builders for the ScamShield AI dashboard.
"""

from typing import Any, Dict, List

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# ── Color palettes ────────────────────────────────────────────────────

# All 11 scam types from the unified SCAM_PERSONA_MAP + UNKNOWN
SCAM_TYPE_COLORS = {
    "KYC_BANKING":      "#e74c3c",
    "DIGITAL_ARREST":   "#9b59b6",
    "JOB_SCAM":         "#3498db",
    "LOTTERY_PRIZE":    "#f39c12",
    "TECH_SUPPORT":     "#1abc9c",
    "SEXTORTION":       "#e67e22",
    "INVESTMENT_SCAM":  "#2ecc71",
    "INSURANCE_SCAM":   "#27ae60",
    "ROMANCE_SCAM":     "#e91e63",
    "LOAN_SCAM":        "#00bcd4",
    "CUSTOM_DUTY":      "#795548",
    "UNKNOWN":          "#95a5a6",
}

STATE_COLORS = {
    "INITIAL":             "#e74c3c",
    "ENGAGING":            "#f39c12",
    "COMPLIANT":           "#3498db",
    "EXTRACTING":          "#9b59b6",
    "EXTRACTION_SUCCESS":  "#2ecc71",
}

STRATEGY_COLORS = {
    "BUILDING_TRUST": "#3498db",
    "EXTRACTING":     "#f39c12",
    "DIRECT_PROBE":   "#e74c3c",
    "PIVOTING":       "#2ecc71",
}

# Evidence type → color mapping (used by simulation.py for highlighting)
EV_TYPE_COLORS = {
    "upi":     "#e74c3c",
    "bank":    "#9b59b6",
    "phone":   "#3498db",
    "email":   "#f39c12",
    "ifsc":    "#1abc9c",
    "crypto":  "#e67e22",
    "aadhaar": "#2ecc71",
    "pan":     "#00bcd4",
    "amount":  "#795548",
}

# All evidence field names (camelCase) for dashboard-wide iteration
ALL_EVIDENCE_FIELDS = [
    "upiIds", "bankAccounts", "phoneNumbers", "phishingLinks",
    "emailAddresses", "suspiciousKeywords",
    "ifscCodes", "cryptoWallets", "aadhaarNumbers", "panNumbers", "amounts",
]


# ── Chart builders ────────────────────────────────────────────────────

def scam_type_pie(sessions: List[Dict[str, Any]]) -> go.Figure:
    """Pie chart of scam type distribution."""
    types = [s.get("scam_type", "UNKNOWN") or "UNKNOWN" for s in sessions]
    df = pd.DataFrame({"scam_type": types})
    counts = df["scam_type"].value_counts().reset_index()
    counts.columns = ["scam_type", "count"]

    fig = px.pie(
        counts,
        values="count",
        names="scam_type",
        color="scam_type",
        color_discrete_map=SCAM_TYPE_COLORS,
        hole=0.4,
    )
    fig.update_layout(margin=dict(t=30, b=10, l=10, r=10), height=350)
    fig.update_traces(textposition="inside", textinfo="percent+label")
    return fig


def confidence_histogram(sessions: List[Dict[str, Any]]) -> go.Figure:
    """Histogram of confidence scores."""
    scores = [s.get("confidence", 0) for s in sessions]
    fig = px.histogram(
        x=scores,
        nbins=20,
        labels={"x": "Confidence Score", "y": "Sessions"},
        color_discrete_sequence=["#3498db"],
    )
    fig.update_layout(
        margin=dict(t=30, b=10, l=10, r=10),
        height=300,
        xaxis_title="Confidence",
        yaxis_title="Count",
        bargap=0.05,
    )
    return fig


def messages_histogram(sessions: List[Dict[str, Any]]) -> go.Figure:
    """Histogram of message counts per session."""
    counts = [s.get("message_count", 0) for s in sessions]
    fig = px.histogram(
        x=counts,
        nbins=15,
        labels={"x": "Messages", "y": "Sessions"},
        color_discrete_sequence=["#9b59b6"],
    )
    fig.update_layout(
        margin=dict(t=30, b=10, l=10, r=10),
        height=300,
        xaxis_title="Messages per Session",
        yaxis_title="Count",
        bargap=0.05,
    )
    return fig


def strategy_state_bar(sessions: List[Dict[str, Any]]) -> go.Figure:
    """Bar chart of strategy state distribution."""
    states = [s.get("strategy_state", "BUILDING_TRUST") for s in sessions]
    df = pd.DataFrame({"strategy": states})
    counts = df["strategy"].value_counts().reset_index()
    counts.columns = ["strategy", "count"]

    fig = px.bar(
        counts,
        x="strategy",
        y="count",
        color="strategy",
        color_discrete_map=STRATEGY_COLORS,
    )
    fig.update_layout(
        margin=dict(t=30, b=10, l=10, r=10),
        height=300,
        xaxis_title="Strategy State",
        yaxis_title="Sessions",
        showlegend=False,
    )
    return fig


def session_timeline(sessions: List[Dict[str, Any]]) -> go.Figure:
    """Timeline of sessions created over time."""
    timestamps = []
    for s in sessions:
        ts = s.get("created_at")
        if ts:
            timestamps.append(pd.to_datetime(ts, errors="coerce"))

    if not timestamps:
        fig = go.Figure()
        fig.update_layout(
            annotations=[
                dict(text="No timeline data available", showarrow=False, font_size=14)
            ],
            height=300,
        )
        return fig

    df = pd.DataFrame({"created_at": timestamps}).dropna()
    df["date"] = df["created_at"].dt.date
    daily = df.groupby("date").size().reset_index(name="sessions")

    fig = px.bar(
        daily,
        x="date",
        y="sessions",
        color_discrete_sequence=["#2ecc71"],
    )
    fig.update_layout(
        margin=dict(t=30, b=10, l=10, r=10),
        height=300,
        xaxis_title="Date",
        yaxis_title="Sessions Created",
    )
    return fig


# ── Funnel chart (#4) ────────────────────────────────────────────────

def session_funnel(sessions: List[Dict[str, Any]]) -> go.Figure:
    """
    Funnel showing session progression through pipeline states.

    Stages: Total → Engaging → Extracting → Extraction Success → Callback Sent
    """
    total = len(sessions)
    if total == 0:
        fig = go.Figure()
        fig.update_layout(height=350)
        return fig

    engaging = sum(1 for s in sessions if s.get("state") in (
        "ENGAGING", "COMPLIANT", "EXTRACTING", "EXTRACTION_SUCCESS",
    ))
    extracting = sum(1 for s in sessions if s.get("state") in (
        "EXTRACTING", "EXTRACTION_SUCCESS",
    ))
    extraction_success = sum(
        1 for s in sessions if s.get("state") == "EXTRACTION_SUCCESS"
    )
    callback_sent = sum(1 for s in sessions if s.get("callback_sent"))

    stages = ["Received", "Engaging", "Extracting", "Extraction Success", "Callback Sent"]
    values = [total, engaging, extracting, extraction_success, callback_sent]
    colors = ["#3498db", "#f39c12", "#9b59b6", "#2ecc71", "#27ae60"]

    fig = go.Figure(go.Funnel(
        y=stages,
        x=values,
        textinfo="value+percent initial",
        marker=dict(color=colors),
        connector=dict(line=dict(color="#cccccc", width=1)),
    ))
    fig.update_layout(
        margin=dict(t=30, b=10, l=10, r=10),
        height=350,
    )
    return fig


def evidence_yield_bar(sessions: List[Dict[str, Any]]) -> go.Figure:
    """Bar chart showing how many sessions yielded each evidence type."""
    field_labels = {
        "upiIds": "UPI IDs",
        "bankAccounts": "Bank Accounts",
        "phoneNumbers": "Phone Numbers",
        "phishingLinks": "Phishing Links",
        "emailAddresses": "Emails",
        "suspiciousKeywords": "Suspicious Keywords",
        "ifscCodes": "IFSC Codes",
        "cryptoWallets": "Crypto Wallets",
        "aadhaarNumbers": "Aadhaar Numbers",
        "panNumbers": "PAN Numbers",
        "amounts": "Amounts",
    }

    counts = {}
    for field, label in field_labels.items():
        n = sum(
            1 for s in sessions
            if s.get("extracted_evidence", {}).get(field)
        )
        if n > 0:
            counts[label] = n

    if not counts:
        fig = go.Figure()
        fig.update_layout(
            annotations=[dict(text="No evidence extracted yet", showarrow=False, font_size=14)],
            height=300,
        )
        return fig

    labels = list(counts.keys())
    values = list(counts.values())

    fig = px.bar(
        x=labels, y=values,
        labels={"x": "Evidence Type", "y": "Sessions"},
        color_discrete_sequence=["#e74c3c"],
    )
    fig.update_layout(
        margin=dict(t=30, b=10, l=10, r=10),
        height=300,
        xaxis_title="Evidence Type",
        yaxis_title="Sessions with This Evidence",
    )
    return fig


# ── Force-directed network graph (#7) ─────────────────────────────────

def evidence_network_graph(evidence_items: List[Dict[str, Any]]) -> go.Figure:
    """
    Force-directed network graph showing connections between evidence and sessions.

    Uses networkx spring_layout for positioning instead of circular layout.
    Nodes: evidence items (diamonds) + sessions (circles)
    Edges: evidence-session links
    """
    if not evidence_items:
        fig = go.Figure()
        fig.update_layout(
            annotations=[
                dict(text="No evidence data available", showarrow=False, font_size=14)
            ],
            height=500,
        )
        return fig

    import networkx as nx

    G = nx.Graph()

    evidence_labels = []
    session_labels = set()

    for item in evidence_items:
        ev_label = f"{item.get('type', '?').upper()}: {item.get('value', '?')}"
        ev_type = item.get("type", "unknown")
        G.add_node(ev_label, kind="evidence", ev_type=ev_type)
        evidence_labels.append(ev_label)

        for sess in item.get("sessions", []):
            short_sess = sess[:16] + "..." if len(sess) > 16 else sess
            if short_sess not in session_labels:
                G.add_node(short_sess, kind="session")
                session_labels.add(short_sess)
            G.add_edge(ev_label, short_sess)

    if len(G.nodes) == 0:
        fig = go.Figure()
        fig.update_layout(height=500)
        return fig

    # Force-directed layout
    pos = nx.spring_layout(G, k=1.5, iterations=50, seed=42)

    # Edge traces
    edge_x, edge_y = [], []
    for u, v in G.edges():
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])

    edge_trace = go.Scatter(
        x=edge_x, y=edge_y,
        mode="lines",
        line=dict(width=0.8, color="#dddddd"),
        hoverinfo="none",
    )

    # Evidence node trace (grouped by type for coloring)
    ev_nodes = [n for n in G.nodes if G.nodes[n].get("kind") == "evidence"]
    ev_x = [pos[n][0] for n in ev_nodes]
    ev_y = [pos[n][1] for n in ev_nodes]
    ev_colors = [EV_TYPE_COLORS.get(G.nodes[n].get("ev_type", ""), "#e74c3c") for n in ev_nodes]
    ev_sizes = [12 + 2 * G.degree(n) for n in ev_nodes]  # bigger if more connections
    ev_hover = [
        f"<b>{n}</b><br>Connected sessions: {G.degree(n)}"
        for n in ev_nodes
    ]

    evidence_trace = go.Scatter(
        x=ev_x, y=ev_y,
        mode="markers",
        marker=dict(size=ev_sizes, color=ev_colors, symbol="diamond", line=dict(width=1, color="white")),
        text=ev_nodes,
        hovertext=ev_hover,
        hoverinfo="text",
        name="Evidence",
    )

    # Session node trace
    sess_nodes = [n for n in G.nodes if G.nodes[n].get("kind") == "session"]
    sess_x = [pos[n][0] for n in sess_nodes]
    sess_y = [pos[n][1] for n in sess_nodes]
    sess_sizes = [8 + 2 * G.degree(n) for n in sess_nodes]
    sess_hover = [
        f"<b>Session:</b> {n}<br>Evidence links: {G.degree(n)}"
        for n in sess_nodes
    ]

    session_trace = go.Scatter(
        x=sess_x, y=sess_y,
        mode="markers",
        marker=dict(size=sess_sizes, color="#3498db", symbol="circle", line=dict(width=1, color="white")),
        text=sess_nodes,
        hovertext=sess_hover,
        hoverinfo="text",
        name="Sessions",
    )

    fig = go.Figure(data=[edge_trace, evidence_trace, session_trace])
    fig.update_layout(
        showlegend=True,
        margin=dict(t=30, b=10, l=10, r=10),
        height=550,
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        hovermode="closest",
    )
    return fig
