import streamlit as st
import re
import os
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
from io import BytesIO

# Safe import for PyPDF2 across versions; fall back gracefully if unavailable
try:
    from PyPDF2 import PdfReader
except Exception:
    try:
        from PyPDF2 import PdfFileReader as PdfReader
    except Exception:
        PdfReader = None
from utils.preprocess import clean_text
from role import ROLE_SKILLS

# --------------------------------------------------
# HELPERS
# --------------------------------------------------
def read_file(uploaded_file):
    """Read uploaded file (PDF or text) and return plain text.

    Supports PyPDF2 PdfReader across versions; shows a Streamlit error if PdfReader isn't available.
    """
    if uploaded_file.type == "application/pdf":
        # try to use PdfReader if available; otherwise attempt a best-effort byte decode
        if PdfReader is not None:
            try:
                reader = PdfReader(uploaded_file)
            except Exception:
                uploaded_bytes = uploaded_file.read()
                try:
                    reader = PdfReader(BytesIO(uploaded_bytes))
                except Exception:
                    # fallback to raw bytes decode
                    try:
                        return uploaded_bytes.decode("utf-8", errors="ignore")
                    except Exception:
                        return ""

            return " ".join(page.extract_text() or "" for page in getattr(reader, "pages", []))

        # PyPDF2 missing: attempt to read bytes and decode as best-effort
        uploaded_bytes = uploaded_file.read()
        try:
            return uploaded_bytes.decode("utf-8", errors="ignore")
        except Exception:
            return ""

    # fallback for plain text uploads
    return uploaded_file.read().decode("utf-8")

