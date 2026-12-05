ONB = {"dob": "1999-05-20", "pan": "abcde1234f", "risk_pref": "MODERATE"}
P = "/api/v1/profile"


def test_profile_requires_login(client):
    assert client.get(P).status_code == 401


def test_new_profile_is_unverified(authed):
    c, h = authed
    p = c.get(P, headers=h).json()
    assert p["kyc_status"] == "PENDING" and p["onboarding_done"] is False and p["pan_masked"] is None


def test_onboarding_verifies_kyc_and_masks_pan(authed):
    c, h = authed
    r = c.post(f"{P}/onboarding", json=ONB, headers=h)
    assert r.status_code == 200
    p = r.json()
    assert p["kyc_status"] == "VERIFIED" and p["onboarding_done"] is True and p["kyc_verified_at"]
    assert p["pan_masked"] == "AB******4F"
    assert "ABCDE1234F" not in r.text and "abcde1234f" not in r.text      # full PAN is never returned or stored


def test_onboarding_rejects_bad_input(authed):
    c, h = authed
    assert c.post(f"{P}/onboarding", json={**ONB, "pan": "12345ABCDE"}, headers=h).status_code == 422
    assert c.post(f"{P}/onboarding", json={**ONB, "dob": "2015-01-01"}, headers=h).status_code == 422   # under 18
    assert c.post(f"{P}/onboarding", json={**ONB, "risk_pref": "YOLO"}, headers=h).status_code == 422
    assert c.post(f"{P}/onboarding", json={**ONB, "avatar_url": "javascript:alert(1)"}, headers=h).status_code == 422
    assert c.get(P, headers=h).json()["onboarding_done"] is False        # nothing was saved


def test_onboarding_only_once(authed):
    c, h = authed
    assert c.post(f"{P}/onboarding", json=ONB, headers=h).status_code == 200
    r = c.post(f"{P}/onboarding", json=ONB, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "ONBOARDING_DONE"


def test_update_profile(authed):
    c, h = authed
    r = c.put(P, json={"full_name": "  New Name ", "risk_pref": "AGGRESSIVE", "phone": "9876543210"}, headers=h)
    assert r.status_code == 200
    p = r.json()
    assert p["full_name"] == "New Name" and p["risk_pref"] == "AGGRESSIVE" and p["phone"] == "9876543210"
    assert c.put(P, json={"phone": "123"}, headers=h).status_code == 422


def test_phone_cannot_be_shared(authed):
    c, h = authed
    c.put(P, json={"phone": "9876543210"}, headers=h)
    r2 = c.post("/api/v1/auth/register", json={"full_name": "Other", "email": "o@example.com", "password": "secret123"}).json()
    h2 = {"Authorization": f"Bearer {r2['access_token']}"}
    r = c.put(P, json={"phone": "9876543210"}, headers=h2)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PHONE_TAKEN"
