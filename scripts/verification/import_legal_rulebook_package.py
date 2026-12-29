"""Validate and stage an immutable legal research release without running package code."""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[2]
NAME = "ComplianceSahayak_Legal_Rulebook_Package"
FORMAT = "compliancesahayak-legal-research/v1"
QUESTIONS = {f"UQ-{number:03}" for number in range(1, 7)}
ID = re.compile(r"\b(?:SRC|PROV|OBL|AMD|EXM|UQ)-[0-9]+\b")
EXPECTED = {"sources": 41, "pages": 196, "provisions": 181, "obligations": 23, "amendments": 19,
            "exemptions": 11, "evidence": 23, "hindi": 36, "questions": 6}
SINGLE_OPERATION = "SINGLE_OPERATION"
MULTIPLE_OPERATIONS = "MULTIPLE_OPERATIONS"
AMBIGUOUS_OPERATION = "AMBIGUOUS_OR_INSUFFICIENTLY_STRUCTURED"
OPERATION_FORMS = {
    "insertion": SINGLE_OPERATION,
    "substitution": SINGLE_OPERATION,
    "omission_and_substitution": MULTIPLE_OPERATIONS,
    "insertion_and_substitution": MULTIPLE_OPERATIONS,
    "insertion_omission_and_amendment": MULTIPLE_OPERATIONS,
    "amendment_insertion_and_omission": MULTIPLE_OPERATIONS,
    "major_overhaul_substitution_and_insertion": MULTIPLE_OPERATIONS,
    "omission_substitution_and_insertion": MULTIPLE_OPERATIONS,
    "insertion_then_substitution": MULTIPLE_OPERATIONS,
    "insertion_then_amendment": MULTIPLE_OPERATIONS,
    "insertion_and_omission": MULTIPLE_OPERATIONS,
    "insertion_omission": MULTIPLE_OPERATIONS,
}
# These records use a singular label for changes to separate clauses.
GROUPED_INSERTIONS = {
    "AMD-009": ("PROV-0138",),
    "AMD-015": ("PROV-0105", "PROV-0106", "PROV-0107"),
    "AMD-018": ("PROV-0160", "PROV-0161"),
}
RECORD_FILES = {
    "sources": ("source_manifest.json", "source_id", "SRC"),
    "provisions": ("provisions.jsonl", "provision_id", "PROV"),
    "obligations": ("obligations.json", "obligation_id", "OBL"),
    "amendments": ("amendment_history.json", "amendment_id", "AMD"),
    "exemptions": ("exemptions.json", "exemption_id", "EXM"),
    "evidence": ("evidence_requirements.json", "obligation_id", "OBL"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n").encode()


def parse(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f"Invalid JSON number: {value}")

    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def relative(name):
    require(isinstance(name, str) and name and not any(c in name for c in ("\\", ":", "\x00")),
            f"Unsafe package path: {name!r}")
    require(all(part not in {"", ".", ".."} for part in name.split("/")), f"Unsafe package path: {name!r}")
    return PurePosixPath(name)


def package_members(package, archive):
    require(package.is_dir() and not package.is_symlink(), f"Invalid package folder: {package}")
    require(archive.is_file() and not archive.is_symlink(), f"Invalid ZIP: {archive}")
    local = {}
    for path in sorted(package.rglob("*")):
        name = path.relative_to(package).as_posix()
        relative(name)
        require(not path.is_symlink(), f"Package symlink: {name}")
        if not path.is_dir():
            require(path.is_file(), f"Non-regular package file: {name}")
            local[name] = path.read_bytes()

    seen = set()
    archived = set()
    with ZipFile(archive) as source:
        for member in source.infolist():
            name = member.orig_filename.removesuffix("/")
            relative(name)
            mode = stat.S_IFMT(member.external_attr >> 16)
            require(mode in (0, stat.S_IFDIR if member.is_dir() else stat.S_IFREG),
                    f"Non-regular ZIP member: {name}")
            require(name not in seen, f"Duplicate ZIP member: {name}")
            seen.add(name)
            require(name == package.name or name.startswith(package.name + "/"), f"Unexpected ZIP root: {name}")
            if member.is_dir():
                continue
            key = name.removeprefix(package.name + "/")
            require(key in local and member.file_size == len(local[key]) and source.read(member) == local[key],
                    f"ZIP and extracted package disagree: {key}")
            archived.add(key)
    require(archived == local.keys(), f"ZIP and extracted package disagree: missing {sorted(local.keys() - archived)}")
    return local


def indexed(records, key, prefix):
    require(isinstance(records, list), f"Expected array of {prefix} records")
    result = {}
    for row in records:
        value = row[key]
        require(isinstance(value, str) and re.fullmatch(prefix + r"-[0-9]+", value), f"Invalid {key}: {value!r}")
        require(value not in result, f"Duplicate {key}: {value}")
        result[value] = row
    return result


def page_span(value, maximum):
    require(type(value) in (int, str) and re.fullmatch(r"[1-9][0-9]*(?:-[1-9][0-9]*)?", str(value)),
            f"Invalid page reference: {value!r}")
    ends = [int(part) for part in str(value).split("-")]
    require(ends[0] <= ends[-1] <= maximum, f"Invalid page reference: {value!r} (source has {maximum} pages)")
    return list(range(ends[0], ends[-1] + 1))


def ids_in(value):
    return set(ID.findall(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)))


def links(values, allowed, label):
    require(isinstance(values, list) and all(isinstance(value, str) for value in values), f"Invalid links: {label}")
    require(len(values) == len(set(values)), f"Duplicate links: {label}")
    for value in values:
        require(value in allowed, f"Dangling reference in {label}: {value}")


def read_questions(content):
    raw = content.decode("utf-8")
    headings = list(re.finditer(r"^## (UQ-[0-9]+): (.+)$", raw, re.M))
    records = {}
    for index, heading in enumerate(headings):
        key, title = heading.groups()
        require(key not in records, f"Duplicate unresolved question: {key}")
        end = headings[index + 1].start() if index + 1 < len(headings) else len(raw)
        records[key] = {"question_id": key, "title": title, "original_section": raw[heading.start():end], "status": "OPEN"}
    require(records.keys() == QUESTIONS, "Expected unresolved questions UQ-001 through UQ-006")
    return records


def validate(members):
    for name in ("README.md", "FINAL_COMPLETENESS_REPORT.md", "validate_package.py"):
        require(name in members and members[name].strip(), f"Missing package file: {name}")
    tables = {}
    for table, (path, key, prefix) in RECORD_FILES.items():
        raw = members[path]
        rows = [parse(line) for line in raw.decode("utf-8").splitlines() if line.strip()] if path.endswith(".jsonl") else parse(raw)
        tables[table] = indexed(rows, key, prefix)
    sources, provisions, obligations, amendments, exemptions, evidence = tables.values()
    source_ids = {}
    for key, row in sources.items():
        path = "source_documents/" + str(relative(row["relative_path"]))
        require(path not in source_ids, f"Duplicate PDF path: {path}")
        source_ids[path] = key
        require(path in members, f"Missing source PDF: {path}")
        content = members[path]
        require(path.lower().endswith(".pdf") and content.startswith(b"%PDF-"), f"Invalid source PDF: {path}")
        require(len(content) == row["file_size"] and digest(content) == row["sha256"], f"Source SHA-256 or size mismatch: {path}")
        require(type(row["page_count"]) is int and row["page_count"] > 0, f"Invalid page count: {key}")
    require(source_ids.keys() == {name for name in members if name.startswith("source_documents/") and name.lower().endswith(".pdf")},
            "Unexpected or missing source PDFs")

    questions = read_questions(members["unresolved_questions.md"])
    matrix = parse(members["applicability_matrix.json"])
    require(isinstance(matrix["dimensions"], dict), "Invalid applicability dimensions")
    universe = set().union(sources, provisions, obligations, amendments, exemptions, questions)
    for table in (*tables.values(), questions):
        for key, row in table.items():
            for ref in ids_in(row) - universe:
                raise ValueError(f"Dangling reference in {key}: {ref}")
    pages = {}
    reader = csv.DictReader(io.StringIO(members["page_coverage.csv"].decode("utf-8")))
    require(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)), "Invalid page ledger header")
    for row in reader:
        require(None not in row and None not in row.values(), "Malformed page ledger row")
        sid = row["source_id"]
        require(sid in sources, f"Dangling page source: {sid}")
        require(re.fullmatch(r"[1-9][0-9]*", row["pdf_page_index"]), f"Invalid page index: {row['pdf_page_index']}")
        key = sid, int(row["pdf_page_index"])
        require(key not in pages, f"Duplicate page: {key}")
        require(row["filename"] == sources[sid]["original_filename"], f"Page filename mismatch: {key}")
        require(row["visual_inspection_status"] in {"inspected", "not_inspected"}, f"Invalid visual status: {key}")
        page_links = [value.strip() for value in re.split(r"[;,]", row["provision_ids"]) if value.strip()]
        links(page_links, provisions, f"page {key}")
        pages[key] = {"original": row, "provision_ids": sorted(page_links)}
    expected = {(sid, page) for sid, row in sources.items() for page in range(1, row["page_count"] + 1)}
    require(pages.keys() == expected, "Missing or invalid page coverage")

    direct = defaultdict(set)
    normalized = {}
    for key, row in provisions.items():
        sid = row["source_id"]
        require(sid in sources, f"Dangling source reference in {key}: {sid}")
        span = page_span(row["page_index"], sources[sid]["page_count"])
        require(row["qualified_legal_approval_pending"] is True, f"Unexpected approval state: {key}")
        for page in span:
            direct[sid, page].add(key)
        count = sum(pages[sid, page]["original"]["visual_inspection_status"] == "inspected" for page in span)
        normalized[key] = {"source_id": sid, "pdf_page_indices": span,
                           "visual_page_coverage": "full" if count == len(span) else "partial" if count else "none",
                           "inspected_page_count": count, "effective_date_asserted": row["effective_date"],
                           "effective_date_status": row["effective_date_reconciled"]}
    hindi = {}
    for row in parse(members["hindi_comparison.json"]):
        hp = row["hindi_page_index"]
        require(type(hp) is int and ("SRC-029", hp) in pages and 1 <= hp <= 36, f"Invalid Hindi page: {hp}")
        require(hp not in hindi, f"Duplicate Hindi page: {hp}")
        require(row["bilingual_review_status"] == "REQUIRES_BILINGUAL_REVIEW", f"Unexpected bilingual approval: {hp}")
        require(row["comparison_status"] in {"PROVISIONALLY_ALIGNED", "DIVERGENT"}, f"Invalid Hindi comparison status: {hp}")
        ep = row["english_page_indices"]
        require(isinstance(ep, list) and ep and all(type(i) is int and i >= 37 and ("SRC-029", i) in pages for i in ep)
                and len(set(ep)) == len(ep), f"Invalid English counterpart pages: Hindi p{hp}")
        permitted = set().union(*(direct["SRC-029", i] for i in ep))
        links(row["linked_provision_ids"], permitted, f"Hindi p{hp} counterpart")
        require(row.get("unresolved_question_id") in questions if row["comparison_status"] == "DIVERGENT"
                else row.get("unresolved_question_id") in (None, *questions), f"Invalid Hindi question link: p{hp}")
        hindi[hp] = row
    require(hindi.keys() == set(range(1, 37)), "Missing Hindi comparison page")
    require(hindi[24]["unresolved_question_id"] == "UQ-006" and hindi[24]["comparison_status"] == "DIVERGENT"
            and 70 in hindi[24]["english_page_indices"], "Missing UQ-006 Hindi/English divergence")

    text_files = defaultdict(list)
    for name, content in members.items():
        if match := re.fullmatch(r"extracted_text/(SRC-[0-9]+)/page_([0-9]{4})(?:_ocr(?:_hi)?)?\.txt", name):
            key = match[1], int(match[2])
            require(key in pages, f"Invalid extracted text page: {name}")
            if content.decode("utf-8").strip():
                text_files[key].append({"path": name, "sha256": digest(content)})
    for key, page in pages.items():
        sid, number = key
        counterparts = set(hindi[number]["linked_provision_ids"]) if sid == "SRC-029" and number in hindi else set()
        require(set(page["provision_ids"]) == direct[key] | counterparts, f"Page/provision links disagree: {key}")
        require(text_files[key], f"Missing usable page text: {key}")
        status = page["original"]["ocr_status"]
        suffix = "_ocr_hi.txt" if status == "completed_hi_IN" else ".txt" if status == "not_needed" else "_ocr.txt"
        text_path = f"extracted_text/{sid}/page_{number:04}{suffix}"
        require(any(artifact["path"] == text_path for artifact in text_files[key]), f"Missing selected text: {text_path}")
        page.update(source_id=sid, pdf_page_index=number, source_sha256=sources[sid]["sha256"],
                    source_pdf_path="source_documents/" + sources[sid]["relative_path"],
                    direct_provision_ids=sorted(direct[key]), counterpart_provision_ids=sorted(counterparts),
                    selected_text_path=text_path, text_artifacts=sorted(text_files[key], key=lambda item: item["path"]),
                    language="hi" if status == "completed_hi_IN" else sources[sid]["language"],
                    ocr_confidence_scope="PROVISION_ONLY" if direct[key] else "NOT_SUPPLIED_PER_PAGE",
                    ocr_confidence_by_provision={pid: provisions[pid]["ocr_confidence_assessed"] for pid in sorted(direct[key])})

    for key, row in amendments.items():
        require(row["original_provision_id"] in provisions and row["amending_provision_id"] in provisions,
                f"Dangling amendment provision: {key}")
        for ref in row["source_references"]:
            match = re.fullmatch(r"(SRC-[0-9]+):p(.+)", ref)
            require(match and match[1] in sources, f"Invalid amendment source reference in {key}: {ref}")
            page_span(match[2], sources[match[1]]["page_count"])
    for table in (obligations, exemptions, evidence):
        for key, row in table.items():
            links(row["linked_provision_ids"], provisions, key)
            require(row["linked_provision_ids"], f"Missing provision links: {key}")
            if table is not evidence:
                require(row["legal_approval_status"] == "pending_qualified_legal_review", f"Unexpected approval: {key}")
    for key, row in obligations.items():
        children = [child["provision_id"] for child in row["child_provision_relationships"]]
        links(children, provisions, f"{key} child")
        require(set(children) == set(row["linked_provision_ids"]), f"Obligation child links disagree: {key}")
    require(evidence.keys() == obligations.keys(), "Evidence obligation IDs disagree")
    for key, row in evidence.items():
        require(set(row["linked_provision_ids"]) == set(obligations[key]["linked_provision_ids"]),
                f"Evidence provision links disagree: {key}")
    require(not (ids_in(matrix) - universe), "Dangling applicability matrix reference")
    return tables, pages, normalized, hindi, questions, matrix


