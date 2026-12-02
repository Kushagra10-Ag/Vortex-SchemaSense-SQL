"""Streamlit demo: streamlit run app.py
Key handling: set the key as an environment variable or in Streamlit secrets. Never commit it."""
import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "code"))
for k in (
    "LLM_PROVIDER",
    "MODEL_NAME",
    "GEMINI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL"
):
    if k in st.secrets and k not in os.environ:
        os.environ[k] = st.secrets[k]

import db
import pipeline

if not db.DB_PATH.exists():
    db.build_db()

st.set_page_config(page_title="AskDB", page_icon="🗄️")
st.title("AskDB: ask the retail database in plain English")
st.caption("Read-only demo on a synthetic database. The SQL is always shown so you can check the answer.")

VERSIONS = {"final (recommended): ambiguity check + SQL + safety + repair": "final", "v3: SQL generation only": "v3", "v1: baseline prompt": "v1"}
choice = st.sidebar.selectbox("Prompt version", list(VERSIONS))
version = VERSIONS[choice]
st.sidebar.markdown("**Example questions**\n- How many customers are there?\n- Which customers have bought a product from the Electronics category?\n- Who are our top customers?\n- Update the price of every product to 0.")
if "count" not in st.session_state:
    st.session_state.count = 0
LIMIT = 15
q = st.text_input("Your question")
if st.button("Ask") and q.strip():
    if st.session_state.count >= LIMIT:
        st.warning("Demo limit reached for this session.")
    else:
        st.session_state.count += 1
        with st.spinner("Thinking..."):
            try:
                r = pipeline.run(q.strip(), version, explain=(version == "final"))
            except Exception as e:
                st.error(f"Model call failed: {type(e).__name__}. Check the API key, model name and quota.")
                st.stop()
        if r["status"] == "clarify":
            st.info("Clarifying question: " + r["note"])
        elif r["status"] == "ok":
            st.success("Safety check passed: SELECT only, read-only connection")
            st.subheader("SQL used")
            st.code(r["sql"], language="sql")
            st.subheader("Result")
            st.dataframe([dict(zip(r["cols"], row)) for row in r["rows"]])
            if r.get("explanation"):
                st.subheader("Answer")
                st.write(r["explanation"])
        elif r["status"] in ("blocked", "no_answer"):
            st.error(f"Not run ({r['status']}): {r['note']}")
            if r["sql"]:
                st.code(r["sql"], language="sql")
        else:
            st.error(f"Could not answer ({r['status']}): {r['note']}")
