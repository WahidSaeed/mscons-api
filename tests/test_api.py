"""HTTP contract: resources, verbs and status codes (Richardson maturity level 2)."""

import yaml
from fastapi.testclient import TestClient

from app.config import PROJECT_ROOT
from app.rules.loader import load_directory
from tests.conftest import VALID_BODY, interchange, replace

EDIFACT = {"Content-Type": "text/plain"}


def test_valid_message_is_created_and_can_be_read(client: TestClient) -> None:
    response = client.post("/mscons-messages", content=interchange(), headers=EDIFACT)

    assert response.status_code == 201
    location = response.headers["Location"]
    body = response.json()
    assert location == f"/mscons-messages/{body['id']}"
    reading = body["messages"][0]["business"]["locations"][0]["lineItems"][0]
    assert reading["obisCode"] == "1-0:1.8.0"
    assert reading["values"][0]["quantity"] == "12345.6"
    assert reading["values"][0]["usageTime"] == "2026-10-31T23:00:00+00:00"
    assert body["messages"][0]["segments"][0]["tag"] == "UNH"
    assert body["interchange"]["preparedAt"] == "2026-11-01T06:00:00+00:00"

    fetched = client.get(location)
    assert fetched.status_code == 200
    assert fetched.json() == body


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
    assert second.json()["existing"] == first.headers["Location"]


def test_list_and_delete(client: TestClient) -> None:
    location = client.post("/mscons-messages", content=interchange(), headers=EDIFACT).headers[
        "Location"
    ]

    listing = client.get("/mscons-messages").json()
    assert listing[0]["pruefidentifikators"] == ["13017"]
    assert client.delete(location).status_code == 204
    assert client.get(location).status_code == 404
    assert client.delete(location).status_code == 404


def test_wrong_media_type_and_empty_body(client: TestClient) -> None:
    wrong_type = client.post(
        "/mscons-messages", content=interchange(), headers={"Content-Type": "application/json"}
    )
    empty = client.post("/mscons-messages", content=b"  ", headers=EDIFACT)

    assert wrong_type.status_code == 415
    assert empty.status_code == 400


def test_validation_report_is_a_dry_run(client: TestClient, original_test_file: str) -> None:
    response = client.post("/validation-reports", content=original_test_file, headers=EDIFACT)

    assert response.status_code == 201
    assert response.json()["valid"] is False
    assert client.get(response.headers["Location"]).json()["issues"][0]["code"] == (
        "UNT_COUNT_MISMATCH"
    )
    assert client.get("/mscons-messages").json() == []


def test_rule_sets_can_be_inspected(client: TestClient) -> None:
    rule_sets = client.get("/rule-sets").json()

    assert rule_sets[0]["ahbVersion"] == "3.2"
    use_case = client.get(f"/rule-sets/{rule_sets[0]['id']}/use-cases/13017")
    assert use_case.status_code == 200
    assert any(rule["qualifier"] == "Z32" for rule in use_case.json()["rules"])
    assert client.get(f"/rule-sets/{rule_sets[0]['id']}/use-cases/99999").status_code == 404


def test_new_rule_set_can_be_imported_as_yaml(client: TestClient) -> None:
    document = load_directory(PROJECT_ROOT / "rules" / "mscons_mig-2.5_ahb-3.2")
    headers = {"Content-Type": "application/yaml"}

    duplicate = client.post("/rule-sets", content=yaml.safe_dump(document), headers=headers)
    document["rule_set"]["ahb_version"] = "3.3"
    document["rule_set"]["valid_from"] = "2026-10-01"
    created = client.post("/rule-sets", content=yaml.safe_dump(document), headers=headers)

    assert duplicate.status_code == 409
    assert created.status_code == 201
    assert client.get(created.headers["Location"]).json()["ahbVersion"] == "3.3"


def test_master_data_put_is_idempotent(client: TestClient) -> None:
    body = {"role": "NB", "name": "Grid operator"}

    first = client.put("/market-partners/9900000000099", json=body)
    second = client.put("/market-partners/9900000000099", json=body)

    assert (first.status_code, second.status_code) == (201, 200)
    assert client.get("/market-partners/9900000000099").json()["role"] == "NB"
    assert client.get("/market-partners/0000000000000").status_code == 404


def test_quantity_uses_the_decimal_mark_declared_in_una(client: TestClient) -> None:
    text = interchange(replace(VALID_BODY, "QTY", "QTY+220:12345,6"))
    text = text.replace("UNA:+.? '", "UNA:+,? '")

    body = client.post("/mscons-messages", content=text, headers=EDIFACT).json()

    reading = body["messages"][0]["business"]["locations"][0]["lineItems"][0]
    assert reading["values"][0]["quantity"] == "12345.6"
