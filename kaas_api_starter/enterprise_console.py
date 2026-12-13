"""Business workflow client for the standalone KaaS API."""
import os
import requests
import streamlit as st

st.set_page_config(page_title="Scholar Planet | Knowledge Operations", layout="wide")
st.title("Scholar Planet | Knowledge Operations")
st.caption("Source → Transform → Assure → Publish → Maintain")
base = os.environ.get("KAAS_API_URL", "http://127.0.0.1:8001").rstrip("/")
key = st.sidebar.text_input("Role-specific API key", type="password")
page = st.sidebar.radio("Workspace", ["Knowledge registry", "Transformation", "Assurance", "Distribution", "Change impact"])
if not key:
    st.info("Enter an editor, reviewer or consumer API key to use the pilot.")
    st.stop()

def call(method, path, body=None):
    try:
        r = requests.request(method, base + path, headers={"X-API-Key": key}, json=body, timeout=15, allow_redirects=False)
        if not r.ok:
            st.error(f"Request rejected ({r.status_code})")
            return None
        return r.json()
    except (requests.RequestException, ValueError):
        st.error("Knowledge API unavailable or returned an invalid response.")
        return None

if page == "Knowledge registry":
    st.header("Source registry and versions")
    sources = call("GET", "/v1/sources")
    if sources is not None:
        st.dataframe(sources, use_container_width=True)
    with st.form("register"):
        title = st.text_input("Source title")
        body = st.text_area("Extracted knowledge text")
        if st.form_submit_button("Register source"):
            result = call("POST", "/v1/sources", {"title":title,"text":body})
            if result is not None:
                st.json(result)
    with st.form("version"):
        sid = st.text_input("Existing source ID")
        body = st.text_area("Replacement text")
        if st.form_submit_button("Register new version"):
            result = call("POST", f"/v1/sources/{sid}/versions", {"text":body})
            if result is not None:
                st.json(result)
elif page == "Transformation":
    st.header("Build a business knowledge package")
    recipes = call("GET", "/v1/recipes") or {}
    sources = call("GET", "/v1/sources") or []
    if recipes and sources:
        labels = {s["id"]: f"{s['title']} (v{s['latest']})" for s in sources}
        with st.form("package"):
            recipe = st.selectbox("Business workflow", list(recipes), format_func=lambda x: x.replace("_"," ").title())
            audience = st.text_input("Target audience")
            objective = st.text_area("Business objective")
            selected = st.multiselect("Knowledge sources", list(labels), format_func=labels.get)
            if st.form_submit_button("Create evidence-linked draft"):
                result = call("POST", "/v1/packages", {"recipe":recipe,"audience":audience,"objective":objective,"source_ids":selected})
                if result is not None:
                    st.json(result)
elif page == "Assurance":
    st.header("Review and publish")
    packages = call("GET", "/v1/packages")
    if packages is not None:
        st.dataframe(packages, use_container_width=True)
    pid = st.text_input("Package ID")
    if pid:
        item = call("GET", f"/v1/packages/{pid}")
        if item is not None:
            st.json(item)
            note = st.text_area("Reviewer note")
            if st.button("Approve"):
                result = call("POST", f"/v1/packages/{pid}/approve", {"note":note})
                if result is not None:
                    st.success("Approved")
            if st.button("Publish"):
                result = call("POST", f"/v1/packages/{pid}/publish")
                if result is not None:
                    st.success("Published")
elif page == "Distribution":
    st.header("B2B content delivery")
    pid = st.text_input("Published package ID")
    if pid and st.button("Retrieve publication"):
        result = call("GET", f"/v1/published/{pid}")
        if result is not None:
            st.json(result)
    st.code("GET /v1/published/{package_id}\nX-API-Key: <tenant-consumer-key>")
    st.caption("API contract: " + base + "/docs")
else:
    st.header("Knowledge change impact")
    result = call("GET", "/v1/impact")
    if result is not None:
        st.dataframe(result["dependencies"], use_container_width=True)
        st.caption("Stale publications are suspended. Create a new package from the latest source version and review it before publishing.")
