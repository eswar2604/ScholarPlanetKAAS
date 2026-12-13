from datetime import datetime
import os
import time
import streamlit as st

from db import (
    SERVICE_CONFIGS,
    TIER_CAPS,
    add_source,
    clear_all_sources,
    deduct_credits,
    delete_source,
    evaluate_policy_risk,
    get_balance,
    init_db,
    list_applications,
    list_prompt_templates,
    list_sources,
    list_transactions,
    reset_prompt_template,
    sanction_application,
    save_prompt_template,
    submit_application,
    update_source,
)
from llm_client import generate_with_oss_llm, test_oss_llm
from media_generators import build_podcast_mp3, build_pptx_bytes, build_video_mp4
from pdf_parser import extract_text_from_upload

SP_LOGO_URL = "https://media.gcapworld.com/exportedexcelfiles/web_images/gallery/642267b49b6ad.png"

st.set_page_config(
    page_title="Scholar Planet — AI Knowledge Studio & Credits Sanctioner",
    page_icon=SP_LOGO_URL,
    layout="wide",
)

st.markdown(
    """
    <style>
    .stApp {
        background: radial-gradient(circle at top right, #231147 0%, #0D061A 55%);
    }
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #170B2E 0%, #0D061A 100%);
        border-right: 1px solid rgba(139, 92, 246, 0.25);
    }
    .sp-hero {
        display: flex;
        align-items: center;
        gap: 16px;
        padding: 14px 20px;
        border-radius: 16px;
        background: linear-gradient(90deg, rgba(109, 40, 217, 0.28) 0%, rgba(76, 29, 149, 0.14) 100%);
        border: 1px solid rgba(167, 139, 250, 0.3);
        margin-bottom: 18px;
    }
    .sp-hero img {
        height: 48px;
        width: auto;
        border-radius: 10px;
        background: rgba(255, 255, 255, 0.95);
        padding: 4px 8px;
    }
    .sp-hero-title {
        font-size: 1.45rem;
        font-weight: 700;
        color: #F5F3FF;
        margin: 0;
        line-height: 1.2;
    }
    .sp-hero-sub {
        font-size: 0.85rem;
        color: #C4B5FD;
        margin: 2px 0 0 0;
    }
    div[data-testid="stMetric"] {
        background: rgba(139, 92, 246, 0.1);
        border: 1px solid rgba(167, 139, 250, 0.25);
        border-radius: 12px;
        padding: 10px 14px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

init_db()

if "artifacts" not in st.session_state:
    st.session_state["artifacts"] = []
if "active_artifact_idx" not in st.session_state:
    st.session_state["active_artifact_idx"] = 0
if "llm_provider" not in st.session_state:
    st.session_state["llm_provider"] = "ollama"
if "llm_endpoint" not in st.session_state:
    st.session_state["llm_endpoint"] = os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434")
if "llm_model" not in st.session_state:
    st.session_state["llm_model"] = "qwen2.5:1.5b"
if "llm_api_key" not in st.session_state:
    st.session_state["llm_api_key"] = ""
if "discovered_models" not in st.session_state:
    st.session_state["discovered_models"] = []

balance = get_balance()
applications = list_applications()
pending_count = sum(1 for a in applications if a["status"] == "pending")

# ---------------- SIDEBAR: WALLET & OPEN-SOURCE LLM ENGINE ----------------
with st.sidebar:
    st.image(SP_LOGO_URL, width=140)
    st.markdown("### Scholar Planet")
    st.caption("AI Knowledge Studio & Credits Sanctioner")

    st.metric("Available Credit Balance", f"{balance:,} cr")
    if pending_count > 0:
        st.info(f"{pending_count} credit application(s) pending review")

    st.divider()
    st.subheader("🤖 AI / LLM Engine")
    provider = st.selectbox(
        "Provider",
        options=["google-ai", "ollama", "openai-compatible", "heuristic"],
        format_func=lambda x: {
            "google-ai": "Google AI (Fast Gemini / Gemma)",
            "ollama": "Ollama (Local Open-Source)",
            "openai-compatible": "OpenAI-Compatible OSS (LM Studio / vLLM / Groq)",
            "heuristic": "Offline Python Heuristic (Fallback)",
        }[x],
        key="llm_provider",
    )

    if provider != "heuristic":
        if provider == "google-ai":
            endpoint = "https://generativelanguage.googleapis.com"
            api_key = st.text_input(
                "Google AI Studio API Key",
                type="password",
                placeholder="AIza...",
                key="llm_api_key",
            )
            default_models = [
                "gemini-2.5-flash",
                "gemini-2.5-flash-lite",
                "gemma-3-27b-it",
                "gemma-3-12b-it",
            ]
        else:
            default_ep = "http://localhost:11434" if provider == "ollama" else "http://localhost:1234/v1"
            endpoint = st.text_input("Endpoint URL", value=st.session_state["llm_endpoint"] or default_ep, key="llm_endpoint")
            api_key = ""
            if provider == "openai-compatible":
                api_key = st.text_input("API Key (optional)", type="password", key="llm_api_key")
            default_models = ["qwen2.5:1.5b", "gemma4:12b", "llama3.2:3b", "llama3.2:1b"]

        model_options = st.session_state["discovered_models"] or default_models
        model = st.text_input("Model Name", value=st.session_state["llm_model"], key="llm_model")
        if model_options:
            picked = st.selectbox("Quick Pick Model", options=["(keep current)"] + model_options)
            if picked != "(keep current)" and picked != model:
                st.session_state["llm_model"] = picked
                st.rerun()

        if st.button("Test LLM Connection", use_container_width=True):
            ok, models, msg = test_oss_llm(provider, endpoint, api_key)
            if ok:
                st.success(msg)
                if models:
                    st.session_state["discovered_models"] = models
            else:
                st.error(msg)
    else:
        st.caption("Using built-in Python extractive engine (no LLM server needed).")

# ---------------- TOP BRAND HEADER ----------------
st.markdown(
    f"""
    <div class="sp-hero">
        <img src="{SP_LOGO_URL}" alt="Scholar Planet Logo" />
        <div>
            <p class="sp-hero-title">Scholar Planet</p>
            <p class="sp-hero-sub">Source-Grounded AI Studio (Notes • Keynotes • MCQs • PPT-to-Video • Podcasts) &amp; Credits Sanctioner</p>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------------- MAIN TABS ----------------
tab_studio, tab_apply, tab_sanctioner, tab_ledger, tab_admin = st.tabs(
    [
        "📚 KaaS Studio",
        "📝 Apply for Credits",
        f"🛡️ Sanctioner Console ({pending_count})",
        "📒 Credit Ledger",
        "⚙️ Admin: Prompt Studio",
    ]
)

# ================= TAB 1: KAAS STUDIO =================
with tab_studio:
    col_src, col_out = st.columns([1, 2], gap="large")

    with col_src:
        st.subheader("Knowledge Sources")
        uploaded = st.file_uploader(
            "Upload PDF, TXT, or Markdown",
            type=["pdf", "txt", "md", "csv"],
            help="PDFs are parsed cleanly via PyMuPDF (no raw /MediaBox metadata).",
        )
        if uploaded is not None:
            if st.button(f"Ingest '{uploaded.name}'", type="primary", use_container_width=True):
                ingest_logs = []
                ingest_bar = st.progress(10, text="10% — Reading uploaded file...")
                ingest_logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] 10% Reading {uploaded.name} ({len(uploaded.getvalue()):,} bytes)")
                g_key = st.session_state.get("llm_api_key", "") if st.session_state.get("llm_provider") == "google-ai" else ""
                ingest_bar.progress(40, text="40% — Extracting text / running Vision OCR if scanned...")
                ingest_logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] 40% Extracting text (PyMuPDF + Vision OCR fallback)")
                txt, wc, pages = extract_text_from_upload(uploaded.name, uploaded.getvalue(), google_api_key=g_key)
                ingest_bar.progress(85, text="85% — Saving source to SQLite...")
                src_id = f"src-{int(datetime.now().timestamp() * 1000)}"
                src_type = "pdf" if uploaded.name.lower().endswith(".pdf") else "text"
                add_source(src_id, uploaded.name, src_type, txt, wc)
                ingest_logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] 100% Stored {wc:,} words across {pages} page(s)")
                ingest_bar.progress(100, text=f"100% — Extracted {wc:,} words ({pages} page(s))")
                st.session_state["last_ingest_logs"] = ingest_logs
                st.success(f"Extracted {wc:,} words ({pages} page(s)).")
                st.rerun()
        if st.session_state.get("last_ingest_logs"):
            with st.expander("📋 Last Ingestion Logs", expanded=False):
                st.code("\n".join(st.session_state["last_ingest_logs"]), language="text")

        with st.expander("Or Paste Custom Text / Notes"):
            p_title = st.text_input("Source Title", placeholder="e.g., Lecture 5 Summary")
            p_body = st.text_area("Content", height=120)
            if st.button("Save Text Source"):
                if p_title.strip() and p_body.strip():
                    add_source(
                        f"src-{int(datetime.now().timestamp() * 1000)}",
                        p_title.strip(),
                        "text",
                        p_body.strip(),
                        len(p_body.split()),
                    )
                    st.success("Source saved!")
                    st.rerun()

        sources = list_sources()
        selected_ids = []
        if sources:
            hdr_c1, hdr_c2 = st.columns([3, 1])
            hdr_c1.markdown("**Select Sources for Generation:**")
            if hdr_c2.button("🗑️ Clear", help="Remove all ingested sources"):
                clear_all_sources()
                st.rerun()

            for src in sources:
                sc1, sc2 = st.columns([6, 1])
                checked = sc1.checkbox(
                    f"{src['title']} ({src['word_count']} words)",
                    value=True,
                    key=f"chk_{src['id']}",
                )
                if sc2.button("✕", key=f"del_{src['id']}", help=f"Delete {src['title']}"):
                    delete_source(src["id"])
                    st.rerun()
                if checked:
                    selected_ids.append(src["id"])
        else:
            st.info("No sources ingested yet. Upload a PDF/TXT/MD or paste text above.")

        selected_sources = [s for s in sources if s["id"] in selected_ids]

    with col_out:
        if selected_sources:
            with st.expander("📄 Step 1: Review Extracted Outline & Edit Content (Before Generation)", expanded=True):
                edit_idx = st.selectbox(
                    "Source to Inspect / Edit",
                    options=list(range(len(selected_sources))),
                    format_func=lambda i: f"{selected_sources[i]['title']} ({selected_sources[i]['word_count']} words)",
                    key="edit_source_select",
                )
                edit_src = selected_sources[edit_idx]

                # Build concise outline from page markers / short heading lines / sentences
                raw_lines = [ln.strip() for ln in edit_src["content"].splitlines() if ln.strip()]
                outline_items = []
                for ln in raw_lines:
                    if ln.startswith("[Page ") or ln.startswith("#") or len(ln) <= 95:
                        outline_items.append(ln[:140])
                    else:
                        first_sent = ln.split(".")[0].strip()
                        if first_sent:
                            outline_items.append(first_sent[:140] + ("..." if len(first_sent) > 140 else ""))
                    if len(outline_items) >= 8:
                        break

                st.markdown("**Extracted File Outline:**")
                if outline_items:
                    for item in outline_items:
                        st.markdown(f"- {item}")
                else:
                    st.caption("No outline lines detected yet.")

                with st.form(f"edit_source_form_{edit_src['id']}"):
                    new_src_title = st.text_input("Source Title", value=edit_src["title"])
                    new_src_content = st.text_area(
                        "Extracted Text (Edit or refine before generating Video, Podcast, Notes, Keynotes, or MCQs)",
                        value=edit_src["content"],
                        height=200,
                    )
                    if st.form_submit_button("💾 Save Edited Source", type="primary"):
                        update_source(edit_src["id"], new_src_title, new_src_content)
                        st.success(f"Updated '{new_src_title}' ({len(new_src_content.split())} words).")
                        st.rerun()

        st.subheader("Step 2: Generate KaaS Outputs")
        if balance < 60:
            st.warning(
                f"Low credit balance ({balance} cr). Some pipelines like PPT-to-Video (60 cr) require more credits — apply in the 'Apply for Credits' tab."
            )

        btn_cols = st.columns(5)
        svc_order = ["notes", "keynotes", "mcqs", "video", "podcast"]
        triggered_svc = None

        for col, svc_key in zip(btn_cols, svc_order):
            cfg = SERVICE_CONFIGS[svc_key]
            affordable = balance >= cfg["cost"]
            disabled = (not affordable) or (len(selected_sources) == 0)
            with col:
                if st.button(
                    f"{cfg['short_name']}\n({cfg['cost']} cr)",
                    disabled=disabled,
                    use_container_width=True,
                    help=cfg["description"],
                ):
                    triggered_svc = svc_key

        if triggered_svc is not None:
            svc_key = triggered_svc
            cfg = SERVICE_CONFIGS[svc_key]
            has_real_text = any(
                s["word_count"] >= 25 and not s["content"].startswith("No selectable text")
                for s in selected_sources
            )
            if not has_real_text:
                st.error("Selected source(s) have no readable text yet. Re-upload the PDF (Vision OCR is now enabled) or paste text.")
                st.stop()

            t_start = time.perf_counter()
            task_logs = []

            def log_step(pct: int, msg: str, bar_obj: "st.delta_generator.DeltaGenerator", log_area: "st.delta_generator.DeltaGenerator") -> None:
                ts = datetime.now().strftime("%H:%M:%S")
                line = f"[{ts}] [{pct:3d}%] {msg}"
                task_logs.append(line)
                bar_obj.progress(pct, text=f"{pct}% — {msg}")
                log_area.code("\n".join(task_logs), language="text")

            with st.status(f"Running {cfg['name']} Pipeline...", expanded=True) as status_box:
                pbar = st.progress(0, text="0% — Initializing pipeline...")
                log_view = st.empty()

                try:
                    total_words = sum(s["word_count"] for s in selected_sources)
                    log_step(10, f"Validated balance ({balance} cr) and {len(selected_sources)} source(s) ({total_words:,} words)", pbar, log_view)

                    log_step(30, f"Calling {st.session_state['llm_provider']} ({st.session_state['llm_model']}) with Admin prompt...", pbar, log_view)
                    data, engine_label, warning = generate_with_oss_llm(
                        svc_key,
                        selected_sources,
                        st.session_state["llm_provider"],
                        st.session_state["llm_endpoint"],
                        st.session_state["llm_model"],
                        st.session_state.get("llm_api_key", ""),
                    )
                    log_step(65, f"LLM synthesis complete via {engine_label}", pbar, log_view)
                    if warning:
                        log_step(68, f"WARNING: {warning}", pbar, log_view)

                    pptx_bytes = None
                    video_bytes = None
                    podcast_bytes = None
                    primary_title = selected_sources[0]["title"].rsplit(".", 1)[0]

                    if svc_key == "keynotes":
                        log_step(80, f"Rendering {len(data.get('slides', []))} slides into .pptx deck...", pbar, log_view)
                        pptx_bytes = build_pptx_bytes(primary_title, data.get("slides", []))
                    elif svc_key == "video":
                        log_step(80, f"Rendering {len(data.get('scenes', []))} video scenes + TTS into .mp4...", pbar, log_view)
                        video_bytes = build_video_mp4(data.get("scenes", []))
                    elif svc_key == "podcast":
                        log_step(80, f"Synthesizing {len(data.get('turns', []))} dual-host neural voice turns into .mp3...", pbar, log_view)
                        podcast_bytes = build_podcast_mp3(data.get("turns", []))
                    else:
                        log_step(80, f"Validating structured {cfg['short_name']} output...", pbar, log_view)

                    log_step(92, f"Deducting {cfg['cost']} cr and writing Credit Ledger entry...", pbar, log_view)
                    deduct_credits(
                        cfg["cost"],
                        f"Generated {cfg['name']} ({selected_sources[0]['title']})",
                        svc_key,
                    )

                    elapsed = time.perf_counter() - t_start
                    log_step(100, f"Completed {cfg['name']} in {elapsed:.2f}s!", pbar, log_view)
                    status_box.update(label=f"✅ {cfg['name']} completed (100%) in {elapsed:.2f}s", state="complete")

                except Exception as exc:
                    log_step(100, f"FAILED: {exc}", pbar, log_view)
                    status_box.update(label=f"❌ {cfg['name']} failed", state="error")
                    st.error(f"Media planning or rendering failed: {exc}. No credits deducted.")
                    st.stop()

            artifact = {
                "type": svc_key,
                "title": f"{cfg['short_name']}: {primary_title}",
                "engine": engine_label,
                "warning": warning,
                "cost": cfg["cost"],
                "sources": [s["title"] for s in selected_sources],
                "logs": task_logs,
                "elapsed_sec": round(elapsed, 2),
                "data": data,
                "pptx_bytes": pptx_bytes,
                "video_bytes": video_bytes,
                "podcast_bytes": podcast_bytes,
            }
            st.session_state["artifacts"].insert(0, artifact)
            st.session_state["active_artifact_idx"] = 0
            st.rerun()

        st.divider()
        artifacts = st.session_state["artifacts"]
        if not artifacts:
            st.info(
                "Select one or more sources on the left and click **Notes**, **Keynotes**, **MCQs**, **Videos**, or **Podcast** above."
            )
        else:
            titles = [f"{a['title']} ({a['engine']})" for a in artifacts]
            idx = st.selectbox(
                "Generated Artifacts",
                range(len(artifacts)),
                format_func=lambda i: titles[i],
                index=min(st.session_state["active_artifact_idx"], len(artifacts) - 1),
            )
            art = artifacts[idx]
            if art.get("warning"):
                st.warning(art["warning"])

            st.markdown(f"### {art['title']}")
            st.caption(f"Engine: **{art['engine']}** • Credits spent: **{art['cost']} cr** • Sources: {', '.join(art['sources'])}")
            if art.get("logs"):
                with st.expander(f"📋 Task Execution Logs (100% • {art.get('elapsed_sec', 0)}s)", expanded=False):
                    st.code("\n".join(art["logs"]), language="text")

            data = art["data"]
            if art["type"] == "notes":
                st.markdown("#### Executive Summary")
                st.write(data.get("summary", ""))
                st.markdown("#### Key Takeaways")
                for item in data.get("keyTakeaways", []):
                    st.markdown(f"- {item}")
                st.markdown("#### Glossary")
                for g in data.get("glossary", []):
                    st.markdown(f"**{g.get('term', '')}:** {g.get('definition', '')}")
                md_export = f"# {art['title']}\n\n## Summary\n{data.get('summary', '')}\n\n## Takeaways\n" + "\n".join(
                    f"- {x}" for x in data.get("keyTakeaways", [])
                )
                st.download_button("Download Notes (.md)", md_export, file_name="spkaas_notes.md")

            elif art["type"] == "keynotes":
                if art.get("pptx_bytes"):
                    st.download_button(
                        "⬇️ Download PowerPoint (.pptx)",
                        data=art["pptx_bytes"],
                        file_name="spkaas_keynote.pptx",
                        mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                        type="primary",
                    )
                for sl in data.get("slides", []):
                    with st.container(border=True):
                        st.markdown(f"**Slide {sl.get('slideNumber')}: {sl.get('title')}**")
                        st.caption(sl.get("subtitle", ""))
                        for b in sl.get("bullets", []):
                            st.markdown(f"- {b}")
                        if sl.get("speakerNotes"):
                            st.info(f"Speaker Notes: {sl['speakerNotes']}")

            elif art["type"] == "mcqs":
                questions = data.get("questions", [])
                user_answers = {}
                for q_i, q in enumerate(questions):
                    st.markdown(f"**Q{q_i + 1} ({q.get('difficulty', 'Medium')}):** {q.get('question')}")
                    user_answers[q_i] = st.radio(
                        "Choose one:",
                        options=list(range(len(q.get("options", [])))),
                        format_func=lambda o_i, opts=q.get("options", []): opts[o_i],
                        key=f"mcq_{idx}_{q_i}",
                        label_visibility="collapsed",
                    )
                if st.button("Grade Quiz", key=f"grade_{idx}", type="primary"):
                    score = 0
                    for q_i, q in enumerate(questions):
                        if user_answers[q_i] == q.get("correctIndex", 0):
                            score += 1
                            st.success(f"Q{q_i + 1}: Correct! {q.get('explanation', '')}")
                        else:
                            correct_opt = q.get("options", [""])[q.get("correctIndex", 0)]
                            st.error(f"Q{q_i + 1}: Incorrect. Answer: {correct_opt}. {q.get('explanation', '')}")
                    st.metric("Quiz Score", f"{score} / {len(questions)}")

            elif art["type"] == "video":
                if art.get("video_bytes"):
                    st.video(art["video_bytes"])
                    st.download_button(
                        "⬇️ Download Presentation Video (.mp4)",
                        data=art["video_bytes"],
                        file_name="spkaas_presentation.mp4",
                        mime="video/mp4",
                        type="primary",
                    )
                for sc in data.get("scenes", []):
                    with st.container(border=True):
                        st.markdown(f"**Scene {sc.get('slideNumber')}: {sc.get('title')}** ({sc.get('durationSec', 6)}s)")
                        for b in sc.get("bullets", []):
                            st.markdown(f"- {b}")
                        st.caption(f"🎙️ Voiceover: {sc.get('narration', '')}")

            elif art["type"] == "podcast":
                if art.get("podcast_bytes"):
                    st.audio(art["podcast_bytes"], format="audio/mp3")
                    st.download_button(
                        "⬇️ Download Podcast Audio (.mp3)",
                        data=art["podcast_bytes"],
                        file_name="spkaas_podcast.mp3",
                        mime="audio/mpeg",
                        type="primary",
                    )
                for turn in data.get("turns", []):
                    st.markdown(f"**{turn.get('speaker')} ({turn.get('role')}):** {turn.get('text')}")