# --------------------------------------------------
# EXPORT / PIPELINE
# --------------------------------------------------
def export_results_to_csv(candidates, job_role, job_skills=None, csv_path="data/screening_results.csv"):
    out_path = Path(csv_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    # Use explicit timezone-aware UTC timestamp (no microseconds) for reproducibility
    screening_time = datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")

    for c in candidates:
        resume_skills = c.get("Skills") or []
        if job_skills is not None:
            missing = sorted(set(job_skills) - set(resume_skills))
        else:
            missing = []

        skill_pct = float(c.get("Skill Match %", 0.0))
        # clamp and round percentage to 2 decimals
        skill_pct = max(0.0, min(100.0, round(skill_pct, 2)))

        try:
            exp_years = float(c.get("Experience", 0.0))
        except Exception:
            exp_years = 0.0

        try:
            cgpa = float(c.get("CGPA", 0.0))
        except Exception:
            cgpa = 0.0

        rows.append({
            "candidate_name": c.get("Name"),
            "job_role": job_role,
            "skill_match_pct": skill_pct,
            "experience_years": exp_years,
            "cgpa": cgpa,
            "verdict": c.get("Verdict"),
            "resume_text": (c.get("Resume Text") or "")[:10000],
            "resume_skills": ";".join(resume_skills) if isinstance(resume_skills, (list, tuple)) else str(resume_skills),
            "missing_skills": ";".join(missing),
            "projects_present": bool(c.get("Projects", False)),
            "certifications_present": bool(c.get("Certifications", False)),
            "internship_present": bool(c.get("Internship", False)),
            "education_present": bool(c.get("Education", False)),
            "screening_date": screening_time,
        })

    df_out = pd.DataFrame(rows)

    # enforce dtypes and column order for Power BI friendliness
    cols = [
        "candidate_name",
        "job_role",
        "skill_match_pct",
        "experience_years",
        "cgpa",
        "verdict",
        "resume_text",
        "resume_skills",
        "missing_skills",
        "projects_present",
        "certifications_present",
        "internship_present",
        "education_present",
        "screening_date",
    ]
    df_out = df_out.reindex(columns=cols)

    # coerce types
    df_out["skill_match_pct"] = pd.to_numeric(df_out["skill_match_pct"], errors='coerce').fillna(0.0).round(2)
    df_out["experience_years"] = pd.to_numeric(df_out["experience_years"], errors='coerce').fillna(0.0)
    df_out["cgpa"] = pd.to_numeric(df_out["cgpa"], errors='coerce').fillna(0.0)
    # Keep screening_date as ISO string (Power BI will parse it as datetime)

    # Atomic write: write to temp then replace
    temp_path = out_path.with_suffix('.tmp')
    df_out.to_csv(temp_path, index=False)
    os.replace(temp_path, out_path)
    return str(out_path)


def generate_sample_candidates(job_role):
    """Return realistic example ATS output (list of candidate dicts)."""
    return [
        {
            "Name": "Alice Johnson",
            "Skills": ["python", "pandas", "sql"],
            "Resume Text": "Experienced data analyst with pandas and SQL.",
            "Experience": 3,
            "CGPA": 8.2,
            "Projects": True,
            "Certifications": False,
            "Internship": True,
            "Education": True,
            "Skill Match %": 85.5,
            "Final Score": 78.0,
            "Verdict": "Shortlisted",
        },
        {
            "Name": "Bob Singh",
            "Skills": ["javascript", "html", "css"],
            "Resume Text": "Frontend developer with HTML/CSS/JS.",
            "Experience": 1,
            "CGPA": 7.0,
            "Projects": False,
            "Certifications": False,
            "Internship": False,
            "Education": True,
            "Skill Match %": 42.0,
            "Final Score": 35.0,
            "Verdict": "Rejected",
        },
        {
            "Name": "Clara Lee",
            "Skills": ["python", "sql", "excel", "power bi"],
            "Resume Text": "BI and analytics experience.",
            "Experience": 2,
            "CGPA": 8.5,
            "Projects": True,
            "Certifications": True,
            "Internship": True,
            "Education": True,
            "Skill Match %": 66.0,
            "Final Score": 65.0,
            "Verdict": "Hold",
        },
    ]
def extract_experience(text):
    m = re.search(r'(\d+)\s*\+?\s*years?', text)
    return int(m.group(1)) if m else 0


def extract_cgpa(text):
    m = re.search(r'(\d\.\d)', text)
    return float(m.group(1)) if m else 0.0

def section_present(text, keywords):
    return any(k in text for k in keywords)

# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------
if "candidates" not in st.session_state:
    st.session_state.candidates = []

# --------------------------------------------------
# ROLE & SKILLS
# --------------------------------------------------
role = st.selectbox("Select Job Role", list(ROLE_SKILLS.keys()))
skills = ROLE_SKILLS[role]

mandatory_skills = skills[:5]
optional_skills = skills[5:]

st.markdown("**Mandatory Skills:** " + ", ".join(mandatory_skills))
st.markdown("**Optional Skills:** " + ", ".join(optional_skills))

# --------------------------------------------------
# Power BI / CSV Utilities (sidebar)
# --------------------------------------------------
st.sidebar.header("Power BI Export")
csv_path_default = "data/screening_results.csv"

if st.sidebar.button("Generate sample CSV (for testing)"):
    samples = generate_sample_candidates(role)
    try:
        out = export_results_to_csv(samples, role, job_skills=None, csv_path=csv_path_default)
        st.sidebar.success(f"Sample CSV written to: {out}")
    except Exception as e:
        st.sidebar.error(f"Failed to write sample CSV: {e}")

if st.sidebar.button("Show latest CSV"):
    p = Path(csv_path_default)
    if p.exists():
        try:
            df_csv = pd.read_csv(p)
            st.sidebar.markdown("**Latest CSV preview**")
            st.dataframe(df_csv)
        except Exception as e:
            st.sidebar.error(f"Failed to read CSV: {e}")
    else:
        st.sidebar.info("No CSV file found. Run a screening or generate a sample CSV.")

# Download link/button for the CSV (Power BI can also read directly from this file path)
if Path(csv_path_default).exists():
    with open(csv_path_default, "rb") as f:
        csv_bytes = f.read()
    st.sidebar.download_button("Download CSV", data=csv_bytes, file_name=Path(csv_path_default).name)

st.sidebar.markdown("---")
st.sidebar.markdown("**Power BI tips:**\n- Point Power BI Desktop to this CSV (Get Data → Text/CSV).\n- For scheduled refresh in Power BI Service, place the CSV on OneDrive/SharePoint or a network share and configure refresh or use a gateway.")

# --------------------------------------------------
# In-app Dashboard (preview for Power BI)
# --------------------------------------------------
def show_dashboard_from_df(df):
    """Simple dashboard replicating key HR visuals so you can preview before moving to Power BI.

    Input: `df` is the DataFrame read from `data/screening_results.csv` or exported results.
    """
    st.header("Dashboard Preview")

    # ensure expected columns exist
    for col in ["verdict", "skill_match_pct", "experience_years"]:
        if col not in df.columns:
            st.error(f"Missing column for dashboard: {col}")
            return

    total = len(df)
    shortlisted = int((df["verdict"] == "Shortlisted").sum()) if "verdict" in df else 0
    rejected = int((df["verdict"] == "Rejected").sum()) if "verdict" in df else 0
    hold = int((df["verdict"] == "Hold").sum()) if "verdict" in df else 0

    c1, c2, c3 = st.columns(3)
    c1.metric("Total Candidates", total)
    c2.metric("Shortlisted", shortlisted)
    c3.metric("Rejected", rejected)

    st.subheader("Verdict Distribution")
    vc = df["verdict"].fillna("Unknown").value_counts()
    st.bar_chart(vc)

    st.subheader("Skill Match % Distribution")
    # histogram via binning
    bins = pd.cut(df["skill_match_pct"].fillna(0.0), bins=10)
    bin_counts = bins.value_counts().sort_index()
    bin_df = bin_counts.reset_index()
    bin_df.columns = ["range", "count"]
    bin_df["range"] = bin_df["range"].astype(str)
    st.bar_chart(bin_df.set_index("range"))

    st.subheader("Experience Years Distribution")
    exp_bins = pd.cut(df["experience_years"].fillna(0.0), bins=[0,1,2,3,4,5,10,20,50])
    exp_counts = exp_bins.value_counts().sort_index()
    exp_df = exp_counts.reset_index()
    exp_df.columns = ["range", "count"]
    exp_df["range"] = exp_df["range"].astype(str)
    st.bar_chart(exp_df.set_index("range"))

    st.subheader("Top Candidates (preview)")
    st.dataframe(df.sort_values(by="skill_match_pct", ascending=False).head(20))


if st.sidebar.button("See Dashboard"):
    p = Path(csv_path_default)
    df_for_dash = None
    if p.exists():
        try:
            df_for_dash = pd.read_csv(p)
        except Exception as e:
            st.sidebar.error(f"Failed to read CSV for dashboard: {e}")
    else:
        # if no CSV exists, try using current run results
        if st.session_state.candidates:
            try:
                js = globals().get('job_skills', None)
                tmp = export_results_to_csv(st.session_state.candidates, role, js, csv_path_default)
                df_for_dash = pd.read_csv(tmp)
            except Exception as e:
                st.sidebar.error(f"Failed to export current results for dashboard: {e}")
        else:
            st.sidebar.info("No screening data available. Run a screening or generate a sample CSV first.")

    if df_for_dash is not None:
        show_dashboard_from_df(df_for_dash)

# --------------------------------------------------
# HR MESSAGE TEMPLATES
# --------------------------------------------------
st.subheader("HR Message Templates")

shortlisted_msg = st.text_area(
    "Message for Shortlisted Candidates",
    value="Congratulations! You have been shortlisted for the next round. Our HR team will contact you shortly."
)

rejected_msg = st.text_area(
    "Message for Rejected Candidates",
    value="Thank you for applying. After careful review, we regret to inform you that you were not shortlisted."
)

hold_msg = st.text_area(
    "Message for Hold Candidates",
    value="Your profile is under review. We will get back to you soon."
)

# --------------------------------------------------
# FILE UPLOADS
# --------------------------------------------------
job_file = st.file_uploader("Upload Job Description", ["pdf", "txt"])
resume_files = st.file_uploader(
    "Upload Resumes", ["pdf", "txt"], accept_multiple_files=True
)

# --------------------------------------------------
# PROCESS RESUMES
# --------------------------------------------------
if job_file and resume_files:
    job_text = clean_text(read_file(job_file))
    job_skills = [s for s in skills if s in job_text]

    candidates = []

    for r in resume_files:
        original_text = read_file(r)
        text = clean_text(original_text)

        resume_skills = [s for s in skills if s in text]
        mand_match = [s for s in mandatory_skills if s in text]
        opt_match = [s for s in optional_skills if s in text]

        exp = extract_experience(text)
        cgpa = extract_cgpa(text)

        skill_match_pct = round(
            (len(set(resume_skills) & set(job_skills)) /
             max(len(job_skills), 1)) * 100, 2
        )

        final_score = round(
            skill_match_pct * 0.6 + exp * 5 + cgpa * 5, 2
        )

        if len(mand_match) < max(1, len(mandatory_skills) // 2):
            verdict = "Rejected"
        elif final_score >= 70:
            verdict = "Shortlisted"
        else:
            verdict = "Hold"

        candidates.append({
            "Name": r.name,
            "Skills": resume_skills,
            "Resume Text": original_text,
            "Experience": exp,
            "CGPA": cgpa,
            "Projects": section_present(text, ["project"]),
            "Certifications": section_present(text, ["certificate"]),
            "Internship": section_present(text, ["intern"]),
            "Education": section_present(text, ["btech", "be", "degree", "bachelor"]),
            "Skill Match %": skill_match_pct,
            "Final Score": final_score,
            "Verdict": verdict
        })

    st.session_state.candidates = candidates
    # Export a flat CSV that Power BI can consume. This overwrites the file on each run.
    try:
        csv_file = export_results_to_csv(st.session_state.candidates, role, job_skills)
        st.success(f"Screening results exported to: {csv_file}")
    except Exception as e:
        st.error(f"Failed to export screening results: {e}")

# --------------------------------------------------
# DISPLAY RESULTS
# --------------------------------------------------
if st.session_state.candidates:
    df = pd.DataFrame(st.session_state.candidates)

    # SEARCH
    st.subheader("Search Candidates")
    search = st.text_input("Search by name")

    if search:
        df = df[df["Name"].str.contains(search, case=False)]

    # SEPARATE TABLES
    shortlisted_df = df[df["Verdict"] == "Shortlisted"]
    rejected_df = df[df["Verdict"] == "Rejected"]
    hold_df = df[df["Verdict"] == "Hold"]

    st.subheader("✅ Shortlisted Candidates")
    st.dataframe(shortlisted_df[["Name", "Skill Match %", "Experience", "CGPA", "Final Score"]])

    st.subheader("❌ Rejected Candidates")
    st.dataframe(rejected_df[["Name", "Skill Match %", "Experience", "CGPA", "Final Score"]])

    st.subheader("⏸ Hold Candidates")
    st.dataframe(hold_df[["Name", "Skill Match %", "Experience", "CGPA", "Final Score"]])

    # --------------------------------------------------
    # CANDIDATE PROFILE VIEW
    # --------------------------------------------------
    st.subheader("📄 Candidate Profile View")

    selected_name = st.selectbox("Select Candidate", df["Name"].tolist())
    selected = df[df["Name"] == selected_name].iloc[0]

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("### Candidate Details")
        st.write("**Name:**", selected["Name"])
        st.write("**Experience:**", selected["Experience"], "years")
        st.write("**CGPA:**", selected["CGPA"])
        st.write("**Education Present:**", selected["Education"])
        st.write("**Internship:**", selected["Internship"])

    with col2:
        st.markdown("### Resume Insights")
        st.write("**Skills:**", selected["Skills"])
        st.write("**Projects:**", selected["Projects"])
        st.write("**Certifications:**", selected["Certifications"])

    st.markdown("### 🎯 Job Match Percentage")
    st.progress(selected["Skill Match %"] / 100)
    st.write(f"{selected['Skill Match %']}% match")
    st.write("**Final Verdict:**", selected["Verdict"])

    # MESSAGE PREVIEW
    st.markdown("### ✉️ Message Preview")
    if selected["Verdict"] == "Shortlisted":
        st.code(shortlisted_msg)
    elif selected["Verdict"] == "Rejected":
        st.code(rejected_msg)
    else:
        st.code(hold_msg)

else:
    st.info("Upload job description and resumes to begin screening.")
#codeend







