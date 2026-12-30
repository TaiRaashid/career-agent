"""Synthetic scenario viewer. No uploads, profile or job-index reads."""

import asyncio
import json

import httpx
import streamlit as st

from ..evidence import ROOT
from .base import MODELS
from .cases import DEV
from .metrics import assess, baseline
from .quotas import Ledger
from .router import KEYS, Router, configured


async def compare(models, case, cloud):
    ledger = Ledger(ROOT / "llm.sqlite3")
    async with httpx.AsyncClient(trust_env=False) as client:
        router = Router(client, ledger, "CLOUD_PUBLIC" if cloud else "LOCAL_ONLY")
        for model in models:
            with st.container(border=True):
                st.subheader(model)
                result = await router.run(
                    case.request(model),
                    offline=lambda m=model: json.dumps(
                        case.expected if m == "mock" else baseline(case)
                    ),
                )
                if result.value:
                    st.json(result.value.model_dump())
                st.json({**result.model_dump(), **assess(case, result)})
    ledger.db.close()


def render():
    st.subheader("AI evaluation")
    st.caption(
        "Built-in fictional inputs only. Mock returns the label. "
        "Flags are heuristics and cannot certify a draft."
    )
    case = st.selectbox(
        "Development case", DEV, format_func=lambda c: f"{c.task} / {c.question}"
    )
    st.text(case.question)
    st.json(case.evidence)
    models = st.multiselect(
        "Compare up to three models", list(MODELS), default=["rules"], max_selections=3
    )
    cloud = any(MODELS[m] in KEYS for m in models)
    for m in models:
        st.text(
            f"{m} · credentials required and missing"
            if not configured(MODELS[m])
            else f"{m} · configured, availability checked on request"
        )
    consent = not cloud or st.checkbox(
        "Send this synthetic case to the selected cloud providers"
    )
    if st.button("Compare selected models", disabled=not consent or not models):
        asyncio.run(compare(models, case, cloud))