def classify_amendment(amendment):
    operation = amendment["operation"]
    if operation == "insertion" and amendment["amendment_id"] in GROUPED_INSERTIONS:
        return MULTIPLE_OPERATIONS
    return OPERATION_FORMS.get(operation, AMBIGUOUS_OPERATION) if isinstance(operation, str) else AMBIGUOUS_OPERATION


def repository_sources(repository, sources):
    ledger_path = "docs/legal/PHASE_10D_SOURCE_TO_RULE_LEDGER.json"
    supplement_path = "docs/legal/REMEDIATION_SOURCE_LEDGER.json"
    candidate_path = "apps/backend/app/legal/remediation_review_v1.json"
    records = defaultdict(list)
    ledger = (repository / ledger_path).read_bytes()
    ledger_hash = digest(ledger)
    for row in parse(ledger)["sources"]:
        if row["sha256"]:
            records[row["sha256"]].append({"source_id": row["source_id"], "ledger": ledger_path,
                                          "ledger_sha256": ledger_hash})
    crosswalk = [{"source_id": key, "sha256": row["sha256"], "package_path": "source_documents/" + row["relative_path"],
                  "instrument_date": row["instrument_date"], "publication_date": row["publication_date"],
                  "repository_matches": sorted(records[row["sha256"]], key=lambda match: match["source_id"])}
                 for key, row in sorted(sources.items())]
    unmatched = [row["source_id"] for row in crosswalk if not row["repository_matches"]]
    require(not unmatched, f"Unmatched repository source IDs: {', '.join(unmatched)}")
    supplement = parse((repository / supplement_path).read_bytes())["source_updates"]
    supplemental = []
    for key in ("PCR-910-GAZETTE", "PCR-910"):
        row = supplement[key]
        path = relative(row["path"])
        local = repository / path
        require(local.is_file() and local.resolve().is_relative_to(repository)
                and digest(local.read_bytes()) == row["sha256"], f"Supplemental source integrity mismatch: {key}")
        supplemental.append({"source_id": key, "sha256": row["sha256"], "repository_path": str(path),
                             "ledger": supplement_path, "official_url": row["url"], "classification": row["classification"],
                             "pdf_pages": [1, 2] if key == "PCR-910-GAZETTE" else [40, 41],
                             "review_status": "SUPPLEMENTAL_EVIDENCE_PENDING_REVIEW", "question_id": "UQ-001"})
    raw_candidate = (repository / candidate_path).read_bytes()
    items = {item["id"]: item for item in parse(raw_candidate)["obligations"]}
    return crosswalk, supplemental, {"path": candidate_path, "sha256": digest(raw_candidate)}, items


