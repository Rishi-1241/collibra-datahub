import json
import time
from pathlib import Path

import streamlit as st

from collibra_client import CollibraClient
from stitcher import Stitcher
from raw_store import save_json, load_json

RAW_DIR = Path("output/raw")
STITCHED_DIR = Path("output/stitched")

COMMUNITIES_FILE = RAW_DIR / "communities.json"
DOMAINS_FILE = RAW_DIR / "domains.json"
ASSETS_FILE = RAW_DIR / "assets.json"
GLOSSARY_ASSETS_FILE = RAW_DIR / "glossary_assets.json"
ATTRIBUTES_FILE = RAW_DIR / "attributes.json"
DATA_DICTIONARY_FILE = RAW_DIR / "data_dictionary_attributes.json"
RELATIONS_FILE = RAW_DIR / "relations.json"
STITCHED_FILE = STITCHED_DIR / "stitched_assets.json"

st.set_page_config(
    page_title="Collibra → DataHub Migration",
    page_icon="🔗",
    layout="wide",
)

STEPS = ["🔐 Connect", "📦 Extract", "🧵 Stitch"]

if "step" not in st.session_state:
    st.session_state.step = 0
if "client" not in st.session_state:
    st.session_state.client = None
if "extracted" not in st.session_state:
    st.session_state.extracted = {}
if "stitched" not in st.session_state:
    st.session_state.stitched = None


def make_client(url: str, username: str, password: str, page_size: int, verify_ssl: bool) -> CollibraClient:
    return CollibraClient(
        base_url=url,
        username=username,
        password=password,
        page_size=page_size,
        verify_ssl=verify_ssl,
    )


def step_indicator():
    cols = st.columns(len(STEPS))
    for i, (col, label) in enumerate(zip(cols, STEPS)):
        if i < st.session_state.step:
            col.success(f"✅ {label}")
        elif i == st.session_state.step:
            col.info(f"▶ {label}")
        else:
            col.markdown(
                f"<div style='text-align:center;color:#888;padding:8px;border:1px solid #ddd;border-radius:6px;'>{label}</div>",
                unsafe_allow_html=True,
            )
    st.markdown("---")


# ─── STEP 0 : CONNECT ────────────────────────────────────────────────────────

def page_connect():
    st.title("🔐 Connect to Collibra")
    st.markdown("Enter your Collibra instance credentials to begin.")

    with st.form("connect_form"):
        col1, col2 = st.columns([2, 1])
        with col1:
            url = st.text_input("Collibra Base URL", placeholder="https://your-instance.collibra.com")
        with col2:
            page_size = st.number_input("Page size", min_value=10, max_value=500, value=100, step=10)

        col3, col4 = st.columns(2)
        with col3:
            username = st.text_input("Username")
        with col4:
            password = st.text_input("Password", type="password")

        verify_ssl = st.checkbox("Verify SSL", value=True)
        submitted = st.form_submit_button("Test Connection & Continue →", use_container_width=True)

    if submitted:
        if not url or not username or not password:
            st.error("Please fill in all fields.")
            return

        with st.spinner("Testing connection to Collibra…"):
            try:
                client = make_client(url, username, password, int(page_size), verify_ssl)
                # Lightweight connectivity probe — fetch 1 domain
                client._get(CollibraClient.ENDPOINTS["domains"], params={"limit": 1, "offset": 0})
                st.session_state.client = client
                st.session_state.step = 1
                st.success("✅ Connection successful!")
                time.sleep(0.5)
                st.rerun()
            except Exception as exc:
                st.error(f"Connection failed: {exc}")


# ─── STEP 1 : EXTRACT ────────────────────────────────────────────────────────

ENDPOINT_META = [
    ("communities",   "Communities",              "/rest/2.0/communities",                     "🏘"),
    ("domains",       "Domains",                  "/rest/2.0/domains",                         "📁"),
    ("assets",        "Assets & Tables",          "/rest/2.0/assets  (scoped · page_size)",    "🗂"),
    ("glossary",      "Business Glossary",        "/rest/2.0/assets?type=Glossary",            "📖"),
    ("attributes",    "Classifications",          "/rest/2.0/attributes  (scoped · page_size)","🏷"),
    ("data_dict",     "Data Dictionary",          "/rest/2.0/attributes?type=DataDictionary",  "📋"),
    ("relations",     "Data Lineage",             "/rest/2.0/relations  (scoped · page_size)", "🔀"),
]


