import streamlit as st
import re
import pandas as pd
from PyPDF2 import PdfReader
from utils.preprocess import clean_text
from role import ROLE_SKILLS

# --------------------------------------------------
# PAGE CONFIG
# --------------------------------------------------
st.set_page_config(page_title="ATS Resume Screener", layout="wide")
st.title("ATS Resume Screening System")

# --------------------------------------------------
# HELPERS
# --------------------------------------------------
def read_file(uploaded_file):
    if uploaded_file.type == "application/pdf":
        reader = PdfReader(uploaded_file)
        return " ".join(page.extract_text() or "" for page in reader.pages)
    return uploaded_file.read().decode("utf-8")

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
        text = clean_text(read_file(r))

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







