from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from fastapi.testclient import TestClient
from tests.conftest import login


def patient_payload(name: str, mobile: str) -> dict[str, object]:
    return {"full_name": name, "mobile": mobile, "age_years": 34, "gender": "prefer_not_to_say", "city": "Pune", "state": "Maharashtra"}


def create_patient(client: TestClient, headers: dict[str, str], name: str, mobile: str) -> dict[str, object]:
    response = client.post("/api/patients", headers=headers, json=patient_payload(name, mobile))
    assert response.status_code == 201, response.text
    return response.json()


def test_authentication_and_role_permissions(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    bad = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "wrong-password"})
    assert bad.status_code == 401
    receptionist_headers = login(client, "front@example.com", "test-front-password-123")
    forbidden = client.post("/api/setup/departments", headers=receptionist_headers, json={"name": "Surgery", "code": "SUR"})
    assert forbidden.status_code == 403
    allowed = client.get("/api/auth/me", headers=receptionist_headers)
    assert allowed.status_code == 200
    assert allowed.json()["role"] == "receptionist"


def test_patient_creation_duplicate_warning_and_tenant_boundary(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    headers = login(client)
    first = create_patient(client, headers, "Anita Example", "+91 9999990001")
    duplicate = client.post("/api/patients", headers=headers, json=patient_payload("Anita Other", "+91 9999990001"))
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "duplicate_warning"
    second_payload = patient_payload("Anita Other", "+91 9999990001")
    second_payload["allow_duplicate_phone"] = True
    second = client.post("/api/patients", headers=headers, json=second_payload)
    assert second.status_code == 201
    assert first["id"] != second.json()["id"]
    assert first["uhid"] != second.json()["uhid"]

    cross_tenant = client.get(f"/api/patients/{app_client['other_patient_id']}", headers=headers)
    assert cross_tenant.status_code == 404


def test_opd_tokens_are_scoped_to_hospital_department_and_day(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    headers = login(client)
    p1 = create_patient(client, headers, "Queue One", "9999990011")
    p2 = create_patient(client, headers, "Queue Two", "9999990012")
    payload = {"department_id": app_client["department_id"], "service_date": date.today().isoformat(), "visit_type": "walk_in"}
    first = client.post("/api/opd/appointments", headers=headers, json={**payload, "patient_id": p1["id"]})
    second = client.post("/api/opd/appointments", headers=headers, json={**payload, "patient_id": p2["id"]})
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert [first.json()["token_number"], second.json()["token_number"]] == [1, 2]
    queue = client.get("/api/opd/queue", headers=headers, params={"service_date": date.today().isoformat()})
    assert len(queue.json()) == 2


def test_ipd_allocation_prevents_double_booking_and_preserves_transfer(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    headers = login(client)
    patient_one = create_patient(client, headers, "IPD One", "9999990021")
    patient_two = create_patient(client, headers, "IPD Two", "9999990022")
    ward = client.post("/api/ipd/wards", headers=headers, json={"name": "General Ward", "ward_type": "General Ward", "bed_daily_charge_paise": 100000})
    assert ward.status_code == 201, ward.text
    bed = client.post("/api/ipd/beds", headers=headers, json={"ward_id": ward.json()["id"], "bed_number": "G-01", "bed_daily_charge_paise": 100000})
    assert bed.status_code == 201, bed.text
    payload = {"department_id": app_client["department_id"], "bed_id": bed.json()["id"], "admission_reason": "Supervised test record"}
    admitted = client.post("/api/ipd/admissions", headers=headers, json={**payload, "patient_id": patient_one["id"]})
    assert admitted.status_code == 201, admitted.text
    assert admitted.json()["bed_id"] == bed.json()["id"]
    second_bed = client.post("/api/ipd/beds", headers=headers, json={"ward_id": ward.json()["id"], "bed_number": "G-02", "bed_daily_charge_paise": 100000})
    assert second_bed.status_code == 201, second_bed.text
    transferred = client.post(f"/api/ipd/admissions/{admitted.json()['id']}/transfer", headers=headers, json={"new_bed_id": second_bed.json()["id"], "reason": "Test transfer"})
    assert transferred.status_code == 200, transferred.text
    assert transferred.json()["bed_id"] == second_bed.json()["id"]
    beds_after_transfer = {item["bed_number"]: item["status"] for item in client.get("/api/ipd/beds", headers=headers).json()}
    assert beds_after_transfer == {"G-01": "cleaning", "G-02": "occupied"}
    duplicate_payload = {**payload, "bed_id": second_bed.json()["id"], "patient_id": patient_two["id"]}
    duplicate = client.post("/api/ipd/admissions", headers=headers, json=duplicate_payload)
    assert duplicate.status_code == 409
    released = client.post(f"/api/ipd/admissions/{admitted.json()['id']}/release-bed", headers=headers, json={"reason": "Test bed cleaning"})
    assert released.status_code == 200, released.text
    assert released.json()["bed_id"] is None
    beds = client.get("/api/ipd/beds", headers=headers).json()
    assert {item["bed_number"]: item["status"] for item in beds} == {"G-01": "cleaning", "G-02": "cleaning"}
    for item in beds:
        ready = client.patch(f"/api/ipd/beds/{item['id']}/status", headers=headers, json={"status": "available"})
        assert ready.status_code == 200, ready.text


def test_concurrent_admission_has_exactly_one_winner(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    headers = login(client)
    patients = [create_patient(client, headers, f"Concurrent Patient {n}", f"999999003{n}") for n in (1, 2)]
    ward = client.post("/api/ipd/wards", headers=headers, json={"name": "ICU", "ward_type": "ICU", "bed_daily_charge_paise": 0}).json()
    bed = client.post("/api/ipd/beds", headers=headers, json={"ward_id": ward["id"], "bed_number": "ICU-01", "bed_daily_charge_paise": 0}).json()
    payloads = [{"patient_id": patient["id"], "department_id": app_client["department_id"], "bed_id": bed["id"]} for patient in patients]

    def allocate(payload: dict[str, object]) -> int:
        return client.post("/api/ipd/admissions", headers=headers, json=payload).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(allocate, payloads))
    assert sorted(statuses) == [201, 409]


def test_concurrent_opd_registration_assigns_unique_tokens(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    headers = login(client)
    patients = [create_patient(client, headers, f"Token Patient {n}", f"999999005{n}") for n in (1, 2)]
    payloads = [
        {"patient_id": patient["id"], "department_id": app_client["department_id"], "service_date": date.today().isoformat(), "visit_type": "walk_in"}
        for patient in patients
    ]

    def register(payload: dict[str, object]) -> tuple[int, dict[str, object]]:
        response = client.post("/api/opd/appointments", headers=headers, json=payload)
        return response.status_code, response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(register, payloads))
    assert [status for status, _ in responses] == [201, 201]
    assert sorted(body["token_number"] for _, body in responses) == [1, 2]


def test_dashboard_uses_hospital_records_and_date_filter(app_client: dict[str, object], tmp_path) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    headers = login(client)
    create_patient(client, headers, "Dashboard Patient", "9999990041")
    summary = client.get("/api/dashboard/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total_patients"] == 1
    assert summary.json()["opd_today"] == 0
    trends = client.get("/api/dashboard/trends?days=7", headers=headers)
    assert trends.status_code == 200
    assert len(trends.json()) == 7
    assert all(isinstance(point["opd"], int) for point in trends.json())


def test_emergency_triage_is_staff_entered_and_linked_to_hospital(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    receptionist_headers = login(client, "front@example.com", "test-front-password-123")
    created = client.post("/api/emergency/cases", headers=receptionist_headers, json={"patient_name_reported": "Walk-in Emergency", "mobile_reported": "9999990061", "chief_complaint": "Patient reports a fall."})
    assert created.status_code == 201, created.text
    case = created.json()
    assert case["triage_category"] == "unassigned"
    assert case["status"] == "active"
    assert case["patient_id"] is None
    denied = client.patch(f"/api/emergency/cases/{case['id']}", headers=receptionist_headers, json={"triage_category": "red"})
    assert denied.status_code == 403
    nurse_headers = login(client, "nurse@example.com", "test-nurse-password-123")
    triaged = client.patch(f"/api/emergency/cases/{case['id']}", headers=nurse_headers, json={"triage_category": "yellow", "emergency_notes": "Assigned for clinical assessment."})
    assert triaged.status_code == 200, triaged.text
    assert triaged.json()["triage_category"] == "yellow"
    other_tenant = client.get("/api/emergency/cases?status=active", headers=login(client, "front@example.com", "test-front-password-123"))
    assert other_tenant.status_code == 200
    assert all(item["hospital_id"] == app_client["hospital_id"] for item in other_tenant.json())


def test_nursing_observations_tasks_and_medication_require_confirmation(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    admin_headers = login(client)
    nurse_headers = login(client, "nurse@example.com", "test-nurse-password-123")
    patient = create_patient(client, admin_headers, "Nursing Patient", "9999990071")
    vital = client.post("/api/nursing/vitals", headers=nurse_headers, json={"patient_id": patient["id"], "systolic_mmhg": 118, "diastolic_mmhg": 76, "pulse_bpm": 72, "temperature_c": "36.70", "oxygen_saturation": 98})
    assert vital.status_code == 201, vital.text
    assert vital.json()["recorded_by"] == app_client["nurse_id"]
    assert vital.json()["recorded_at"]
    invalid = client.post("/api/nursing/vitals", headers=nurse_headers, json={"patient_id": patient["id"], "systolic_mmhg": 20, "diastolic_mmhg": 120})
    assert invalid.status_code == 422
    note = client.post("/api/nursing/notes", headers=nurse_headers, json={"patient_id": patient["id"], "shift": "day", "note": "Patient comfortable; observations recorded."})
    assert note.status_code == 201, note.text
    task = client.post("/api/nursing/tasks", headers=nurse_headers, json={"patient_id": patient["id"], "title": "Recheck observations", "notes": "Repeat vitals after clinician review."})
    assert task.status_code == 201, task.text
    completed = client.patch(f"/api/nursing/tasks/{task.json()['id']}", headers=nurse_headers, json={"status": "completed"})
    assert completed.status_code == 200, completed.text
    assert completed.json()["completed_by"] == app_client["nurse_id"]
    unconfirmed = client.post("/api/nursing/medication-administrations", headers=nurse_headers, json={"patient_id": patient["id"], "medication_label": "Fictional test medication", "dose_text": "as charted", "status": "administered"})
    assert unconfirmed.status_code == 400
    confirmed = client.post("/api/nursing/medication-administrations", headers=nurse_headers, json={"patient_id": patient["id"], "medication_label": "Fictional test medication", "dose_text": "as charted", "status": "withheld", "reason": "Synthetic test only", "confirmed": True})
    assert confirmed.status_code == 201, confirmed.text
    assert confirmed.json()["confirmed_by"] == app_client["nurse_id"]
    assert confirmed.json()["status"] == "withheld"


def test_pharmacy_fefo_dispensing_is_atomic_and_auditable(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    admin = login(client)
    pharmacist = login(client, "pharmacist@example.com", "test-pharmacy-password-123")
    doctor = login(client, "doctor@example.com", "test-doctor-password-123")
    patient = create_patient(client, admin, "Pharmacy Patient", "9999990081")
    medicine = client.post("/api/pharmacy/medicines", headers=admin, json={"name": "Synthetic tablet", "strength": "250 mg", "unit_price_paise": 1400, "reorder_level": 2})
    assert medicine.status_code == 201, medicine.text
    cross_tenant_rx = client.post("/api/pharmacy/prescriptions", headers=doctor, json={"patient_id": app_client["other_patient_id"], "doctor_attested": True, "lines": [{"medicine_id": medicine.json()["id"], "dose": "1 tablet", "frequency": "as directed", "duration_days": 1, "quantity": 1}]})
    assert cross_tenant_rx.status_code == 404
    first_batch = client.post("/api/pharmacy/batches", headers=admin, json={"medicine_id": medicine.json()["id"], "batch_number": "FEFO-01", "expiry_date": (date.today() + timedelta(days=30)).isoformat(), "quantity_received": 2, "purchase_price_paise": 500, "sale_price_paise": 1200})
    second_batch = client.post("/api/pharmacy/batches", headers=admin, json={"medicine_id": medicine.json()["id"], "batch_number": "FEFO-02", "expiry_date": (date.today() + timedelta(days=90)).isoformat(), "quantity_received": 3, "purchase_price_paise": 600, "sale_price_paise": 1500})
    assert first_batch.status_code == second_batch.status_code == 201
    rx_payload = {"patient_id": patient["id"], "doctor_attested": True, "lines": [{"medicine_id": medicine.json()["id"], "dose": "1 tablet", "frequency": "as clinically directed", "duration_days": 2, "quantity": 4}]}
    not_attested = client.post("/api/pharmacy/prescriptions", headers=doctor, json={**rx_payload, "doctor_attested": False})
    assert not_attested.status_code == 400
    rx = client.post("/api/pharmacy/prescriptions", headers=doctor, json=rx_payload)
    assert rx.status_code == 201, rx.text
    no_confirmation = client.post(f"/api/pharmacy/prescriptions/{rx.json()['id']}/dispense", headers=pharmacist, json={"pharmacist_confirmed": False})
    assert no_confirmation.status_code == 400
    dispensed = client.post(f"/api/pharmacy/prescriptions/{rx.json()['id']}/dispense", headers=pharmacist, json={"pharmacist_confirmed": True})
    assert dispensed.status_code == 200, dispensed.text
    assert dispensed.json()["total_paise"] == (2 * 1200 + 2 * 1500)
    stock = client.get("/api/pharmacy/inventory", headers=pharmacist).json()[0]
    assert stock["quantity_on_hand"] == 1
    assert {batch["batch_number"]: batch["quantity_on_hand"] for batch in stock["batches"]} == {"FEFO-01": 0, "FEFO-02": 1}
    low_stock_rx = client.post("/api/pharmacy/prescriptions", headers=doctor, json={"patient_id": patient["id"], "doctor_attested": True, "lines": [{"medicine_id": medicine.json()["id"], "dose": "1 tablet", "frequency": "as directed", "duration_days": 5, "quantity": 5}]})
    rejected = client.post(f"/api/pharmacy/prescriptions/{low_stock_rx.json()['id']}/dispense", headers=pharmacist, json={"pharmacist_confirmed": True})
    assert rejected.status_code == 409
    assert client.get("/api/pharmacy/inventory", headers=pharmacist).json()[0]["quantity_on_hand"] == 1


def test_lab_requires_collection_and_separate_user_result_release(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    admin = login(client)
    doctor = login(client, "doctor@example.com", "test-doctor-password-123")
    lab_tech = login(client, "lab@example.com", "test-lab-password-123")
    patient = create_patient(client, admin, "Lab Patient", "9999990091")
    lab_test = client.post("/api/lab/tests", headers=admin, json={"code": "SYNTH-CBC", "name": "Synthetic blood panel", "specimen": "blood", "price_paise": 50000})
    assert lab_test.status_code == 201, lab_test.text
    cross_tenant_order = client.post("/api/lab/orders", headers=doctor, json={"patient_id": app_client["other_patient_id"], "test_ids": [lab_test.json()["id"]]})
    assert cross_tenant_order.status_code == 404
    order = client.post("/api/lab/orders", headers=doctor, json={"patient_id": patient["id"], "test_ids": [lab_test.json()["id"]], "clinical_notes": "Fictional automated test."})
    assert order.status_code == 201, order.text
    order_id = order.json()["id"]
    line_id = client.get("/api/lab/orders", headers=lab_tech).json()[0]["lines"][0]["id"]
    entered_before_collection = client.put(f"/api/lab/orders/{order_id}/lines/{line_id}/result", headers=lab_tech, json={"result_text": "synthetic"})
    assert entered_before_collection.status_code == 409
    collected = client.post(f"/api/lab/orders/{order_id}/collect-sample", headers=lab_tech)
    assert collected.status_code == 200
    result = client.put(f"/api/lab/orders/{order_id}/lines/{line_id}/result", headers=lab_tech, json={"result_text": "Synthetic value; not a clinical result."})
    assert result.status_code == 200
    self_release = client.post(f"/api/lab/orders/{order_id}/verify", headers=lab_tech, json={"confirm_release": True})
    assert self_release.status_code == 403
    released = client.post(f"/api/lab/orders/{order_id}/verify", headers=doctor, json={"confirm_release": True})
    assert released.status_code == 200
    assert released.json()["status"] == "verified"
    order_view = client.get("/api/lab/orders", headers=doctor).json()[0]
    assert order_view["lines"][0]["verified_at"] is not None


def test_invoice_payment_balance_and_discharge_clearance(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    admin = login(client)
    doctor = login(client, "doctor@example.com", "test-doctor-password-123")
    billing = login(client, "billing@example.com", "test-billing-password-123")
    patient = create_patient(client, admin, "Billing Patient", "9999990101")
    cross_tenant_invoice = client.post("/api/billing/invoices", headers=billing, json={"patient_id": app_client["other_patient_id"], "lines": [{"description": "Synthetic", "quantity": 1, "unit_amount_paise": 100}]})
    assert cross_tenant_invoice.status_code == 404
    invoice = client.post("/api/billing/invoices", headers=billing, json={"patient_id": patient["id"], "lines": [{"description": "Synthetic consulting charge", "quantity": 2, "unit_amount_paise": 50000}]})
    assert invoice.status_code == 201, invoice.text
    assert invoice.json()["total_paise"] == 100000
    premature_payment = client.post(f"/api/billing/invoices/{invoice.json()['id']}/payments", headers=billing, json={"amount_paise": 100000, "method": "cash"})
    assert premature_payment.status_code == 409
    not_reviewed = client.post(f"/api/billing/invoices/{invoice.json()['id']}/issue", headers=billing, json={"confirm_reviewed": False})
    assert not_reviewed.status_code == 400
    issued = client.post(f"/api/billing/invoices/{invoice.json()['id']}/issue", headers=billing, json={"confirm_reviewed": True})
    assert issued.status_code == 200
    partial = client.post(f"/api/billing/invoices/{invoice.json()['id']}/payments", headers=billing, json={"amount_paise": 40000, "method": "upi", "reference": "SYNTH-1"})
    assert partial.status_code == 201
    assert partial.json()["balance_paise"] == 60000
    excessive = client.post(f"/api/billing/invoices/{invoice.json()['id']}/payments", headers=billing, json={"amount_paise": 60001, "method": "cash"})
    assert excessive.status_code == 409
    final_payment = client.post(f"/api/billing/invoices/{invoice.json()['id']}/payments", headers=billing, json={"amount_paise": 60000, "method": "cash"})
    assert final_payment.status_code == 201
    invoice_state = client.get("/api/billing/invoices", headers=billing).json()[0]
    assert invoice_state["status"] == "paid" and invoice_state["balance_paise"] == 0

    ward = client.post("/api/ipd/wards", headers=admin, json={"name": "Discharge Ward", "ward_type": "General Ward", "bed_daily_charge_paise": 0}).json()
    bed = client.post("/api/ipd/beds", headers=admin, json={"ward_id": ward["id"], "bed_number": "D-01", "bed_daily_charge_paise": 0}).json()
    admission = client.post("/api/ipd/admissions", headers=admin, json={"patient_id": patient["id"], "department_id": app_client["department_id"], "bed_id": bed["id"], "treating_doctor_id": app_client["doctor_id"], "admission_reason": "Synthetic test admission"})
    assert admission.status_code == 201, admission.text
    linked_invoice = client.post("/api/billing/invoices", headers=billing, json={"patient_id": patient["id"], "admission_id": admission.json()["id"], "lines": [{"description": "Synthetic inpatient service", "quantity": 1, "unit_amount_paise": 25000}]})
    assert linked_invoice.status_code == 201
    client.post(f"/api/billing/invoices/{linked_invoice.json()['id']}/issue", headers=billing, json={"confirm_reviewed": True})
    request = client.post(f"/api/ipd/admissions/{admission.json()['id']}/request-discharge", headers=doctor, json={"clinical_summary": "Synthetic discharge summary for workflow testing.", "clinician_confirmed": True})
    assert request.status_code == 200
    blocked = client.post(f"/api/ipd/admissions/{admission.json()['id']}/discharge", headers=billing, json={"billing_confirmed": True})
    assert blocked.status_code == 409
    paid_linked_invoice = client.post(f"/api/billing/invoices/{linked_invoice.json()['id']}/payments", headers=billing, json={"amount_paise": 25000, "method": "cash"})
    assert paid_linked_invoice.status_code == 201
    discharged = client.post(f"/api/ipd/admissions/{admission.json()['id']}/discharge", headers=billing, json={"billing_confirmed": True})
    assert discharged.status_code == 200, discharged.text
    assert discharged.json()["status"] == "discharged"
    bed_state = {item["bed_number"]: item["status"] for item in client.get("/api/ipd/beds", headers=admin).json()}
    assert bed_state["D-01"] == "cleaning"


def test_radiology_report_release_and_ot_overlap_protection(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    admin = login(client)
    doctor = login(client, "doctor@example.com", "test-doctor-password-123")
    radiologist = login(client, "radiology@example.com", "test-radiology-password-123")
    ot_staff = login(client, "ot@example.com", "test-ot-password-123")
    patient = create_patient(client, admin, "Imaging Patient", "9999990111")
    order = client.post("/api/radiology/orders", headers=doctor, json={"patient_id": patient["id"], "modality": "X-ray", "procedure_name": "Synthetic image study", "clinical_notes": "Fictional workflow test."})
    assert order.status_code == 201, order.text
    order_id = order.json()["id"]
    premature_report = client.put(f"/api/radiology/orders/{order_id}/report", headers=radiologist, json={"report_text": "Synthetic radiology text; not a clinical interpretation."})
    assert premature_report.status_code == 409
    performed = client.post(f"/api/radiology/orders/{order_id}/perform", headers=radiologist)
    assert performed.status_code == 200
    report = client.put(f"/api/radiology/orders/{order_id}/report", headers=radiologist, json={"report_text": "Synthetic radiology text; not a clinical interpretation."})
    assert report.status_code == 200
    released = client.post(f"/api/radiology/orders/{order_id}/verify", headers=doctor, json={"confirm_release": True})
    assert released.status_code == 200
    assert released.json()["status"] == "verified"

    first = client.post("/api/ot/bookings", headers=doctor, json={"patient_id": patient["id"], "procedure_name": "Synthetic theatre booking", "starts_at": "2032-01-02T10:00:00+05:30", "ends_at": "2032-01-02T11:00:00+05:30"})
    assert first.status_code == 201, first.text
    overlap = client.post("/api/ot/bookings", headers=doctor, json={"patient_id": patient["id"], "procedure_name": "Overlapping synthetic booking", "starts_at": "2032-01-02T10:30:00+05:30", "ends_at": "2032-01-02T11:30:00+05:30"})
    assert overlap.status_code == 409
    adjacent = client.post("/api/ot/bookings", headers=doctor, json={"patient_id": patient["id"], "procedure_name": "Adjacent synthetic booking", "starts_at": "2032-01-02T11:00:00+05:30", "ends_at": "2032-01-02T12:00:00+05:30"})
    assert adjacent.status_code == 201, adjacent.text
    cancelled = client.post(f"/api/ot/bookings/{first.json()['id']}/cancel", headers=ot_staff)
    assert cancelled.status_code == 200


def test_insurance_claims_procurement_receipts_and_hr_attendance(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    admin = login(client)
    billing = login(client, "billing@example.com", "test-billing-password-123")
    store_manager = login(client, "store@example.com", "test-store-password-123")
    hr_manager = login(client, "hr@example.com", "test-hr-password-123")
    patient = create_patient(client, admin, "Admin Ops Patient", "9999990121")
    invoice = client.post("/api/billing/invoices", headers=billing, json={"patient_id": patient["id"], "lines": [{"description": "Synthetic claim charge", "quantity": 1, "unit_amount_paise": 80000}]})
    assert invoice.status_code == 201
    client.post(f"/api/billing/invoices/{invoice.json()['id']}/issue", headers=billing, json={"confirm_reviewed": True})
    claim = client.post("/api/insurance/claims", headers=billing, json={"invoice_id": invoice.json()["id"], "payer_name": "Fictional Health Cover", "policy_reference": "DEMO-POLICY-1", "claimed_paise": 70000})
    assert claim.status_code == 201, claim.text
    excess_claim = client.post("/api/insurance/claims", headers=billing, json={"invoice_id": invoice.json()["id"], "payer_name": "Fictional Health Cover", "claimed_paise": 20000})
    assert excess_claim.status_code == 409
    unconfirmed = client.post(f"/api/insurance/claims/{claim.json()['id']}/submit", headers=billing, json={"confirm_complete": False})
    assert unconfirmed.status_code == 400
    submitted = client.post(f"/api/insurance/claims/{claim.json()['id']}/submit", headers=billing, json={"confirm_complete": True})
    assert submitted.status_code == 200
    reviewed = client.post(f"/api/insurance/claims/{claim.json()['id']}/review", headers=billing, json={"decision": "approved", "approved_paise": 65000, "reviewer_confirmed": True})
    assert reviewed.status_code == 200
    assert reviewed.json()["invoice_paid"] is False
    assert client.get("/api/billing/invoices", headers=billing).json()[0]["status"] == "issued"

    medicine = client.post("/api/pharmacy/medicines", headers=admin, json={"name": "Procurement test medicine", "strength": "10 mg", "unit_price_paise": 1500, "reorder_level": 2}).json()
    order = client.post("/api/procurement/orders", headers=store_manager, json={"vendor_name": "Synthetic Supplier", "lines": [{"medicine_id": medicine["id"], "quantity_ordered": 5, "unit_price_paise": 700}]})
    assert order.status_code == 201, order.text
    self_approval = client.post(f"/api/procurement/orders/{order.json()['id']}/approve", headers=store_manager, json={"confirm_approved": True})
    assert self_approval.status_code == 403
    approved = client.post(f"/api/procurement/orders/{order.json()['id']}/approve", headers=admin, json={"confirm_approved": True})
    assert approved.status_code == 200
    order_view = client.get("/api/procurement/orders", headers=store_manager).json()[0]
    line_id = order_view["lines"][0]["id"]
    first_receipt = client.post(f"/api/procurement/orders/{order.json()['id']}/lines/{line_id}/receive", headers=store_manager, json={"batch_number": "PO-DEMO-1", "expiry_date": (date.today() + timedelta(days=60)).isoformat(), "quantity": 2})
    assert first_receipt.status_code == 201, first_receipt.text
    assert first_receipt.json()["status"] == "partially_received"
    too_much = client.post(f"/api/procurement/orders/{order.json()['id']}/lines/{line_id}/receive", headers=store_manager, json={"batch_number": "PO-DEMO-2", "expiry_date": (date.today() + timedelta(days=90)).isoformat(), "quantity": 4})
    assert too_much.status_code == 409
    final_receipt = client.post(f"/api/procurement/orders/{order.json()['id']}/lines/{line_id}/receive", headers=store_manager, json={"batch_number": "PO-DEMO-2", "expiry_date": (date.today() + timedelta(days=90)).isoformat(), "quantity": 3})
    assert final_receipt.status_code == 201
    assert final_receipt.json()["status"] == "received"

    attendance_payload = {"staff_id": app_client["nurse_id"], "shift_date": date.today().isoformat(), "shift_code": "day", "status": "present", "check_in_at": "2026-12-12T08:00:00+05:30", "check_out_at": "2026-12-12T16:00:00+05:30"}
    attendance = client.post("/api/hr/attendance", headers=hr_manager, json=attendance_payload)
    assert attendance.status_code == 201, attendance.text
    duplicate_attendance = client.post("/api/hr/attendance", headers=hr_manager, json=attendance_payload)
    assert duplicate_attendance.status_code == 409
    staff = client.get("/api/hr/staff", headers=hr_manager)
    assert staff.status_code == 200 and any(item["id"] == app_client["nurse_id"] for item in staff.json())


def test_reports_are_date_scoped_aggregate_and_finance_fields_are_restricted(app_client: dict[str, object]) -> None:
    client = app_client["client"]
    assert isinstance(client, TestClient)
    admin = login(client)
    receptionist = login(client, "front@example.com", "test-front-password-123")
    billing = login(client, "billing@example.com", "test-billing-password-123")
    patient = create_patient(client, admin, "Report Patient", "9999990131")
    invoice = client.post("/api/billing/invoices", headers=billing, json={"patient_id": patient["id"], "lines": [{"description": "Synthetic report charge", "quantity": 1, "unit_amount_paise": 12345}]})
    client.post(f"/api/billing/invoices/{invoice.json()['id']}/issue", headers=billing, json={"confirm_reviewed": True})
    client.post(f"/api/billing/invoices/{invoice.json()['id']}/payments", headers=billing, json={"amount_paise": 12345, "method": "cash"})
    today = date.today().isoformat()
    finance_report = client.get("/api/reports/operations", headers=billing, params={"from_date": today, "to_date": today})
    assert finance_report.status_code == 200
    assert finance_report.json()["patients_registered"] == 1
    assert finance_report.json()["collected_paise"] == 12345
    non_finance_report = client.get("/api/reports/operations", headers=receptionist, params={"from_date": today, "to_date": today})
    assert "collected_paise" not in non_finance_report.json()
    csv_report = client.get("/api/reports/operations.csv", headers=billing, params={"from_date": today, "to_date": today})
    assert csv_report.status_code == 200 and "text/csv" in csv_report.headers["content-type"]
    assert "collected_paise,12345" in csv_report.text
    invalid_range = client.get("/api/reports/operations", headers=billing, params={"from_date": today, "to_date": (date.today() - timedelta(days=1)).isoformat()})
    assert invalid_range.status_code == 422