def fetch_all(client: CollibraClient, limit_assets: int | None) -> dict:
    data: dict = {}
    progress = st.progress(0, text="Starting extraction…")
    status_col = st.empty()

    steps = [
        ("communities",  lambda: client.get_communities()),
        ("domains",      lambda: client.get_domains()),
        ("assets",       lambda: client.get_assets(max_items=limit_assets)),
        ("glossary",     lambda: client.get_glossary_assets(max_items=limit_assets)),
        ("attributes",   lambda: client.get_attributes()),
        ("data_dict",    lambda: client.get_data_dictionary_attributes()),
        ("relations",    lambda: client.get_relations()),
    ]

    for idx, (key, fn) in enumerate(steps):
        label = next(m[1] for m in ENDPOINT_META if m[0] == key)
        status_col.info(f"Fetching **{label}**…")
        t0 = time.time()
        try:
            result = fn()
            data[key] = result
            elapsed = time.time() - t0
            status_col.success(f"✅ {label}: **{len(result):,}** records  ({elapsed:.1f}s)")
        except Exception as exc:
            data[key] = []
            status_col.warning(f"⚠️ {label} failed: {exc}")
        progress.progress((idx + 1) / len(steps), text=f"{idx+1}/{len(steps)} endpoints done")

    progress.empty()
    status_col.empty()
    return data


def page_extract():
    st.title("📦 Extract from Collibra")

    with st.sidebar:
        st.header("⚙️ Extraction options")
        limit = st.checkbox("Limit assets to 100", value=False, help="Scopes Assets, Glossary to first 100 records")
        limit_assets = 100 if limit else None
        st.caption("Other endpoints (communities, domains, attributes, lineage) are always fetched fully.")

    if st.session_state.extracted:
        st.success("✅ Data already extracted — scroll down to inspect or re-extract.")
        _render_extract_dashboard(st.session_state.extracted)

        if st.button("🔄 Re-extract", use_container_width=True):
            st.session_state.extracted = {}
            st.rerun()

        if st.button("Continue to Stitch →", use_container_width=True, type="primary"):
            st.session_state.step = 2
            st.rerun()
        return

    if st.button("▶ Start Extraction", use_container_width=True, type="primary"):
        client: CollibraClient = st.session_state.client
        data = fetch_all(client, limit_assets)
        st.session_state.extracted = data

        RAW_DIR.mkdir(parents=True, exist_ok=True)
        save_json(COMMUNITIES_FILE, data.get("communities", []))
        save_json(DOMAINS_FILE,     data.get("domains", []))
        save_json(ASSETS_FILE,      data.get("assets", []))
        save_json(GLOSSARY_ASSETS_FILE, data.get("glossary", []))
        save_json(ATTRIBUTES_FILE,  data.get("attributes", []))
        save_json(DATA_DICTIONARY_FILE, data.get("data_dict", []))
        save_json(RELATIONS_FILE,   data.get("relations", []))

        st.rerun()


def _render_extract_dashboard(data: dict):
    st.markdown("### 📊 Extraction Summary")

    metric_cols = st.columns(len(ENDPOINT_META))
    for col, (key, label, _, icon) in zip(metric_cols, ENDPOINT_META):
        count = len(data.get(key, []))
        col.metric(f"{icon} {label}", f"{count:,}")

    st.markdown("---")
    st.markdown("### 🔍 Inspect Raw Responses")

    for key, label, endpoint, icon in ENDPOINT_META:
        records = data.get(key, [])
        with st.expander(f"{icon} **{label}** — `{endpoint}` — {len(records):,} records"):
            if not records:
                st.info("No records returned.")
                continue

            view_n = st.slider(
                f"Records to show ({label})",
                min_value=1,
                max_value=min(len(records), 100),
                value=min(5, len(records)),
                key=f"slider_{key}",
            )
            st.json(records[:view_n])

    st.markdown("---")
    if st.button("Continue to Stitch →", use_container_width=True, type="primary", key="continue_after_inspect"):
        st.session_state.step = 2
        st.rerun()


# ─── STEP 2 : STITCH ─────────────────────────────────────────────────────────

