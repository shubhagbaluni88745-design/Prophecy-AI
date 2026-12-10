def _login(client, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_e2e_registration_login_and_rbac(client):
    # Register new viewer
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "newuser@example.in", "full_name": "New Reviewer", "password": "Password!2026"},
    )
    assert reg.status_code == 201
    viewer_token = reg.json()["access_token"]
    assert reg.json()["user"]["role"] == "viewer"
    assert "hashed_password" not in reg.text

    # Unauthenticated alert creation must fail with 401
    unauth = client.post(
        "/api/v1/alerts",
        json={"name": "Unauthorized Alert", "condition_metric": "qoq_change_pct", "condition_operator": ">", "threshold_value": 5.0},
    )
    assert unauth.status_code == 401

    # Viewer role attempting analyst/admin actions must fail with 403
    forbidden_alert = client.post(
        "/api/v1/alerts",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={"name": "Viewer Alert", "condition_metric": "qoq_change_pct", "condition_operator": ">", "threshold_value": 5.0},
    )
    assert forbidden_alert.status_code == 403

    forbidden_train = client.post(
        "/api/v1/system/train",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert forbidden_train.status_code == 403

    # Analyst can create alert
    analyst_token = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    created = client.post(
        "/api/v1/alerts",
        headers={"Authorization": f"Bearer {analyst_token}"},
        json={"name": "E2E Dwarka Surge", "condition_metric": "qoq_change_pct", "condition_operator": ">", "threshold_value": 6.5},
    )
    assert created.status_code == 201
    assert created.json()["name"] == "E2E Dwarka Surge"

    # Admin can inspect audit logs
    admin_token = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    audits = client.get("/api/v1/system/audit-logs", headers={"Authorization": f"Bearer {admin_token}"})
    assert audits.status_code == 200
    assert len(audits.json()["items"]) >= 1


def test_security_invalid_inputs_and_no_secret_exposure(client):
    geo = client.get("/api/v1/market/states").json()
    loc_id = geo["localities"][0]["id"]

    # Carpet area > built-up area rejected
    bad_area = client.post(
        "/api/v1/property/valuation",
        json={
            "locality_id": loc_id,
            "built_up_area_sqft": 1000,
            "carpet_area_sqft": 1500,
            "bedrooms": 2,
            "bathrooms": 2,
        },
    )
    assert bad_area.status_code == 422

    # Invalid forecast horizon rejected
    bad_horizon = client.get("/api/v1/market/forecast?horizon_months=99")
    assert bad_horizon.status_code == 422

    # XSS sanitized in alert name
    analyst_token = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    xss = client.post(
        "/api/v1/alerts",
        headers={"Authorization": f"Bearer {analyst_token}"},
        json={"name": "<script>alert('xss')</script>Test", "condition_metric": "qoq_change_pct", "condition_operator": ">", "threshold_value": 5.0},
    )
    assert xss.status_code == 201
    assert "<script>" not in xss.json()["name"]
