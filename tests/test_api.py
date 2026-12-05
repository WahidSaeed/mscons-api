"""HTTP contract: resources, verbs and status codes (Richardson maturity level 2)."""

from fastapi.testclient import TestClient

from app.config import PROJECT_ROOT, Settings
from tests.conftest import VALID_BODY, interchange, replace

EDIFACT = {"Content-Type": "text/plain"}


def test_valid_message_is_accepted_and_returned_as_json(client: TestClient) -> None:
    response = client.post("/mscons-messages", content=interchange(), headers=EDIFACT)

    assert response.status_code == 201
    body = response.json()
    assert body["id"]
    reading = body["messages"][0]["business"]["locations"][0]["lineItems"][0]
    assert reading["obisCode"] == "1-0:1.8.0"
    assert reading["values"][0]["quantity"] == "12345.6"
    assert reading["values"][0]["usageTime"] == "2026-10-31T23:00:00+00:00"
    assert body["messages"][0]["segments"][0]["tag"] == "UNH"
    assert body["interchange"]["preparedAt"] == "2026-11-01T06:00:00+00:00"


def test_invalid_message_is_rejected_with_problem_details(
    client: TestClient, original_test_file: str
) -> None:
    response = client.post("/mscons-messages", content=original_test_file, headers=EDIFACT)

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    problem = response.json()
    assert problem["type"] == "/problems/invalid-mscons"
    assert [i["code"] for i in problem["issues"]] == ["UNT_COUNT_MISMATCH"]
    assert problem["rejectionLevel"] == "CONTRL"
    assert problem["issues"][0]["level"] == "CONTRL"
    assert "rejected at CONTRL level" in problem["detail"]


def test_business_rule_violation_is_rejected_at_aperak_level(client: TestClient) -> None:
    substitute = (PROJECT_ROOT / "samples" / "substitute_value.edi").read_text()

    problem = client.post("/mscons-messages", content=substitute, headers=EDIFACT).json()

    assert problem["rejectionLevel"] == "APERAK"
    assert {i["level"] for i in problem["issues"] if i["severity"] == "error"} == {"APERAK"}


def test_valid_report_has_no_rejection_level(client: TestClient) -> None:
    body = client.post("/mscons-messages", content=interchange(), headers=EDIFACT).json()

    assert body["valid"] is True
    assert body["rejectionLevel"] is None


def test_same_interchange_twice_is_a_conflict(client: TestClient) -> None:
    first = client.post("/mscons-messages", content=interchange(), headers=EDIFACT)
    second = client.post("/mscons-messages", content=interchange(), headers=EDIFACT)

    assert second.status_code == 409
    assert second.json()["existingId"] == first.json()["id"]


def test_wrong_media_type_and_empty_body(client: TestClient) -> None:
    wrong_type = client.post(
        "/mscons-messages", content=interchange(), headers={"Content-Type": "application/json"}
    )
    empty = client.post("/mscons-messages", content=b"  ", headers=EDIFACT)

    assert wrong_type.status_code == 415
    assert empty.status_code == 400


def test_validation_report_is_a_dry_run(client: TestClient, original_test_file: str) -> None:
    response = client.post("/validation-reports", content=original_test_file, headers=EDIFACT)

    assert response.status_code == 200
    assert response.json()["valid"] is False
    assert response.json()["issues"][0]["code"] == "UNT_COUNT_MISMATCH"
    # nothing was stored: the same interchange, once fixed, is still accepted
    fixed = original_test_file.replace("UNT+16", "UNT+17")
    assert client.post("/mscons-messages", content=fixed, headers=EDIFACT).status_code == 201


def test_health_reports_a_broken_yaml_edit(client: TestClient, settings: Settings) -> None:
    assert client.get("/health").json() == {"status": "ok"}

    settings.master_data_file.write_text("market_partners: [unclosed", encoding="utf-8")

    health = client.get("/health").json()
    assert health["status"] == "ok"
    assert "previous version still active" in health["masterData"]


def test_unknown_url_is_a_problem_document(client: TestClient) -> None:
    response = client.get("/rule-sets")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"


def test_quantity_uses_the_decimal_mark_declared_in_una(client: TestClient) -> None:
    text = interchange(replace(VALID_BODY, "QTY", "QTY+220:12345,6"))
    text = text.replace("UNA:+.? '", "UNA:+,? '")

    body = client.post("/mscons-messages", content=text, headers=EDIFACT).json()

    reading = body["messages"][0]["business"]["locations"][0]["lineItems"][0]
    assert reading["values"][0]["quantity"] == "12345.6"
