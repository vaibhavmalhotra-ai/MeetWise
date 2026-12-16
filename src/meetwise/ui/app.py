"""Streamlit UI placeholder. Run with: streamlit run src/meetwise/ui/app.py"""

import os

import requests
import streamlit as st

API = os.getenv("MEETWISE_API", "http://localhost:8000")

st.set_page_config(page_title="MeetWise", layout="wide")
st.title("MeetWise")
st.caption("Evidence-linked meeting intelligence (skeleton)")

meeting_id = st.text_input("Meeting ID", "demo")
transcript = st.text_area("Paste a transcript (one `Speaker: text` per line)", height=200)

if st.button("Import") and transcript.strip():
    r = requests.post(f"{API}/meetings", json={"meeting_id": meeting_id, "transcript": transcript})
    if r.ok:
        st.success(f"Imported {r.json()['turns']} turns")
        meeting = requests.get(f"{API}/meetings/{meeting_id}").json()
        for t in meeting["turns"]:
            st.markdown(f"`{t['turn_id']}` **{t['speaker']}**: {t['text']}")
    else:
        st.error(r.json().get("detail", "Import failed"))
