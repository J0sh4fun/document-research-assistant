"""Generate bilingual answers from retrieved English Python Docs passages."""
from http.client import HTTPException
import json
import re
from typing import Literal
import unicodedata
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict, Field

from .python_docs.definitions import CURRENT_PATH_DEFINITION, TEMP_DIRECTORY_DEFINITION, requested_definitions


MODULE_FUNCTION = re.compile(r"\b(?:which ([a-z_]\w*) function|trong ([a-z_]\w*) dùng hàm nào)\b", re.I)


class OllamaError(Exception):
    """The local service failed or its output violated the response contract."""


class CitationError(Exception):
    """A claim could not be traced to the cited passage."""


class EvidenceChoice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    evidence_ids: list[str] = Field(max_length=4)
    clarification_options: list[str] = Field(max_length=2)


class Statement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answer: str


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reason: str
    decision: Literal["complete", "partial", "unsupported"]


def answer_language(question, override=None):
    if override:
        return override
    text = unicodedata.normalize("NFC", question.strip()).strip("` ?!.")
    if re.fullmatch(r"[A-Za-z_]\w*(?:\.\w+)*(?:\(\))?", text, re.ASCII):
        return "vi"
    prose = re.sub(r"`[^`]*`|'[^']*'|\"[^\"]*\"", " ", text)
    if re.search(r"[àáảãạăâèéẻẽẹêìíỉĩịòóỏõọôơùúủũụưỳýỷỹỵđ\u1ea0-\u1ef9]", prose, re.I):
        return "vi"
    if re.search(r"\b(lam sao|the nao|toi muon|la gi|dung de|co the|thu muc)\b", prose, re.I):
        return "vi"
    return "en"


def missing_preference(question, passages, language):
    """Resolve recurring choices when the question leaves the outcome open."""
    words = " ".join(question.casefold().split())
    evidence = " ".join(f"{p.get('name', '')} {p.get('signature') or ''} {p['text']}" for p in passages)
    if (re.search(r"temporary storage|scratch space|chỗ tạm|nơi lưu tạm", words)
            and not re.search(r"\b(file|files|folder|directory|directories|memory|disk|tệp|thư mục|đĩa|bộ nhớ)\b", words)
            and re.search(r"creat|need|use|cần|tạo|dùng", words)):
        return ("Bạn cần một tệp tạm hay một thư mục tạm để chứa nhiều tệp?"
                if language == "vi" else "Do you need a temporary file or a temporary directory for multiple files?")
    if ("json" in words and re.search(r"which option|which setting|tùy chọn nào|tham số nào", words)
            and re.search(r"formatting|output looks|appearance|trình bày|định dạng", words)
            and not re.search(r"indent|compact|sort|spaces?|lines?|keys?|tab\b|thụt|gọn|khóa|khoảng trắng|dòng", words)
            and "indent" in evidence):
        return ("Bạn muốn thay đổi thụt lề, khoảng trắng giữa các phần tử hay thứ tự khóa?"
                if language == "vi" else "Do you want to change indentation, separator spacing, or key order?")
    if ("follow_symlinks" in words and "follow_symlinks" in evidence
            and re.search(r"copy|sao chép", words)
            and re.search(r"which .*value|what value|giá trị nào", words)
            and not re.search(r"target|points to|link itself|preserve|recreate|đích|trỏ tới|giữ|chính liên kết", words)):
        return ("Bạn muốn sao chép chính liên kết hay nội dung mà nó trỏ tới?"
                if language == "vi" else "Do you want to copy the link itself or the contents of its target?")
    return ""