# ================= TAB 2: APPLY FOR CREDITS =================
with tab_apply:
    st.subheader("Apply for KaaS Credits")
    c1, c2 = st.columns([3, 2], gap="large")

    with c1:
        with st.form("apply_credits_form"):
            r1, r2 = st.columns(2)
            a_name = r1.text_input("Applicant Name", value="Elena Vance")
            a_email = r2.text_input("Email", value="elena@spkaas.ai")
            a_org = r1.text_input("Organization", value="SPKAAS Workspace")
            a_dept = r2.text_input("Department", value="AI Curriculum & Research")
            a_tier = r1.selectbox("Sanction Tier", options=list(TIER_CAPS.keys()), index=1)
            a_validity = r2.selectbox("Validity Window (Days)", options=[30, 60, 90], index=1)

            st.markdown("#### KaaS Workload Estimator")
            w1, w2, w3, w4, w5 = st.columns(5)
            n_notes = w1.number_input("Notes (10cr)", min_value=0, value=4)
            n_keynotes = w2.number_input("Keynotes (25cr)", min_value=0, value=2)
            n_mcqs = w3.number_input("MCQs (15cr)", min_value=0, value=3)
            n_video = w4.number_input("Video (60cr)", min_value=0, value=1)
            n_podcast = w5.number_input("Podcast (45cr)", min_value=0, value=1)

            total_req = n_notes * 10 + n_keynotes * 25 + n_mcqs * 15 + n_video * 60 + n_podcast * 45
            risk = evaluate_policy_risk(a_tier, total_req)
            st.info(f"Estimated Request: **{total_req} cr** • Policy Risk: **{risk['level']}** ({risk['message']})")

            a_just = st.text_area(
                "Justification & Source Material Plan",
                value="Generating grounded Notes, Keynote PPTs, MCQs, and PPT-to-Video modules for our AI course.",
            )
            submitted = st.form_submit_button(f"Submit Credit Application ({total_req} cr)", type="primary")
            if submitted and total_req > 0:
                new_id = submit_application(
                    a_name,
                    a_org,
                    a_dept,
                    a_email,
                    a_tier,
                    {
                        "notes": int(n_notes),
                        "keynotes": int(n_keynotes),
                        "mcqs": int(n_mcqs),
                        "video": int(n_video),
                        "podcast": int(n_podcast),
                    },
                    int(total_req),
                    a_just,
                    int(a_validity),
                )
                st.success(f"Application **{new_id}** submitted! Switch to the **Sanctioner Console** tab to review & approve it.")
                st.rerun()

    with c2:
        st.markdown("#### Recent Applications")
        for app in applications:
            with st.container(border=True):
                st.markdown(f"**{app['id']}** — `{app['status'].upper()}`")
                st.caption(f"{app['applicant_name']} ({app['tier']}) • Requested: {app['requested_credits']} cr")
                if app["sanctioned_credits"] is not None:
                    st.write(f"Sanctioned: **{app['sanctioned_credits']} cr**")
                if app["reviewer_remarks"]:
                    st.caption(f"Remarks: {app['reviewer_remarks']}")

