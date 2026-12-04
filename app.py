"""Streamlit interface for the Data-to-Narrative Analyst.

Run:  streamlit run app.py
"""
import json
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from analyst import analyze, to_markdown

load_dotenv()
st.set_page_config(page_title="Data-to-Narrative Analyst", page_icon="📊")
st.title("📊 Data-to-Narrative Analyst")
st.caption("Upload a CSV. The analyst writes SQL, checks every result, and summarizes only verified numbers.")

samples = {p.name: p for p in sorted(Path("data").glob("*.csv"))}
choice = st.selectbox("Dataset", ["Upload my own"] + list(samples))
upload = st.file_uploader("CSV file", type="csv") if choice == "Upload my own" else None
question = st.text_input("Question (leave empty to let the analyst choose 3 questions)")

if st.button("Analyze", type="primary"):
    if choice == "Upload my own":
        if not upload:
            st.warning("Please upload a CSV first.")
            st.stop()
        tmp = Path(tempfile.mkdtemp()) / upload.name
        tmp.write_bytes(upload.getvalue())
        path = tmp
    else:
        path = samples[choice]

    with st.spinner("Writing queries, running them, and checking the numbers..."):
        report = analyze(path, question or None)

    st.markdown(to_markdown(report))

    st.subheader("Show the work")
    for a in report["answers"]:
        with st.expander(f"{'✅' if a['ok'] else '❌'} {a['question']}  (attempts: {a['attempts']})"):
            if a["sql"]:
                st.code(a["sql"], language="sql")
                st.dataframe(a["rows"])
            for w in a["warnings"]:
                st.warning(w)

    checks = report.get("checks", {})
    c1, c2, c3 = st.columns(3)
    c1.metric("Ungrounded numbers (first draft → final)",
              f"{checks.get('first_draft_ungrounded', '-')} → {checks.get('final_ungrounded', '-')}")
    c2.metric("LLM calls", report["usage"]["llm_calls"])
    c3.metric("Est. cost", f"${report['usage']['est_cost_usd']:.4f}")

    if report.get("trace"):
        st.download_button("Download replayable trace (JSON)", Path(report["trace"]).read_text(),
                           file_name=Path(report["trace"]).name, mime="application/json")
