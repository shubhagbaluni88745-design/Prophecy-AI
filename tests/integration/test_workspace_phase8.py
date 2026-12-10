"""Integration tests for Phase 8 — Product Experience, Personalization, Watchlists, Saved Searches & Report History."""

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def _find_city(client: TestClient, name: str) -> dict:
    cities = client.get("/api/v1/market/cities").json()["items"]
    return next(c for c in cities if c["name"] == name)


def test_phase8_preferences_watchlist_searches_and_user_isolation(client: TestClient):
    noida = _find_city(client, "Noida")
    gurugram = _find_city(client, "Gurugram")
    noida_locs = client.get(f"/api/v1/localities?city_id={noida['id']}").json()["items"]
    sec_loc = noida_locs[0]

    # 1. Anonymous users blocked from personal workspace mutations/reads
    assert client.get("/api/v1/workspace/preferences").status_code == 401
    assert client.get("/api/v1/workspace/watchlist").status_code == 401
    assert client.get("/api/v1/workspace/searches").status_code == 401

    analyst_token = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    admin_token = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    h_analyst = {"Authorization": f"Bearer {analyst_token}"}
    h_admin = {"Authorization": f"Bearer {admin_token}"}

    # 2. Validation blocks mismatched city + locality
    bad_pref = client.put(
        "/api/v1/workspace/preferences",
        headers=h_analyst,
        json={"default_city_id": gurugram["id"], "default_locality_id": sec_loc["id"]},
    )
    assert bad_pref.status_code == 422

    # 3. Valid preferences saved and scoped cleanly per user
    ok_pref = client.put(
        "/api/v1/workspace/preferences",
        headers=h_analyst,
        json={
            "default_city_id": noida["id"],
            "default_locality_id": sec_loc["id"],
            "preferred_property_category": "apartment",
            "preferred_property_segment": "residential",
            "preferred_theme": "slate",
            "compact_density": True,
            "notify_price_alerts": True,
            "notify_drift_alerts": False,
            "dashboard_widgets": {"watchlist": True, "scenarios": True},
        },
    )
    assert ok_pref.status_code == 200
    assert ok_pref.json()["preferred_theme"] == "slate"
    assert ok_pref.json()["compact_density"] is True

    # Admin preferences remain isolated from Analyst
    admin_pref = client.get("/api/v1/workspace/preferences", headers=h_admin).json()
    assert admin_pref["preferred_theme"] == "navy"
    assert admin_pref["compact_density"] is False

    # 4. Watchlist add, deduplication, enrichment, cross-user 403, delete
    wl1 = client.post(
        "/api/v1/workspace/watchlist",
        headers=h_analyst,
        json={"locality_id": sec_loc["id"], "notes": "Expressway benchmark"},
    )
    assert wl1.status_code == 201
    wl_id = wl1.json()["id"]

    wl_dupe = client.post(
        "/api/v1/workspace/watchlist",
        headers=h_analyst,
        json={"locality_id": sec_loc["id"], "notes": "Updated note"},
    )
    assert wl_dupe.json()["already_saved"] is True

    wl_list = client.get("/api/v1/workspace/watchlist", headers=h_analyst).json()["items"]
    assert any(item["locality_id"] == sec_loc["id"] for item in wl_list)

    assert client.delete(f"/api/v1/workspace/watchlist/{wl_id}", headers=h_admin).status_code == 403

    # 5. Saved searches CRUD + cross-user 403 isolation
    ss = client.post(
        "/api/v1/workspace/searches",
        headers=h_analyst,
        json={
            "name": "Noida Res Apartments",
            "target_module": "explorer",
            "city_id": noida["id"],
            "locality_id": sec_loc["id"],
            "property_category": "apartment",
            "property_segment": "residential",
        },
    )
    assert ss.status_code == 201
    sid = ss.json()["id"]

    assert client.patch(f"/api/v1/workspace/searches/{sid}", headers=h_admin, json={"name": "Hijack"}).status_code == 403
    assert client.delete(f"/api/v1/workspace/searches/{sid}", headers=h_admin).status_code == 403

    upd = client.patch(f"/api/v1/workspace/searches/{sid}", headers=h_analyst, json={"name": "Noida Sector Search"})
    assert upd.status_code == 200
    assert upd.json()["name"] == "Noida Sector Search"

    assert client.delete(f"/api/v1/workspace/searches/{sid}", headers=h_analyst).status_code == 200
    assert client.delete(f"/api/v1/workspace/watchlist/{wl_id}", headers=h_analyst).status_code == 200


def test_phase8_report_history_pdf_reexport_alerts_and_overview_context(client: TestClient):
    noida = _find_city(client, "Noida")
    analyst_token = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    admin_token = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    h_analyst = {"Authorization": f"Bearer {analyst_token}"}
    h_admin = {"Authorization": f"Bearer {admin_token}"}

    # Generate report -> automatically stored in GeneratedReportRecord library
    gen = client.post(
        "/api/v1/agent/reports/generate",
        headers=h_analyst,
        json={"report_type": "city_market", "city_id": noida["id"], "horizon_months": 12},
    )
    assert gen.status_code == 200
    record_id = gen.json().get("saved_record_id")
    assert record_id is not None

    rep_list = client.get("/api/v1/workspace/reports", headers=h_analyst).json()["items"]
    assert any(r["id"] == record_id for r in rep_list)

    # Admin blocked from Analyst's report record (403)
    assert client.get(f"/api/v1/workspace/reports/{record_id}", headers=h_admin).status_code == 403
    assert client.post(f"/api/v1/workspace/reports/{record_id}/export-pdf", headers=h_admin).status_code == 403
    assert client.delete(f"/api/v1/workspace/reports/{record_id}", headers=h_admin).status_code == 403

    # Analyst can re-fetch JSON and re-export PDF without re-running report generation
    pdf_resp = client.post(f"/api/v1/workspace/reports/{record_id}/export-pdf", headers=h_analyst)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    # Overview context: unauthenticated vs authenticated separation
    anon_ctx = client.get("/api/v1/workspace/overview-context").json()
    assert anon_ctx["authenticated"] is False
    assert anon_ctx["recent_reports"] == []

    auth_ctx = client.get("/api/v1/workspace/overview-context", headers=h_analyst).json()
    assert auth_ctx["authenticated"] is True
    assert any(r["id"] == record_id for r in auth_ctx["recent_reports"])

    # Clean up generated report
    assert client.delete(f"/api/v1/workspace/reports/{record_id}", headers=h_analyst).status_code == 200

    # Alerts deep-link metadata + mark-all-read
    alerts_payload = client.get("/api/v1/alerts").json()
    for notif in alerts_payload["notifications"]:
        assert "target_module" in notif
        assert "is_demonstration" in notif

    read_all = client.patch("/api/v1/alerts/notifications/read-all", headers=h_analyst)
    assert read_all.status_code == 200