# ================= TAB 3: SANCTIONER CONSOLE =================
with tab_sanctioner:
    st.subheader("Credits Sanctioner Review Queue")
    status_filter = st.selectbox("Filter by Status", options=["all", "pending", "approved", "partial", "rejected"])
    filtered_apps = [a for a in applications if status_filter == "all" or a["status"] == status_filter]

    for app in filtered_apps:
        risk = evaluate_policy_risk(app["tier"], app["requested_credits"])
        with st.container(border=True):
            top1, top2 = st.columns([3, 1])
            top1.markdown(f"#### {app['id']} — {app['applicant_name']} ({app['organization']})")
            top1.caption(f"Tier: {app['tier']} (Cap {risk['cap']} cr) • Policy Risk: **{risk['level']}** ({risk['pct']}%)")
            top2.metric("Requested", f"{app['requested_credits']} cr")

            st.write(app["justification"])
            wl = app["planned_workload"]
            st.caption(
                f"Planned Workload: {wl.get('notes', 0)} Notes | {wl.get('keynotes', 0)} Keynotes | "
                f"{wl.get('mcqs', 0)} MCQs | {wl.get('video', 0)} Videos | {wl.get('podcast', 0)} Podcasts"
            )

            if app["status"] == "pending":
                c_amt, c_val, c_rem = st.columns([1, 1, 2])
                p_amt = c_amt.number_input(
                    "Partial Amount",
                    min_value=10,
                    max_value=max(10, app["requested_credits"]),
                    value=min(app["requested_credits"], int(risk["cap"] * 0.7)),
                    key=f"pamt_{app['id']}",
                )
                p_val = c_val.selectbox("Validity", [30, 60, 90], index=1, key=f"pval_{app['id']}")
                p_rem = c_rem.text_input("Sanctioner Remarks", key=f"prem_{app['id']}")

                b1, b2, b3 = st.columns(3)
                if b1.button(f"✅ Approve Full ({app['requested_credits']} cr)", key=f"app_{app['id']}", type="primary", use_container_width=True):
                    sanction_application(app["id"], "approved", app["requested_credits"], p_rem or "Full sanction approved.", int(p_val))
                    st.rerun()
                if b2.button(f"⚖️ Partial Sanction ({p_amt} cr)", key=f"part_{app['id']}", use_container_width=True):
                    sanction_application(app["id"], "partial", int(p_amt), p_rem or f"Partial sanction of {p_amt} cr.", int(p_val))
                    st.rerun()
                if b3.button("❌ Reject", key=f"rej_{app['id']}", use_container_width=True):
                    sanction_application(app["id"], "rejected", 0, p_rem or "Rejected per policy.", int(p_val))
                    st.rerun()
            else:
                st.caption(f"Decision: **{app['status'].upper()}** • Sanctioned: **{app['sanctioned_credits'] or 0} cr** • {app['reviewer_remarks']}")