def page_stitch():
    st.title("🧵 Stitch Assets")

    data = st.session_state.extracted
    if not data:
        st.warning("No extracted data found. Please run extraction first.")
        if st.button("← Back to Extract"):
            st.session_state.step = 1
            st.rerun()
        return

    total_assets = len(data.get("assets", [])) + len(data.get("glossary", []))
    total_attrs = len(data.get("attributes", [])) + len(data.get("data_dict", []))
    total_relations = len(data.get("relations", []))

    st.markdown("### 📥 Input summary")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("🏘 Communities", len(data.get("communities", [])))
    c2.metric("📁 Domains",     len(data.get("domains", [])))
    c3.metric("🗂 Assets",      total_assets)
    c4.metric("🏷 Attributes",  total_attrs)
    c5.metric("🔀 Relations",   total_relations)

    st.markdown("---")

    if st.session_state.stitched is not None:
        st.success("✅ Stitching already completed.")
        _render_stitch_dashboard(st.session_state.stitched)

        if st.button("🔄 Re-stitch", use_container_width=True):
            st.session_state.stitched = None
            st.rerun()
        return

    if st.button("▶ Start Stitching", use_container_width=True, type="primary"):
        with st.spinner("Stitching all entities together…"):
            stitcher = Stitcher()
            stitched = stitcher.stitch(
                domains_raw=data.get("domains", []),
                communities_raw=data.get("communities", []),
                assets_raw=data.get("assets", []),
                glossary_assets_raw=data.get("glossary", []),
                attributes_raw=data.get("attributes", []),
                data_dictionary_attributes_raw=data.get("data_dict", []),
                relations_raw=data.get("relations", []),
            )
            STITCHED_DIR.mkdir(parents=True, exist_ok=True)
            save_json(STITCHED_FILE, stitched)
            st.session_state.stitched = stitched
        st.rerun()


def _render_stitch_dashboard(stitched: list):
    glossary_count = sum(1 for a in stitched if a.get("is_glossary"))
    dataset_count = len(stitched) - glossary_count
    with_attrs = sum(1 for a in stitched if a.get("attributes"))
    with_dd = sum(1 for a in stitched if a.get("data_dictionary_attributes"))
    with_out_rel = sum(1 for a in stitched if a.get("outgoing_relations"))
    with_in_rel = sum(1 for a in stitched if a.get("incoming_relations"))
    with_community = sum(1 for a in stitched if a.get("community_name"))

    st.markdown("### 📊 Stitching Dashboard")

    row1 = st.columns(4)
    row1[0].metric("🧩 Total Stitched Assets", f"{len(stitched):,}")
    row1[1].metric("📖 Glossary Terms",         f"{glossary_count:,}")
    row1[2].metric("🗂 Datasets / Tables",       f"{dataset_count:,}")
    row1[3].metric("🏘 With Community",          f"{with_community:,}")

    row2 = st.columns(4)
    row2[0].metric("🏷 With Classifications",    f"{with_attrs:,}")
    row2[1].metric("📋 With Data Dictionary",    f"{with_dd:,}")
    row2[2].metric("→ With Outgoing Relations",  f"{with_out_rel:,}")
    row2[3].metric("← With Incoming Relations",  f"{with_in_rel:,}")

    st.markdown("---")

    st.markdown("### 🔍 Inspect Stitched Assets")

    col_filter1, col_filter2 = st.columns(2)
    with col_filter1:
        type_filter = st.selectbox(
            "Filter by type",
            ["All", "Glossary Terms", "Datasets / Tables"],
        )
    with col_filter2:
        domain_names = sorted({a.get("domain_name") or "—" for a in stitched})
        domain_filter = st.selectbox("Filter by domain", ["All"] + domain_names)

    filtered = stitched
    if type_filter == "Glossary Terms":
        filtered = [a for a in filtered if a.get("is_glossary")]
    elif type_filter == "Datasets / Tables":
        filtered = [a for a in filtered if not a.get("is_glossary")]
    if domain_filter != "All":
        filtered = [a for a in filtered if (a.get("domain_name") or "—") == domain_filter]

    st.caption(f"Showing **{len(filtered):,}** of {len(stitched):,} assets")

    view_n = st.slider("Assets to preview", min_value=1, max_value=min(len(filtered), 50), value=min(5, max(1, len(filtered))))

    for asset in filtered[:view_n]:
        label = asset.get("name") or asset.get("asset_id")
        tag = "📖 Glossary" if asset.get("is_glossary") else "🗂 Dataset"
        domain = asset.get("domain_name") or "—"
        with st.expander(f"{tag}  **{label}**  ·  domain: `{domain}`"):
            st.json(asset)

    st.markdown("---")
    st.success(f"✅ Stitched output saved to `{STITCHED_FILE}`")


# ─── ROUTER ──────────────────────────────────────────────────────────────────

step_indicator()

if st.session_state.step == 0:
    page_connect()
elif st.session_state.step == 1:
    page_extract()
elif st.session_state.step == 2:
    page_stitch()
