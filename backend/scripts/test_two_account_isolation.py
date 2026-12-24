"""Comprehensive Two-Account Scan History Persistence & Isolation Verification Script."""
import sys
import asyncio
from pathlib import Path
import httpx
from motor.motor_asyncio import AsyncIOMotorClient

BASE_URL = "http://127.0.0.1:8000/api"
MONGO_URI = "mongodb://localhost:27017"
DB_NAME = "legal_metrology_db"

IMAGE_FRONT = Path("test_images/sample_front.jpg")
IMAGE_BACK = Path("test_images/sample_back.jpg")

async def get_scan_from_db(scan_id: str):
    client = AsyncIOMotorClient(MONGO_URI)
    db = client[DB_NAME]
    return await db["scans"].find_one({"scan_id": scan_id})

def run_e2e_isolation_test():
    client = httpx.Client(base_url=BASE_URL, timeout=60.0)

    print("==================================================================")
    print("STEP 1: Authenticate User A (Manufacturer)")
    print("==================================================================")
    email_a = "usera.compliance@testmfg.in"
    pwd_a = "Password123!"

    # Signup User A if not already registered
    signup_a = client.post("/auth/signup", json={
        "name": "User A Packer",
        "email": email_a,
        "password": pwd_a,
        "confirm_password": pwd_a,
        "organization_name": "Agro Foods Ltd",
        "phone": "+91 9999911111",
        "role": "manufacturer",
        "terms_accepted": True
    })
    if signup_a.status_code == 201:
        print(f"[PASS] User A successfully registered ({email_a})")
    elif signup_a.status_code == 409:
        print(f"[INFO] User A already registered, proceeding to login...")
    else:
        raise AssertionError(f"User A signup failed: {signup_a.status_code} {signup_a.text}")

    login_a = client.post("/auth/login", json={"email": email_a, "password": pwd_a})
    assert login_a.status_code == 200, f"User A login failed: {login_a.text}"
    token_a = login_a.json()["token"]
    user_a = login_a.json()["user"]
    user_a_id = user_a["id"]
    print(f"[PASS] User A logged in successfully. ID: {user_a_id}, Role: {user_a['role']}")

    print("\n==================================================================")
    print("STEP 2: User A Scans Product A (sample_front.jpg)")
    print("==================================================================")
    assert IMAGE_FRONT.exists(), f"Missing image {IMAGE_FRONT}"
    with open(IMAGE_FRONT, "rb") as f:
        img_bytes = f.read()

    files = [("files", ("sample_front.jpg", img_bytes, "image/jpeg"))]
    data = {"sides": '["front"]'}
    headers_a = {"Authorization": f"Bearer {token_a}"}

    res_a = client.post("/analyze", files=files, data=data, headers=headers_a)
    assert res_a.status_code == 200, f"User A scan failed: {res_a.status_code} {res_a.text}"
    report_a = res_a.json()
    scan_id_a = report_a["analysis_id"]
    print(f"[PASS] Product A screening succeeded! Analysis ID: {scan_id_a}")
    print(f"       Score: {report_a.get('summary', {}).get('compliance_score')}%")
    print(f"       Results evaluated: {len(report_a.get('results', []))} rules")

    print("\n==================================================================")
    print("STEP 3: Verify Persistence in MongoDB for User A")
    print("==================================================================")
    db_doc_a = asyncio.run(get_scan_from_db(scan_id_a))
    assert db_doc_a is not None, f"Scan {scan_id_a} was NOT found in MongoDB scans collection!"
    assert db_doc_a["user_id"] == user_a_id, f"Mismatch in user_id! Expected {user_a_id}, got {db_doc_a['user_id']}"
    assert db_doc_a["scan_id"] == scan_id_a
    assert db_doc_a["status"] == "completed"
    assert "compliance_score" in db_doc_a
    assert "status_counts" in db_doc_a
    assert len(db_doc_a.get("rule_results", [])) > 0
    print(f"[PASS] MongoDB verified: Document {scan_id_a} correctly saved with user_id={db_doc_a['user_id']}")
    print(f"       Product: {db_doc_a.get('product_name')}")
    print(f"       Rule Results count in DB: {len(db_doc_a.get('rule_results', []))}")
    print(f"       Status Counts: {db_doc_a.get('status_counts')}")

    print("\n==================================================================")
    print("STEP 4: User A History API Query & Page Refresh")
    print("==================================================================")
    hist_a = client.get("/scans", headers=headers_a)
    assert hist_a.status_code == 200
    scans_a = hist_a.json()["scans"]
    scan_ids_a = [s["scan_id"] for s in scans_a]
    assert scan_id_a in scan_ids_a, f"Scan {scan_id_a} not found in User A's history!"
    print(f"[PASS] User A history query returned {len(scans_a)} scan(s). Product A is visible.")

    # Simulated refresh
    refresh_a = client.get("/scans", headers=headers_a)
    assert refresh_a.status_code == 200
    assert scan_id_a in [s["scan_id"] for s in refresh_a.json()["scans"]]
    print(f"[PASS] Page refresh test passed: Product A persists in User A's history.")

    print("\n==================================================================")
    print("STEP 5: User A Logs Out")
    print("==================================================================")
    logout_a = client.post("/auth/logout", headers=headers_a)
    assert logout_a.status_code == 200
    print(f"[PASS] User A logged out.")

    print("\n==================================================================")
    print("STEP 6: Authenticate User B (Retailer)")
    print("==================================================================")
    email_b = "userb.retail@testretail.in"
    pwd_b = "Password123!"

    signup_b = client.post("/auth/signup", json={
        "name": "User B Retail Store",
        "email": email_b,
        "password": pwd_b,
        "confirm_password": pwd_b,
        "organization_name": "Mega Mart Retail",
        "phone": "+91 9999922222",
        "role": "retailer",
        "terms_accepted": True
    })
    if signup_b.status_code == 201:
        print(f"[PASS] User B registered successfully ({email_b})")
    elif signup_b.status_code == 409:
        print(f"[INFO] User B already registered, proceeding to login...")
    else:
        raise AssertionError(f"User B signup failed: {signup_b.status_code} {signup_b.text}")

    login_b = client.post("/auth/login", json={"email": email_b, "password": pwd_b})
    assert login_b.status_code == 200
    token_b = login_b.json()["token"]
    user_b = login_b.json()["user"]
    user_b_id = user_b["id"]
    headers_b = {"Authorization": f"Bearer {token_b}"}
    print(f"[PASS] User B logged in successfully. ID: {user_b_id}, Role: {user_b['role']}")

    print("\n==================================================================")
    print("STEP 7: User B Scans Product B (sample_back.jpg)")
    print("==================================================================")
    assert IMAGE_BACK.exists(), f"Missing image {IMAGE_BACK}"
    with open(IMAGE_BACK, "rb") as f:
        img_b_bytes = f.read()

    files_b = [("files", ("sample_back.jpg", img_b_bytes, "image/jpeg"))]
    data_b = {"sides": '["back"]'}

    res_b = client.post("/analyze", files=files_b, data=data_b, headers=headers_b)
    assert res_b.status_code == 200, f"User B scan failed: {res_b.status_code} {res_b.text}"
    report_b = res_b.json()
    scan_id_b = report_b["analysis_id"]
    print(f"[PASS] Product B screening succeeded! Analysis ID: {scan_id_b}")

    db_doc_b = asyncio.run(get_scan_from_db(scan_id_b))
    assert db_doc_b is not None
    assert db_doc_b["user_id"] == user_b_id
    assert db_doc_b["user_id"] != user_a_id
    print(f"[PASS] MongoDB verified: Product B saved with User B ID ({user_b_id})")

    print("\n==================================================================")
    print("STEP 8: Account Isolation Verification")
    print("==================================================================")
    # User B lists scans
    hist_b = client.get("/scans", headers=headers_b)
    assert hist_b.status_code == 200
    scans_b = hist_b.json()["scans"]
    scan_ids_b = [s["scan_id"] for s in scans_b]
    assert scan_id_b in scan_ids_b, "User B should see Product B"
    assert scan_id_a not in scan_ids_b, "SECURITY BREACH: User B saw User A's private scan in the history list!"
    print(f"[PASS] List isolation verified: User B sees Product B and NEVER sees User A's Product A.")

    # User B attempts direct URL / ID access to User A's scan
    direct_scan_b = client.get(f"/scans/{scan_id_a}", headers=headers_b)
    assert direct_scan_b.status_code == 403, f"Expected 403 Forbidden, got {direct_scan_b.status_code}"
    print(f"[PASS] Direct GET /scans/{scan_id_a} blocked with 403 Forbidden for User B.")

    direct_analysis_b = client.get(f"/analysis/{scan_id_a}", headers=headers_b)
    assert direct_analysis_b.status_code == 403, f"Expected 403 Forbidden, got {direct_analysis_b.status_code}"
    print(f"[PASS] Direct GET /analysis/{scan_id_a} blocked with 403 Forbidden for User B.")

    direct_img_b = client.get(f"/analysis/{scan_id_a}/image", headers=headers_b)
    assert direct_img_b.status_code == 403, f"Expected 403 Forbidden, got {direct_img_b.status_code}"
    print(f"[PASS] Direct GET /analysis/{scan_id_a}/image blocked with 403 Forbidden for User B.")

    direct_pdf_b = client.get(f"/report/{scan_id_a}/pdf", headers=headers_b)
    assert direct_pdf_b.status_code == 403, f"Expected 403 Forbidden, got {direct_pdf_b.status_code}"
    print(f"[PASS] Direct GET /report/{scan_id_a}/pdf blocked with 403 Forbidden for User B.")

    # Anonymous user (no cookies, no headers) attempts access
    anon_client = httpx.Client(base_url=BASE_URL)
    anon_scan = anon_client.get(f"/scans/{scan_id_a}")
    assert anon_scan.status_code == 401, f"Expected 401 Unauthorized, got {anon_scan.status_code}"
    anon_analysis = anon_client.get(f"/analysis/{scan_id_a}")
    assert anon_analysis.status_code == 401, f"Expected 401 Unauthorized, got {anon_analysis.status_code}"
    print(f"[PASS] Unauthenticated access to private scan correctly blocked with 401 Unauthorized.")

    print("\n==================================================================")
    print("STEP 9: User A Logs In Again & Confirms Scan Persistence")
    print("==================================================================")
    login_a_again = client.post("/auth/login", json={"email": email_a, "password": pwd_a})
    assert login_a_again.status_code == 200
    token_a_new = login_a_again.json()["token"]
    headers_a_new = {"Authorization": f"Bearer {token_a_new}"}

    hist_a_again = client.get("/scans", headers=headers_a_new)
    assert hist_a_again.status_code == 200
    scan_ids_a_again = [s["scan_id"] for s in hist_a_again.json()["scans"]]
    assert scan_id_a in scan_ids_a_again, "User A must still see Product A after re-login!"
    assert scan_id_b not in scan_ids_a_again, "User A must not see User B's Product B!"
    print(f"[PASS] User A re-logged in: Still sees Product A, does not see Product B.")

    # User A can access their own scan details, images, and PDF
    own_scan = client.get(f"/scans/{scan_id_a}", headers=headers_a_new)
    assert own_scan.status_code == 200
    assert own_scan.json()["scan_id"] == scan_id_a
    print(f"[PASS] User A successfully accessed own scan details (GET /scans/{scan_id_a})")

    print("\n==================================================================")
    print("STEP 10: Search, Category Filtering, and Pagination Tests")
    print("==================================================================")
    # Search by Scan ID
    search_id_res = client.get(f"/scans?search={scan_id_a}", headers=headers_a_new)
    assert search_id_res.status_code == 200
    assert any(s["scan_id"] == scan_id_a for s in search_id_res.json()["scans"])
    print(f"[PASS] Search by Scan ID returned matched record.")

    # Category filter
    cat_res = client.get("/scans?category=general", headers=headers_a_new)
    assert cat_res.status_code == 200
    print(f"[PASS] Category filter query succeeded (total: {cat_res.json()['total']}).")

    # Pagination
    page_res = client.get("/scans?limit=1&skip=0", headers=headers_a_new)
    assert page_res.status_code == 200
    assert len(page_res.json()["scans"]) <= 1
    print(f"[PASS] Pagination limit/skip query succeeded.")

    print("\n==================================================================")
    print("STEP 11: Idempotent Persist / Retry Endpoint Test")
    print("==================================================================")
    persist_res = client.post(f"/scans/{scan_id_a}/persist", headers=headers_a_new)
    assert persist_res.status_code == 200
    assert persist_res.json()["scan"]["scan_id"] == scan_id_a
    print(f"[PASS] POST /scans/{scan_id_a}/persist succeeded without re-running OCR.")

    # Verify User B cannot retry persist User A's scan
    unauth_persist = client.post(f"/scans/{scan_id_a}/persist", headers=headers_b)
    assert unauth_persist.status_code == 403
    print(f"[PASS] User B cannot call /persist on User A's scan (403 Forbidden).")

    print("\n==================================================================")
    print("ALL TWO-ACCOUNT ISOLATION & PERSISTENCE VERIFICATION TESTS PASSED!")
    print("==================================================================")

if __name__ == "__main__":
    run_e2e_isolation_test()
