
from PyPDF2 import PdfReader

def extract_lines(pdf_file):
    reader = PdfReader(pdf_file)
    lines = []

    for page in reader.pages:
        page_text = page.extract_text()
        if not page_text:
            continue
        for line in page_text.split("\n"):
            clean_line = line.strip()
            if clean_line:
                lines.append(clean_line)

    return lines
SECTION_KEYS = {
    "skills": ["skills", "technical skills"],
    "experience": ["experience", "work experience", "employment"],
    "projects": ["projects", "academic projects"],
    "education": ["education", "academic"],
}

def classify_sections(lines):
    sections = {
        "skills": [],
        "experience": [],
        "projects": [],
        "education": [],
        "others": []
    }

    current_section = "others"

    for line in lines:
        lower = line.lower()

        switched = False
        for section, keys in SECTION_KEYS.items():
            if any(k in lower for k in keys):
                current_section = section
                switched = True
                break

        if not switched:
            sections[current_section].append(line)

    return sections
