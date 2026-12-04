import pytest
from fastapi.testclient import TestClient

from src.app import activities, app


@pytest.fixture(autouse=True)
def restore_activity_participants():
    original_participants = {
        name: details["participants"][:]
        for name, details in activities.items()
    }
    yield
    for name, participants in original_participants.items():
        activities[name]["participants"] = participants


@pytest.fixture
def client(monkeypatch):
    # Avoid host-configured OpenTelemetry providers affecting application tests.
    monkeypatch.setattr(app._native_telemetry, "enabled", lambda: False)
    with TestClient(app) as test_client:
        yield test_client


def test_root_redirects_to_activity_page(client):
    response = client.get("/", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == "/static/index.html"


def test_get_activities_returns_activity_details(client):
    response = client.get("/activities")

    assert response.status_code == 200
    assert response.json()["Art Club"]["participants"] == []
    assert response.json()["Chess Club"]["participants"] == [
        "michael@mergington.edu",
        "daniel@mergington.edu",
    ]


def test_signup_adds_participant(client):
    response = client.post(
        "/activities/Art%20Club/signup",
        params={"email": "new-student@mergington.edu"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "Signed up new-student@mergington.edu for Art Club"
    }
    assert "new-student@mergington.edu" in client.get("/activities").json()[
        "Art Club"
    ]["participants"]


def test_signup_rejects_duplicate_email(client):
    signup_url = "/activities/Art%20Club/signup"
    email = "new-student@mergington.edu"
    client.post(signup_url, params={"email": email})

    response = client.post(signup_url, params={"email": email})

    assert response.status_code == 400
    assert response.json()["detail"] == "Email is already signed up for this activity"
    assert client.get("/activities").json()["Art Club"]["participants"].count(email) == 1


def test_signup_rejects_unknown_activity(client):
    response = client.post(
        "/activities/Unknown%20Club/signup",
        params={"email": "new-student@mergington.edu"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Activity not found"


def test_unregister_removes_participant(client):
    signup_url = "/activities/Art%20Club/signup"
    email = "new-student@mergington.edu"
    client.post(signup_url, params={"email": email})

    response = client.delete(signup_url, params={"email": email})

    assert response.status_code == 200
    assert response.json() == {"message": f"Unregistered {email} from Art Club"}
    assert email not in client.get("/activities").json()["Art Club"]["participants"]


@pytest.mark.parametrize(
    ("activity_path", "email", "expected_detail"),
    [
        ("Art%20Club", "missing-student@mergington.edu", "not signed up"),
        ("Unknown%20Club", "missing-student@mergington.edu", "Activity not found"),
    ],
)
def test_unregister_rejects_missing_participant_or_activity(
    client, activity_path, email, expected_detail
):
    response = client.delete(
        f"/activities/{activity_path}/signup",
        params={"email": email},
    )

    assert response.status_code == 404
    assert expected_detail in response.json()["detail"]
