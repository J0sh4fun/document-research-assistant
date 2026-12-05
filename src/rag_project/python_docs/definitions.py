"""Match bilingual requests and the definitions that can satisfy them."""
import re


# Each rule connects an explicit bilingual request to an English API definition.
# Match the requested operation and object/return type together before promoting a passage.
TEMP_DIRECTORY_DEFINITION = re.compile(r"\bcreat\w*\b[^.!?]{0,56}\btemporary director(?:y|ies)\b", re.I)
CURRENT_PATH_DEFINITION = re.compile(
    r"\breturn\w*\b[^.!?]{0,48}\bpath object\b[^.!?]{0,72}\bcurrent (?:working )?directory\b", re.I,
)
DEFINITION_MATCHES = (
    (
        re.compile(r"\b(?:temporary director(?:y|ies)|scratch director(?:y|ies)|thư mục[^.!?]{0,24}\btạm)\b", re.I),
        re.compile(r"\b(?:creat\w*|need|get|mak\w*|what should i use|cần|tạo|lấy|dùng)\b", re.I),
        TEMP_DIRECTORY_DEFINITION,
    ),
    (
        re.compile(r"\b(?:current (?:working )?directory|thư mục (?:làm việc )?hiện tại|cwd)\b", re.I),
        re.compile(r"\b(?:as (?:an? )?(?:pathlib\.)?Path|Path object|đối tượng (?:pathlib\.)?Path)\b"),
        CURRENT_PATH_DEFINITION,
    ),
)
TEMP_CLEANUP_DEFINITION = re.compile(r"\b(?:context manager|automatically removed)\b", re.I)
MANUAL_CLEANUP = re.compile(r"\b(?:manual(?:ly)?|keep the directory|tự dọn|tự xóa|giữ lại thư mục)\b", re.I)

def requested_definitions(question):
    return [definition for subject, constraint, definition in DEFINITION_MATCHES
            if subject.search(question) and constraint.search(question)]
