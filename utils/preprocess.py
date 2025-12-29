import re
import nltk
from nltk.corpus import stopwords

# Ensuring stopwords are downloaded and cached (handles first-run / environments without data)
try:
    _STOPWORDS = set(stopwords.words('english'))
except LookupError:
    nltk.download('stopwords', quiet=True)
    _STOPWORDS = set(stopwords.words('english'))


def clean_text(text: str) -> str:
    """Lowercase, remove non-letter characters, remove stopwords, and normalize whitespace."""
    if not text:
        return ''

    text = text.lower()
    # replace non-letters with space so words don't concatenate
    text = re.sub(r'[^a-zA-Z\s]', ' ', text)
    words = [w for w in text.split() if w not in _STOPWORDS]
    return ' '.join(words)