# ================= TAB 4: CREDIT LEDGER =================
with tab_ledger:
    st.subheader("Immutable Credit Audit Ledger")
    txns = list_transactions()
    total_in = sum(t["amount"] for t in txns if t["txn_type"] == "sanction")
    total_out = sum(abs(t["amount"]) for t in txns if t["txn_type"] == "usage")

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Sanctioned", f"+{total_in:,} cr")
    m2.metric("Total Consumed", f"-{total_out:,} cr")
    m3.metric("Current Balance", f"{balance:,} cr")

    st.dataframe(txns, use_container_width=True, hide_index=True)

# ================= TAB 5: ADMIN PROMPT STUDIO =================
with tab_admin:
    st.subheader("Admin Prompt Fine-Tuning Studio")
    st.caption(
        "Customize the System Prompt, User Prompt Template (keep `{sources}` and JSON schema intact), "
        "and Temperature for each Scholar Planet service. Changes apply immediately to both the Studio UI and REST API."
    )

    templates = list_prompt_templates()
    svc_keys = [t["service_type"] for t in templates]
    selected_svc = st.selectbox(
        "Select KaaS Service to Fine-Tune",
        options=svc_keys,
        format_func=lambda k: f"{SERVICE_CONFIGS[k]['name']} ({SERVICE_CONFIGS[k]['cost']} cr)",
    )
    active_tpl = next(t for t in templates if t["service_type"] == selected_svc)

    with st.form(f"prompt_editor_{selected_svc}"):
        new_sys = st.text_area(
            "System Prompt (Persona, Style, Grounding Rules)",
            value=active_tpl["system_prompt"],
            height=120,
        )
        new_usr = st.text_area(
            "User Prompt Template (must include `{sources}` placeholder and JSON output shape)",
            value=active_tpl["user_template"],
            height=180,
        )
        new_temp = st.slider(
            "Temperature (0.0 = strict/factual, 0.7+ = more creative/conversational)",
            min_value=0.0,
            max_value=1.0,
            value=float(active_tpl["temperature"]),
            step=0.05,
        )

        col_save, col_reset = st.columns(2)
        save_clicked = col_save.form_submit_button("💾 Save Prompt Changes", type="primary", use_container_width=True)
        reset_clicked = col_reset.form_submit_button("↩️ Reset to Default", use_container_width=True)

        if save_clicked:
            save_prompt_template(selected_svc, new_sys, new_usr, new_temp)
            st.success(f"Saved fine-tuned prompt for **{SERVICE_CONFIGS[selected_svc]['name']}**!")
            st.rerun()
        if reset_clicked:
            reset_prompt_template(selected_svc)
            st.info(f"Reset **{SERVICE_CONFIGS[selected_svc]['name']}** prompt to default.")
            st.rerun()
