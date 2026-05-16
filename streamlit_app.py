"""Streamlit fallback UI for the Kargo Media Recommender.

Two modes:
  * If `API_HOST` is set, POSTs to that FastAPI backend.
  * Otherwise calls the chat handler directly in-process, which routes through
    the same stub / real-graph selector as the FastAPI path.

This file is insurance — the React frontend in `web/` is the primary UI.
Keep it functional but don't over-invest.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import streamlit as st


def _resolve_api_url() -> str | None:
    host = os.environ.get("API_HOST")
    if not host:
        return None
    if "://" in host:
        base = host.rstrip("/")
    else:
        port = os.environ.get("API_PORT", "8000")
        base = f"http://{host}:{port}"
    return f"{base}/chat"


def _call_backend(api_url: str, session_id: str, message: str) -> dict[str, Any]:
    import requests  # local import — only required in remote mode

    res = requests.post(
        api_url,
        json={"session_id": session_id, "message": message},
        timeout=60,
    )
    res.raise_for_status()
    return res.json()


def _call_in_process(session_id: str, message: str) -> dict[str, Any]:
    from api.main import chat as chat_handler
    from src.schemas import ChatRequest

    response = chat_handler(ChatRequest(session_id=session_id, message=message))
    return response.model_dump()


def _kpi_label(kpi: str | None) -> str:
    return {"ctr": "CTR (click-through rate)", "in_view_rate": "In-view rate"}.get(kpi or "", "—")


def _fmt_pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _fmt_int(value: int | float | None) -> str:
    if value is None:
        return "—"
    return f"{int(value):,}"


def _render_recommendation(rec: dict[str, Any]) -> None:
    brief = rec["interpreted_brief"]
    with st.container(border=True):
        st.markdown("#### Interpreted brief")
        st.table(
            {
                "Field": ["Advertiser", "Vertical", "KPI", "Geo", "Budget", "Impression goal"],
                "Value": [
                    brief.get("advertiser") or "—",
                    brief.get("vertical") or "—",
                    _kpi_label(brief.get("primary_kpi")),
                    brief.get("geo") or "—",
                    f"${brief['budget_usd']:,.0f}" if brief.get("budget_usd") else "—",
                    _fmt_int(brief.get("impression_goal")),
                ],
            }
        )

        selected = rec.get("selected", [])
        st.markdown(f"#### {'Selected bundle' if len(selected) > 1 else 'Selected'}")
        for c in selected:
            kpi_label = "CTR" if brief.get("primary_kpi") == "ctr" else "In-view rate"
            kpi_value = c["benchmark"]["ctr"] if brief.get("primary_kpi") == "ctr" else c["benchmark"]["in_view_rate"]
            with st.container(border=True):
                st.markdown(f"**{c['product_name']}** · ${c['cpm']:.0f} CPM")
                cols = st.columns(4)
                cols[0].metric(f"{kpi_label} benchmark", _fmt_pct(kpi_value))
                cols[1].metric("Est. imps", _fmt_int(c["estimated_impressions"]))
                cols[2].metric("Risk-adj. imps", _fmt_int(c["risk_adjusted_imps"]))
                cols[3].metric("Required", _fmt_int(c["required_imps"]))

        if rec.get("rejected"):
            with st.expander(f"Rejected alternatives ({len(rec['rejected'])})"):
                for c in rec["rejected"]:
                    st.markdown(
                        f"**{c['product_name']}** · ${c['cpm']:.0f} CPM  \n"
                        f"_{c.get('rejection_reason') or 'No reason provided.'}_"
                    )

        if rec.get("rationale"):
            st.markdown("#### Rationale")
            st.write(rec["rationale"])

        if rec.get("flags"):
            badges = " ".join(f"`{f}`" for f in rec["flags"])
            st.markdown(f"**Flags:** {badges}")


def main() -> None:
    st.set_page_config(page_title="Kargo Media Recommender", layout="wide")
    st.title("Kargo Media Recommender")

    if "session_id" not in st.session_state:
        st.session_state.session_id = uuid.uuid4().hex
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "latest_recommendation" not in st.session_state:
        st.session_state.latest_recommendation = None

    api_url = _resolve_api_url()
    mode_label = f"remote ({api_url})" if api_url else "in-process"
    st.caption(f"Session `{st.session_state.session_id[:8]}` · backend: {mode_label}")

    chat_col, rec_col = st.columns([3, 2])

    with chat_col:
        for m in st.session_state.messages:
            with st.chat_message(m["role"]):
                st.markdown(m["content"])

        prompt = st.chat_input("Paste a brief or answer the follow-up…")
        if prompt:
            st.session_state.messages.append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.markdown(prompt)

            try:
                if api_url:
                    payload = _call_backend(api_url, st.session_state.session_id, prompt)
                else:
                    payload = _call_in_process(st.session_state.session_id, prompt)
            except Exception as exc:  # noqa: BLE001 — surface anything to the UI
                err = f"Request failed: {exc}"
                st.session_state.messages.append({"role": "assistant", "content": err})
                with st.chat_message("assistant"):
                    st.error(err)
            else:
                content = payload.get("content", "")
                st.session_state.messages.append({"role": "assistant", "content": content})
                with st.chat_message("assistant"):
                    st.markdown(content)
                if payload.get("recommendation"):
                    st.session_state.latest_recommendation = payload["recommendation"]

    with rec_col:
        if st.session_state.latest_recommendation:
            _render_recommendation(st.session_state.latest_recommendation)
        else:
            st.info("The recommendation card appears here once the brief is complete.")


if __name__ == "__main__":
    main()