def semantic_overlay(tables, visual, questions, supplemental, candidate, items):
    sources, provisions, obligations, amendments, exemptions, evidence = tables.values()
    entries = []
    def add(key, record, updated, reason, citations, reviewer, confidence="TEXT_SUPPORTED"):
        entries.append({"issue_id": key, "original": record, "proposal": updated, "reason": reason,
                        "references": citations, "reviewer": reviewer, "confidence": confidence,
                        "review_status": "PROPOSED_PENDING_REVIEW", "blocks_execution": True})

    def cite(*keys):
        return [{"source_id": provisions[key]["source_id"], "pdf_pages": visual[key]["pdf_page_indices"],
                 "provision_id": key, "sha256": sources[provisions[key]["source_id"]]["sha256"]} for key in keys]

    for table, key in ((obligations, "OBL-017"), (exemptions, "EXM-009")):
        row = table.get(key)
        if row and "PROV-0081" in row["linked_provision_ids"]:
            proposed = {"linked_provision_ids": ["PROV-0084" if pid == "PROV-0081" else pid for pid in row["linked_provision_ids"]]}
            if "child_provision_relationships" in row:
                proposed["child_provision_relationships"] = [
                    {**child, "provision_id": "PROV-0084"} if child["provision_id"] == "PROV-0081" else child
                    for child in row["child_provision_relationships"]]
            add(f"rule26g-link:{key}", row, proposed, "The cited provision is a manufacture-date proviso. Rule 26(g) is a separate amendment.",
                cite("PROV-0081", "PROV-0084"), "LEGAL_AND_TECHNICAL")
    if "PROV-0084" in provisions:
        add("rule26g-retained-quantity", {**candidate, "record": items["online-loose-commodities"]},
            {"required_duty_for_review": "Rule 26(g)(iv) retains net quantity in standard units or number where sold by number."},
            "Existing bounded predicate omits retained quantity or count.", cite("PROV-0084"), "LEGAL_AND_TECHNICAL")
    if "OBL-005" in obligations:
        keys = ("PROV-0029", "PROV-0098", "PROV-0099", "PROV-0081")
        add("manufacture-date-versions", {"obligation": obligations["OBL-005"], "provisions": [provisions[key] for key in keys],
                                           "transition": amendments["AMD-011"]},
            {"separate": list(keys), "selected_effective_date": None, "question_ids": ["UQ-001"]},
            "Separate historical text, Rule 5 omission, Rule 6 date wording, commencement chain, and electronics and warranty provisos.",
            cite(*keys), "QUALIFIED_LEGAL")
    if "SRC-035" in sources:
        add("gsr418-date-conflict", {"source": sources["SRC-035"], "amendment": amendments["AMD-018"],
                                     "candidate": {**candidate, "record": items["registry-2026"]}},
            {"instrument_date": sources["SRC-035"]["instrument_date"], "publication_date": sources["SRC-035"]["publication_date"],
             "commencement_basis": "publication in Official Gazette", "selected_effective_date": None},
            "Package uses 1 June 2026 and existing candidate uses 29 May 2026.", cite("PROV-0159", "PROV-0161"), "QUALIFIED_LEGAL")
    for key, row in sorted(provisions.items()):
        status = visual[key]["visual_page_coverage"]
        if row["source_visually_verified"] and status != "full":
            add(f"visual-coverage:{key}", {"provision_id": key, "source_visually_verified": row["source_visually_verified"],
                                          "visual_verification_status": row["visual_verification_status"]},
                {"derived_page_coverage": status}, "Inspected pages do not cover the whole cited span.",
                cite(key), "SOURCE_VERIFICATION", "DERIVED_FROM_PAGE_LEDGER")
    for key, row in sorted(evidence.items()):
        add(f"evidence-planning:{key}", row, {"classification": "PLANNING_METADATA", "requirements": [
            "Define atomic predicates and applicability facts", "Specify required and alternative evidence",
            "Bind evidence to source, dossier, package or listing, and legal event"]},
            "Bundled evidence examples do not define per-duty requirements.", cite(*row["linked_provision_ids"]), "LEGAL_AND_TECHNICAL")
    for key, row in sorted(amendments.items()):
        classification = classify_amendment(row)
        if classification != SINGLE_OPERATION or key == "AMD-002":
            cited_ids = dict.fromkeys((row["original_provision_id"], row["amending_provision_id"],
                                      *GROUPED_INSERTIONS.get(key, ())))
            add(f"amendment-edge:{key}", row, {"operation_classification": classification,
                                              "instrument_being_amended": row["original_instrument"],
                                              "asserted_preceding_text_id": row["original_provision_id"],
                                              "operation_edges_require_review": True},
                "Distinguish the affected instrument from predecessor text and resolve the operation edges.",
                cite(*cited_ids), "QUALIFIED_LEGAL",
                "UNRESOLVED" if classification == AMBIGUOUS_OPERATION else "TEXT_SUPPORTED")
    for key in ("EXM-004", "EXM-010", "EXM-011"):
        if key in exemptions:
            row = exemptions[key]
            add(f"exemption-scope:{key}", row, {"require_atomic_relief_targets": True},
                "Separate versions or relief branches, eligibility, exceptions and surviving duties.",
                cite(*row["linked_provision_ids"]), "QUALIFIED_LEGAL")
    extra_links = {
        "UQ-001": ("OBL-005",), "UQ-002": ("PROV-0092", "PROV-0094"),
        "UQ-003": (), "UQ-004": ("OBL-009", "OBL-023"),
        "UQ-005": ("EXM-005", "PROV-0057"), "UQ-006": ("OBL-022", "PROV-0062"),
    }
    for key, question in sorted(questions.items()):
        linked = (ids_in(question["original_section"]) - {key}) | (set(extra_links[key]) & set().union(*tables.values()))
        linked |= {record_id for table in tables.values() for record_id, row in table.items() if key in ids_in(row)}
        question["linked_record_ids"] = sorted(linked)
        if key == "UQ-001":
            question["supplemental_sources"] = supplemental
        reference_pages = {"UQ-001": [("SRC-002", [2])], "UQ-002": [("SRC-011", [2]), ("SRC-012", [2])],
                           "UQ-004": [("SRC-005", [1, 5])], "UQ-005": [("SRC-029", [68])],
                           "UQ-006": [("SRC-029", [24, 70])]}
        refs = [{"source_id": sid, "pdf_pages": page_numbers, "sha256": sources[sid]["sha256"]}
                for sid, page_numbers in reference_pages.get(key, []) if sid in sources]
        add(f"open-question:{key}", {"question_id": key, "original_section": question["original_section"]},
            {"status": "OPEN", "linked_record_ids": question["linked_record_ids"]},
            "Keep unresolved. Supplemental evidence does not resolve interpretation or confer approval.",
            refs or cite(*(ref for ref in sorted(linked) if ref in provisions)),
            "QUALIFIED_BILINGUAL_LEGAL" if key == "UQ-006" else "QUALIFIED_LEGAL", "UNRESOLVED")
    return sorted(entries, key=lambda row: row["issue_id"])


