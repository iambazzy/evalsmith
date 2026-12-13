"""Parse JUnit XML (as written by ``pytest --junitxml``) into ``{test_id: status}``."""

from __future__ import annotations

import xml.etree.ElementTree as ET

PASS, FAIL, SKIP, MISSING = "pass", "fail", "skip", "missing"


def parse_junit(xml_text: str) -> dict[str, str]:
    root = ET.fromstring(xml_text)
    results: dict[str, str] = {}
    for case in root.iter("testcase"):
        classname = case.get("classname") or ""
        name = case.get("name") or ""
        test_id = f"{classname}::{name}" if classname else name
        if case.find("failure") is not None or case.find("error") is not None:
            status = FAIL
        elif case.find("skipped") is not None:
            status = SKIP
        else:
            status = PASS
        if results.get(test_id) != FAIL:
            results[test_id] = status
    return results
