"""Comprehensive unit and integration tests for Lakshmi Research Intelligence."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.providers.base import deduplicate_works, normalize_doi, reconstruct_abstract
from app.services.ai_assistant import analyze_abstract_structure, parse_natural_language_query
from app.services.analytics import sanitize_csv_cell


def test_reconstruct_abstract():
    inv = {"CRISPR": [0], "gene": [1], "editing": [2], "works": [3], "well.": [4]}
    assert reconstruct_abstract(inv) == "CRISPR gene editing works well."
    assert reconstruct_abstract(None) == ""


def test_normalize_doi():
    assert normalize_doi("https://doi.org/10.1038/Nature12345") == "10.1038/nature12345"
    assert normalize_doi("http://dx.doi.org/10.1016/j.cell.2024.01.001") == "10.1016/j.cell.2024.01.001"
    assert normalize_doi("not-a-doi") is None


def test_csv_injection_sanitization():
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_csv_cell("Normal Title") == "Normal Title"


def test_deduplicate_works():
    works = [
        {"id": "W1", "doi": "10.1000/abc", "title": "Paper A", "publication_year": 2024, "provenance": {"provider": "openalex", "provider_id": "W1"}},
        {"id": "cr:1", "doi": "https://doi.org/10.1000/ABC", "title": "Paper A", "publication_year": 2024, "abstract": "Recovered abstract", "provenance": {"provider": "crossref", "provider_id": "10.1000/abc"}},
        {"id": "W2", "doi": None, "title": "Paper B", "publication_year": 2023, "provenance": {"provider": "openalex", "provider_id": "W2"}},
    ]
    deduped = deduplicate_works(works)
    assert len(deduped) == 2
    assert deduped[0]["abstract"] == "Recovered abstract"
    assert deduped[0]["provenance"]["alternate_ids"]["crossref"] == "10.1000/abc"


def test_nl_query_parser_and_abstract_analysis():
    parsed = parse_natural_language_query("Find open access CRISPR papers from 2021 to 2025")
    assert parsed["inferred_filters"]["year_from"] == 2021
    assert parsed["inferred_filters"]["year_to"] == 2025
    assert parsed["inferred_filters"]["is_oa"] is True
    assert "crispr" in parsed["extracted_search_terms"].lower()

    analysis = analyze_abstract_structure(
        "Test Study",
        "We aimed to investigate CRISPR efficacy. We used a randomized assay in 120 cells. Results showed significant improvement. Small sample size is a limitation.",
    )
    assert analysis["status"] == "analyzed_from_verified_abstract"
    assert len(analysis["objective_signals"]) >= 1
    assert len(analysis["finding_signals"]) >= 1


def test_auth_collections_saved_papers_and_reviews():
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "healthy"

        # Login with seeded researcher
        login_res = client.post("/api/v1/auth/login", json={"email": "researcher@lakshmibiosciences.com", "password": "lri2026!"})
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Create collection & save paper
        col_res = client.post("/api/v1/collections", json={"name": "Oncology CRISPR", "description": "Core papers"}, headers=headers)
        assert col_res.status_code == 201
        col_id = col_res.json()["id"]

        save_res = client.post(
            "/api/v1/saved-papers",
            json={"work_id": "W999999", "doi": "10.1000/test", "title": "CRISPR Test Paper", "publication_year": 2024, "collection_id": col_id},
            headers=headers,
        )
        assert save_res.status_code == 201

        saved_list = client.get(f"/api/v1/saved-papers?collection_id={col_id}", headers=headers)
        assert saved_list.status_code == 200
        assert len(saved_list.json()["results"]) >= 1

        # Create systematic review project
        proj_res = client.post(
            "/api/v1/reviews/projects",
            json={"title": "CRISPR Off-Target Review", "research_question": "What is the off-target rate of Cas9 in primary T-cells?"},
            headers=headers,
        )
        assert proj_res.status_code == 201
        pid = proj_res.json()["id"]

        proj_detail = client.get(f"/api/v1/reviews/projects/{pid}", headers=headers)
        assert proj_detail.status_code == 200
        assert proj_detail.json()["prisma"]["identified"] == 0


def test_live_openalex_discovery_analytics_and_ai():
    with TestClient(app) as client:
        # Live works search
        res = client.get("/api/v1/discovery/works?q=CRISPR&per_page=5")
        assert res.status_code == 200
        data = res.json()
        assert data["total"] > 0
        assert len(data["results"]) == 5
        first_id = data["results"][0]["id"]

        # Live work detail + citations
        detail = client.get(f"/api/v1/discovery/works/{first_id}")
        assert detail.status_code == 200
        assert detail.json()["work"]["id"] == first_id

        # Live entities search (authors)
        authors = client.get("/api/v1/discovery/entities/authors?q=Doudna&per_page=3")
        assert authors.status_code == 200
        assert len(authors.json()["results"]) >= 1

        # Live bibliometrics
        bib = client.get("/api/v1/analytics/bibliometrics?q=CRISPR&sample_size=15")
        assert bib.status_code == 200
        assert len(bib.json()["annual_trends"]) > 0
        assert len(bib.json()["limitations"]) >= 3

        # Live AI Q&A
        ai_res = client.post("/api/v1/ai/ask", json={"question": "What are recent CRISPR delivery trends since 2022?", "mode": "qa", "max_sources": 4})
        assert ai_res.status_code == 200
        ai_data = ai_res.json()
        assert len(ai_data["cited_works"]) >= 1
        assert "epistemic_notice" in ai_data

        # Live federated multi-provider search
        fed_res = client.get("/api/v1/discovery/federated?q=CRISPR&providers=openalex,europepmc,crossref&per_provider=3")
        assert fed_res.status_code == 200
        fed_data = fed_res.json()
        assert fed_data["deduplicated_count"] >= 1
        assert "openalex" in fed_data["provider_status"]

        # CSV & VOSviewer exports
        csv_res = client.get("/api/v1/discovery/works/export/csv?q=CRISPR&per_page=5")
        assert csv_res.status_code == 200
        assert "text_availability" in csv_res.text

        vos_res = client.get("/api/v1/analytics/export/vosviewer?q=CRISPR&per_page=10")
        assert vos_res.status_code == 200
        assert "Source title" in vos_res.text


def test_review_import_screening_and_exports():
    with TestClient(app) as client:
        login_res = client.post("/api/v1/auth/login", json={"email": "lead@lakshmibiosciences.com", "password": "lri2026!"})
        assert login_res.status_code == 200
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        proj_res = client.post(
            "/api/v1/reviews/projects",
            json={"title": "mRNA LNP Review", "research_question": "What LNP ionizable lipids improve mRNA stability?"},
            headers=headers,
        )
        assert proj_res.status_code == 201
        pid = proj_res.json()["id"]

        imp = client.post(
            f"/api/v1/reviews/projects/{pid}/import",
            json={"query": "lipid nanoparticle mRNA", "providers": ["openalex", "europepmc"], "per_provider": 3},
            headers=headers,
        )
        assert imp.status_code == 200
        assert imp.json()["imported_unique"] >= 1

        detail = client.get(f"/api/v1/reviews/projects/{pid}", headers=headers).json()
        first_rec_id = next(r["id"] for r in detail["records"] if not r["is_duplicate"])

        scr = client.post(
            f"/api/v1/reviews/records/{first_rec_id}/screen",
            json={"stage": "title_abstract", "decision": "include", "reason": "Relevant"},
            headers=headers,
        )
        assert scr.status_code == 200
        assert scr.json()["stage"] == "full_text"

        ris_res = client.get(f"/api/v1/reviews/projects/{pid}/export/ris", headers=headers)
        assert ris_res.status_code == 200
        assert "TY  - JOUR" in ris_res.text


def test_security_register_lockout_logout_and_forgot_password():
    import uuid
    with TestClient(app) as client:
        # 1. Weak password rejected
        weak = client.post(
            "/api/v1/auth/register",
            json={"email": "weak@lakshmibiosciences.com", "full_name": "Weak User", "password": "password"},
        )
        assert weak.status_code == 400

        # 2. Invalid email rejected
        bad_email = client.post(
            "/api/v1/auth/register",
            json={"email": "not-an-email", "full_name": "Bad Email", "password": "StrongPass1!"},
        )
        assert bad_email.status_code == 400

        # 3. Valid registration + logout token revocation
        email = f"sec_{uuid.uuid4().hex[:8]}@lakshmibiosciences.com"
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "full_name": "Security Tester", "password": "StrongPass1!"},
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
        # Revoked token must now be rejected with 401
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

        # 4. Forgot password -> reset password -> login with new password
        fg = client.post("/api/v1/auth/forgot-password", json={"email": email})
        assert fg.status_code == 200
        code = fg.json()["dev_reset_code"]
        assert code

        rst = client.post(
            "/api/v1/auth/reset-password",
            json={"email": email, "reset_code": code, "new_password": "NewStrongPass2@"},
        )
        assert rst.status_code == 200

        # Old password fails, new password succeeds
        assert client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass1!"}).status_code == 401
        assert client.post("/api/v1/auth/login", json={"email": email, "password": "NewStrongPass2@"}).status_code == 200

        # 5. Brute-force lockout after 5 failed attempts
        lock_email = f"lock_{uuid.uuid4().hex[:8]}@lakshmibiosciences.com"
        for _ in range(5):
            r = client.post("/api/v1/auth/login", json={"email": lock_email, "password": "WrongPass1!"})
            assert r.status_code == 401
        blocked = client.post("/api/v1/auth/login", json={"email": lock_email, "password": "WrongPass1!"})
        assert blocked.status_code == 429