def build_release(package, archive, repository):
    members = package_members(package, archive)
    tables, pages, visual, hindi, questions, matrix = validate(members)
    counts = {**{key: len(table) for key, table in tables.items()}, "pages": len(pages),
              "hindi": len(hindi), "questions": len(questions)}
    require(counts == EXPECTED, f"Unexpected supplied package counts: {counts}")
    crosswalk, supplemental, candidate, items = repository_sources(repository, tables["sources"])
    overlay = semantic_overlay(tables, visual, questions, supplemental, candidate, items)
    member_hashes = {name: digest(content) for name, content in sorted(members.items())}
    outputs = {"original/" + name: content for name, content in members.items() if not name.startswith("source_documents/")}
    outputs["canonical_provisions.jsonl"] = b"".join(encoded({"original": row, "normalized": visual[key]})
                                                      for key, row in sorted(tables["provisions"].items()))
    for table in ("obligations", "amendments", "exemptions", "evidence"):
        outputs[f"canonical_{table}.json"] = encoded([
            {"original": row, "normalized": {"execution_status": "RESEARCH_ONLY",
              **({"purpose": "PLANNING_METADATA"} if table == "evidence" else {}),
              **({"notification_date": row["notification_date"], "publication_date": row["publication_date"],
                   "commencement_assertion": row["commencement_date"], "selected_effective_date": None,
                   "operation_classification": classify_amendment(row)}
                 if table == "amendments" else {})}}
            for _, row in sorted(tables[table].items())])
    data = {
        "source_crosswalk": crosswalk, "page_provenance": [page for _, page in sorted(pages.items())],
        "hindi_comparison": [row for _, row in sorted(hindi.items())], "unresolved_questions": list(questions.values()),
        "applicability_matrix": matrix, "proposed_overlay": {"version": 1, "applied": False, "entries": overlay},
        "quarantine_inventory": {"version": 1, "entries": overlay},
        "import_validation_report": {"status": "VALIDATED_WITH_QUARANTINE", "zip_matches_extracted": True,
                                     "source_sha256_verified": len(crosswalk),
                                     "repository_matches": sum(bool(row["repository_matches"]) for row in crosswalk),
                                     "record_counts": counts,
                                     "visual_coverage": dict(Counter(row["visual_page_coverage"] for row in visual.values())),
                                     "quarantine_counts": dict(Counter(row["issue_id"].split(":")[0] for row in overlay)),
                                     "qualified_legal_approvals": 0, "executable_predicates": 0},
    }
    outputs.update({f"{name}.json": encoded(content) for name, content in data.items()})
    outputs["README.md"] = (b"# Offline legal research release\n\n"
        b"Original non-PDF files are byte copies under original/. PDF bytes remain in the verified supplied package.\n"
        b"Use release_manifest.json and source_crosswalk.json to verify them. Canonical projections retain raw values.\n"
        b"Proposed overlays are pending review and unapplied. This release is for research only.\n")
    body = {"format": FORMAT, "classification": "RESEARCH_CANDIDATE", "activation_supported": False,
            "package_member_sha256": member_hashes, "supplemental_sources": supplemental,
            "output_sha256": {name: digest(content) for name, content in sorted(outputs.items())}}
    release_digest = digest(encoded(body))
    outputs["release_manifest.json"] = encoded({**body, "release_sha256": release_digest})
    return release_digest, outputs


