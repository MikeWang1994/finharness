# -*- coding: utf-8 -*-
"""fincite 桥测试：打桩 subprocess runner，校验缓存、降级与引文抽取。"""
import json

from finharness.fincite_bridge import FinCiteBridge, extract_citations


def _ok_item():
    return {
        "status": "VERIFIED",
        "checks": {"exists": True, "in_force": True, "verbatim": True},
        "reasons": [],
    }


def test_verify_parses_json_and_caches() -> None:
    calls = {"n": 0}

    def runner(argv, timeout):
        calls["n"] += 1
        return 0, json.dumps(_ok_item()), ""

    bridge = FinCiteBridge({"fincite": {"cmd": ["fincite"], "timeout_sec": 5}}, runner=runner)
    cite = {"title": "某办法", "clause": "第十二条"}
    first = bridge.verify(cite)
    second = bridge.verify(cite)
    assert first["status"] == "VERIFIED"
    assert calls["n"] == 1, "同一引文只应调子进程一次"
    assert second is first


def test_nonzero_exit_degrades_unavailable() -> None:
    def runner(argv, timeout):
        return 2, "", "boom"

    bridge = FinCiteBridge({"fincite": {"cmd": ["fincite"]}}, runner=runner)
    res = bridge.verify({"doc_number": "〔2023〕1号"})
    assert res["status"] == "UNAVAILABLE"
    assert res["reason"] == "fincite_unavailable"


def test_subprocess_exception_degrades_unavailable() -> None:
    def runner(argv, timeout):
        raise TimeoutError("timeout")

    bridge = FinCiteBridge({"fincite": {"cmd": ["fincite"]}}, runner=runner)
    res = bridge.verify({"doc_number": "〔2023〕1号"})
    assert res["status"] == "UNAVAILABLE"


def test_bad_json_degrades_unavailable() -> None:
    def runner(argv, timeout):
        return 3, "not-json", ""

    bridge = FinCiteBridge({"fincite": {"cmd": ["fincite"]}}, runner=runner)
    res = bridge.verify({"doc_number": "〔2023〕1号"})
    assert res["status"] == "UNAVAILABLE"


def test_extract_citations_title_clause_and_docnum() -> None:
    text = "见《账户结算管理办法》第十二条（〔2023〕12号），另依银发〔2019〕1号执行。"
    cites = extract_citations(text)
    titles = [c["title"] for c in cites]
    docnums = [c["doc_number"] for c in cites]
    assert "账户结算管理办法" in titles
    assert any("〔2023〕12号" in d for d in docnums)
    assert any("〔2019〕1号" in d for d in docnums)


def test_extract_skips_bare_clause() -> None:
    # 裸条款引用（无书名号/文号）不抽，避免假 NOT_FOUND。
    cites = extract_citations("根据第十二条的规定办理即可。")
    assert cites == []