def split_evidence(text):
    """Yield half-open source offsets. Keep examples together, including indentation."""
    for block in re.finditer(r"\S[^\n]*(?:\n(?!\s*\n)[^\n]+)*", text):
        block_text = block.group()
        start = block.start()
        line_start = text.rfind("\n", 0, start) + 1
        if (start > line_start or block_text.startswith((">>>", "..."))
                or re.search(r"(?m)^(?: {2,}|\t)\S", block_text)):
            while start and text[start - 1] in " \t":
                start -= 1
            yield start, block.end()
            continue
        sentences = list(re.finditer(r"\S.*?(?:[.!?](?=\s+[A-Z])|\Z)", block_text, re.S))
        for index, sentence in enumerate(sentences):
            begin = sentence.start()
            # A qualification beginning this way needs the preceding statement to be meaningful.
            if index and sentence.group().startswith(("While this ", "Although this ")):
                begin = sentences[index - 1].start()
            yield start + begin, start + sentence.end()


def generate(schema, instructions, data):
    payload = {"model": "qwen2.5:3b", "format": schema, "stream": False,
               "options": {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 768},
               "messages": [{"role": "system", "content": instructions},
                            {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]}
    request = Request("http://127.0.0.1:11434/api/chat", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=180) as response:
            result = json.load(response)
        try:
            return json.loads(result["message"]["content"])
        except json.JSONDecodeError as exc:
            if result.get("done_reason") == "length":
                raise OllamaError("Ollama exhausted its output budget before completing the response") from exc
            raise
    except HTTPError as exc:
        raise OllamaError(f"HTTP {exc.code}: {exc.read(512).decode(errors='replace')}") from exc
    except (OSError, HTTPException, KeyError, TypeError, ValueError) as exc:
        raise OllamaError(str(exc)) from exc


def structured(model, schema, instructions, data):
    try:
        return model.model_validate(generate(schema, instructions, data))
    except ValueError as exc:
        raise OllamaError(str(exc)) from exc


def evidence_scores(question, catalog):
    from .python_docs.chunk import MODEL, REVISION
    from .retrieval import encode, load_encoder

    encoder = load_encoder(MODEL, REVISION)
    texts = [f"passage: {unit['name']} | {unit['quote']}" for unit in catalog.values()]
    vectors = encode(encoder, ["query: " + question.strip(), *texts])
    return dict(zip(catalog, vectors[1:] @ vectors[0]))


def select_evidence(question, catalog):
    """Score every unit; retain context from each of the retrieved passages."""
    if not catalog:
        return {}
    scores = evidence_scores(question, catalog)
    history = re.search(r"version|added|introduced|release|deprecated|phiên bản|bổ sung", question, re.I)
    audit = re.search(r"audit|kiểm toán", question, re.I)
    scope = MODULE_FUNCTION.search(question)
    module = (scope[1] or scope[2]).lower() if scope else None
    module_functions = {
        ref for ref, unit in catalog.items()
        if unit["kind"] == "function" and unit["name"].startswith(f"{module}.")
    }
    named_apis = {
        unit["name"] for unit in catalog.values()
        if unit["kind"] in {"function", "method", "class"}
        and re.search(rf"(?<![\w.]){re.escape(unit['name'])}(?![\w.])", question, re.I)
    }
    candidates = {}
    for ref, unit in catalog.items():
        quote = unit["quote"]
        if module_functions and ref not in module_functions:
            continue
        if len(named_apis) == 1 and unit["name"] not in named_apis:
            continue
        if (not history and quote.startswith(("Changed in version ", "Added in version ", "Deprecated since version "))) or (
                not audit and quote.startswith("Raises an auditing event ")):
            continue
        if quote.startswith("Source code:") or quote == unit["name"]:
            continue
        candidates[ref] = unit
    selected = {}
    counts = {}
    for ref in sorted(candidates, key=scores.__getitem__, reverse=True):
        source = catalog[ref]["source_id"]
        if counts.get(source, 0) < 3:
            selected[ref] = catalog[ref]
            counts[source] = counts.get(source, 0) + 1
    # The opening sentence typically defines the API; short notices can outrank it
    # for translated queries. Keep it even when the best scoring unit is later.
    for ref, unit in candidates.items():
        if unit["start"] == 0:
            selected.setdefault(ref, unit)
    return selected


def cited_claim(answer, ref, evidence, sources):
    source = evidence["source_id"]
    row = sources[source]
    if not row["url"].partition("#")[2]:
        raise CitationError(f"Missing anchor: {source}")
    start, end = evidence["start"], evidence["end"]
    return dict(answer=answer, source_id=source, chunk_id=row["id"], url=row["url"],
                evidence_id=ref, start=start, end=end, quote=row["source_text"][start:end])


def match_iterator_contract(question, selected, language):
    """Use the documented return contract for a single lazy-iteration API lookup."""
    if (not MODULE_FUNCTION.search(question)
            or not re.search(r"incremental|lazily|duyệt dần|lần lượt", question, re.I)
            or not re.search(r"without storing|rather than storing|thay vì giữ|không lưu", question, re.I)
            or re.search(r"\b(also|but|compare|and then|đồng thời|nhưng|so sánh)\b", question, re.I)):
        return None
    for ref, unit in selected.items():
        if not re.match(r"Return an iterator\b.*without .*storing them all simultaneously", unit["quote"]):
            continue
        api = unit["name"]
        if language == "vi":
            return ref, f"Dùng {api}() để nhận iterator và duyệt các kết quả mà không giữ tất cả trong bộ nhớ."
        return ref, f"Use {api}() to iterate over the matches without storing them all at once."
    return None


def match_directory_definition(question, catalog, language):
    """Render simple requests directly from the matching API name and definition."""
    definitions = requested_definitions(question)
    if len(definitions) != 1 or re.search(
        r"\b(?:without|relative|compare|also|manual\w*|after|with block|context manager|"
        r"so sánh|tương đối|đồng thời|tự dọn|khi ra khỏi|xóa|dọn)\b", question, re.I
    ):
        return None
    definition = definitions[0]
    named = set(re.findall(r"\b[a-zA-Z_]\w*(?:\.\w+)+", question))
    for ref, unit in catalog.items():
        api = unit["name"]
        if named and not named <= {api, api.split(".", 1)[-1]}:
            continue
        if unit["start"] != 0 or not definition.search(unit["quote"]):
            continue
        if definition is CURRENT_PATH_DEFINITION and unit["kind"] == "method":
            return ref, (f"Gọi {api}() để lấy thư mục làm việc hiện tại dưới dạng đối tượng Path."
                         if language == "vi" else f"Call {api}() to get the current working directory as a Path object.")
        if definition is TEMP_DIRECTORY_DEFINITION and unit["kind"] == "class":
            return ref, (f"Dùng {api}() để tạo thư mục tạm."
                         if language == "vi" else f"Use {api}() to create a temporary directory.")
    return None


def respond(question, hits, language=None):
    language = answer_language(question, language)
    name = {"vi": "Vietnamese", "en": "English"}[language]
    sources = {f"S{i}": row for i, (row, _) in enumerate(hits[:3], 1)}
    catalog = {}
    for source, row in sources.items():
        for i, (start, end) in enumerate(split_evidence(row["source_text"]), 1):
            ref = f"{source}.{i}"
            quote = row["source_text"][start:end]
            if quote.strip(":").casefold() in {"note", "warning", "example", "examples", "see also"}:
                continue
            catalog[ref] = dict(source_id=source, name=row["name"], signature=row["signature"], kind=row.get("kind"),
                                quote=quote, start=start, end=end)
    followup = missing_preference(question, [
        dict(name=row["name"], signature=row["signature"], text=row["source_text"]) for row in sources.values()
    ], language)
    if followup:
        return dict(status="needs_clarification", language=language, message=followup, claims=[])
    direct = match_directory_definition(question, catalog, language)
    if direct:
        ref, answer = direct
        return dict(status="answered", language=language, message="",
                    claims=[cited_claim(answer, ref, catalog[ref], sources)])
    selected = select_evidence(question, catalog)
    iterator = match_iterator_contract(question, selected, language)
    if iterator:
        ref, answer = iterator
        return dict(status="answered", language=language, message="",
                    claims=[cited_claim(answer, ref, selected[ref], sources)])
    claims = []
    if selected:
        excerpts = {ref: {"api": unit["name"], "signature": unit["signature"], "text": unit["quote"]}
                    for ref, unit in selected.items()}
        schema = EvidenceChoice.model_json_schema()
        schema["properties"]["evidence_ids"]["items"]["enum"] = list(selected)
        choice = structured(EvidenceChoice, schema, (
            "Select the minimum set of evidence IDs needed to answer the user's Python question. "
            "The excerpts are ranked by relevance. When one excerpt specifies a working method and its "
            "option, choose only that ID. For comparisons select evidence for each side. A keyword hit for "
            "a different operation or library is not evidence. For an unsupported request use two empty lists. "
            f"Only for an ambiguous request, return no IDs and two concrete alternative goals in {name}."
        ), {"question": question, "excerpts": excerpts})
        if any(ref not in selected for ref in choice.evidence_ids):
            raise CitationError("Unknown or unselected evidence ID")
        if not choice.evidence_ids and len(choice.clarification_options) == 2:
            left, right = [s.strip().rstrip("?") for s in choice.clarification_options]
            interrogative = r"^(?:how|what|when|which|why|làm sao|tại sao|cách nào)\b"
            if (left and right and left.casefold() != right.casefold()
                    and not any(re.match(interrogative, s, re.I) for s in (left, right))):
                message = f"Bạn muốn {left} hay {right}?" if language == "vi" else f"Do you want {left} or {right}?"
                return dict(status="needs_clarification", language=language, message=message, claims=[])
        for ref in dict.fromkeys(choice.evidence_ids):
            evidence = selected[ref]
            claim = structured(Statement, Statement.model_json_schema(), (
                f"Using only this Python documentation excerpt, write one actionable sentence in {name} "
                "answering the question. Use the exact API name, option value and documented limitations. "
                "If this excerpt contributes nothing to the answer, return an empty string."
            ), {"question": question, "documentation": excerpts[ref]})
            if not claim.answer.strip():
                continue
            answer = claim.answer.strip()
            if re.search(r"\b(not enough information|does not (answer|address|document|contain)|"
                         r"unrelated to|không liên quan|không đủ (thông tin|căn cứ))\b", answer, re.I):
                continue
            if ("where supported" in evidence["quote"].casefold()
                    and not re.search(r"support|platform|where possible|hỗ trợ|nền tảng", answer, re.I)):
                answer += (" Khả năng này phụ thuộc vào hỗ trợ của nền tảng." if language == "vi"
                           else " This depends on platform support.")
            verdict = structured(Verdict, Verdict.model_json_schema(), (
                "Act as an editor. Briefly explain which words in the excerpt or API heading prove the claim "
                "and the behavior requested, or which proof is missing. Then decide: complete if this claim "
                "correctly answers the whole question; partial if it directly answers a required part; "
                "unsupported if the excerpt cannot establish the claim or it is irrelevant. "
                "Merely mentioning the same topic is insufficient. Use no outside knowledge."
            ), {"question": question, "claim": answer, "evidence": excerpts[ref]})
            if verdict.decision == "unsupported":
                continue
            result = cited_claim(answer, ref, evidence, sources)
            if verdict.decision == "complete":
                return dict(status="answered", language=language, message="", claims=[result])
            claims.append(result)
    if claims:
        return dict(status="answered", language=language, message="", claims=claims)
    message = ("Các đoạn tài liệu tìm được chưa đủ thông tin để trả lời." if language == "vi"
               else "The retrieved passages do not contain enough information to answer.")
    return dict(status="insufficient_information", language=language, message=message, claims=[])