def stage(package, archive, output, repository):
    output_path = output.resolve()
    for protected in (package.resolve(), archive.resolve(), repository.resolve()):
        require(not output_path.is_relative_to(protected) and not protected.is_relative_to(output_path),
                f"Output overlaps a protected path: {protected}")
    require(not output.is_symlink(), f"Output is a symbolic link: {output}")
    release_digest, outputs = build_release(package, archive, repository.resolve())
    try:
        output.mkdir()
    except FileExistsError:
        require(output.is_dir() and not output.is_symlink(), f"Output already exists: {output}")
        existing = {}
        for path in output.rglob("*"):
            require(not path.is_symlink(), f"Existing output has a symbolic link: {path}")
            if not path.is_dir():
                require(path.is_file(), f"Non-regular existing output: {path}")
                existing[path.relative_to(output).as_posix()] = path.read_bytes()
        require(existing == outputs, "Output already exists and is incomplete or differs. Existing output preserved.")
        return release_digest, "REPLAY_VERIFIED"
    # Exclusive creation avoids overwrites. The manifest is the completion marker.
    for name, content in outputs.items():
        target = output / relative(name)
        target.parent.mkdir(exist_ok=True, parents=True)
        with target.open("xb") as file:
            file.write(content)
    return release_digest, "IMPORTED"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = ROOT / "local/legal-sources"
    parser.add_argument("--package", type=Path, default=sources / NAME)
    parser.add_argument("--zip", type=Path, default=sources / f"{NAME}_CLEAN.zip")
    # stage() refuses an output inside the repository, so the default stays outside it.
    parser.add_argument("--output", type=Path,
                        default=Path.home() / "Downloads/ComplianceSahayak_Legal_Rulebook_Import_Staging")
    args = parser.parse_args()
    try:
        release_digest, status = stage(args.package, args.zip, args.output, ROOT)
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RuntimeError, BadZipFile, csv.Error) as error:
        print(json.dumps({"status": "REJECTED", "error": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({"status": status, "release_sha256": release_digest, "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
