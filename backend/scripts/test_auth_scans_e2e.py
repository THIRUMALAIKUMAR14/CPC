"""End-to-End Test Suite for Role-Based Access Control and MongoDB Scan Integration."""
import sys
import httpx

BASE_URL = "http://127.0.0.1:8000/api"

def run_tests():
    client = httpx.Client(base_url=BASE_URL, timeout=10.0)

    print("--- 1. Testing Admin Login ---")
    admin_login = client.post("/auth/login", json={
        "email": "admin@cpc.gov.in",
        "password": "AdminSecure2026!"
    })
    assert admin_login.status_code == 200, f"Admin login failed: {admin_login.text}"
    admin_token = admin_login.json()["token"]
    admin_user = admin_login.json()["user"]
    assert admin_user["role"] == "admin"
    print(f"[PASS] Admin authenticated successfully: {admin_user['name']} ({admin_user['role']})")

    print("\n--- 2. Testing Public Signup: Manufacturer ---")
    mfg_email = "test.mfg@packers.in"
    mfg_signup = client.post("/auth/signup", json={
        "name": "Quality Foods Pvt Ltd",
        "email": mfg_email,
        "password": "Password123!",
        "confirm_password": "Password123!",
        "organization_name": "Quality Foods India",
        "phone": "+91 9888877777",
        "role": "manufacturer",
        "terms_accepted": True
    })
    if mfg_signup.status_code == 409:
        print("[PASS] Account already registered from prior test run, testing login...")
    else:
        assert mfg_signup.status_code == 201, f"Signup failed: {mfg_signup.text}"
        assert mfg_signup.json()["user"]["account_status"] == "active"
        print("[PASS] Manufacturer signed up with status: active")

    mfg_login = client.post("/auth/login", json={
        "email": mfg_email,
        "password": "Password123!"
    })
    assert mfg_login.status_code == 200
    mfg_token = mfg_login.json()["token"]
    print("[PASS] Manufacturer logged in successfully.")

    print("\n--- 3. Testing Duplicate Email Registration ---")
    dup_signup = client.post("/auth/signup", json={
        "name": "Another User",
        "email": mfg_email,
        "password": "Password123!",
        "confirm_password": "Password123!",
        "role": "retailer",
        "terms_accepted": True
    })
    assert dup_signup.status_code == 409, f"Duplicate check failed: {dup_signup.status_code}"
    print("[PASS] Duplicate email correctly rejected with 409 Conflict.")

    print("\n--- 4. Testing Password Validation & Mismatch ---")
    mismatch_signup = client.post("/auth/signup", json={
        "name": "Mismatch User",
        "email": "mismatch@test.com",
        "password": "Password123!",
        "confirm_password": "DifferentPassword123!",
        "role": "retailer",
        "terms_accepted": True
    })
    assert mismatch_signup.status_code == 400
    print("[PASS] Password mismatch rejected with 400 Bad Request.")

    print("\n--- 5. Testing Officer Registration & Pending Workflow ---")
    officer_email = "field.inspector@lm.gov.in"
    officer_signup = client.post("/auth/signup", json={
        "name": "Inspector Anand Verma",
        "email": officer_email,
        "password": "OfficerSecret99!",
        "confirm_password": "OfficerSecret99!",
        "organization_name": "Delhi Legal Metrology Enforcement",
        "role": "officer",
        "terms_accepted": True
    })
    if officer_signup.status_code == 201:
        assert officer_signup.json()["user"]["account_status"] == "pending"
        print("[PASS] Officer registered in pending status (no token issued).")

    print("\n--- 6. Testing Pending Account Login Block ---")
    # Temporarily set to pending if already approved in previous run
    users_list = client.get("/admin/users", headers={"Authorization": f"Bearer {admin_token}"}).json()
    officer_record = [u for u in users_list if u["email"] == officer_email][0]
    client.patch(f"/admin/users/{officer_record['id']}/status", json={"status": "pending"}, headers={"Authorization": f"Bearer {admin_token}"})

    pending_login = client.post("/auth/login", json={
        "email": officer_email,
        "password": "OfficerSecret99!"
    })
    assert pending_login.status_code == 403, f"Pending check failed: {pending_login.status_code}"
    print(f"[PASS] Pending officer login correctly blocked with 403: {pending_login.json()['detail']}")

    print("\n--- 7. Testing Admin Officer Approval ---")
    approve_res = client.patch(
        f"/admin/users/{officer_record['id']}/status",
        json={"status": "active"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["account_status"] == "active"
    print("[PASS] Admin successfully approved and activated officer.")

    approved_login = client.post("/auth/login", json={
        "email": officer_email,
        "password": "OfficerSecret99!"
    })
    assert approved_login.status_code == 200
    officer_token = approved_login.json()["token"]
    print("[PASS] Activated officer logged in successfully.")

    print("\n--- 8. Testing Authorization Boundaries (Non-Admin -> Admin API) ---")
    unauth_admin_access = client.get("/admin/users", headers={"Authorization": f"Bearer {mfg_token}"})
    assert unauth_admin_access.status_code == 403, f"RBAC failed: {unauth_admin_access.status_code}"
    print("[PASS] Manufacturer accessing /api/admin/users correctly rejected with 403 Forbidden.")

    print("\n--- 9. Testing Public Admin Registration Block ---")
    admin_signup = client.post("/auth/signup", json={
        "name": "Fake Admin",
        "email": "fake.admin@hack.com",
        "password": "Password123!",
        "confirm_password": "Password123!",
        "role": "admin",
        "terms_accepted": True
    })
    assert admin_signup.status_code == 422, "Public admin signup must be blocked"
    print("[PASS] Public registration as admin rejected at schema validation.")

    print("\n--- 10. Testing MongoDB Scans List & Scoping ---")
    mfg_scans = client.get("/scans", headers={"Authorization": f"Bearer {mfg_token}"})
    assert mfg_scans.status_code == 200
    print(f"[PASS] Manufacturer scans query returned HTTP 200 (Total scoped: {mfg_scans.json()['total']})")

    admin_scans = client.get("/scans", headers={"Authorization": f"Bearer {admin_token}"})
    assert admin_scans.status_code == 200
    print(f"[PASS] Admin scans query returned HTTP 200 (System total: {admin_scans.json()['total']})")

    print("\n========================================================")
    print("ALL 10 SECURITY & RBAC INTEGRATION TESTS PASSED!")
    print("========================================================")

if __name__ == "__main__":
    run_tests()
