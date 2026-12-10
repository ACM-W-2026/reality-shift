from sqlalchemy import update

from app.models import Team
from app.services.sessions import now_utc


def test_final_report_requires_organiser_role(client, provision, login, game_event):
    team_id, participant = provision()
    _, organiser = provision(role="organiser")
    participant_auth = login(participant)
    organiser_auth = login(organiser, role="organiser")
    path = f"/api/v1/organiser/participants/{team_id}/final-report"
    assert client.get(path, headers=participant_auth).status_code == 403
    assert client.get(path, headers=organiser_auth).status_code == 404

    _, engine = game_event
    with engine.begin() as connection:
        connection.execute(
            update(Team).where(Team.id == team_id).values(completed_at=now_utc())
        )

    response = client.get(path, headers=organiser_auth)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["participant_id"] == team_id
    participant_report = client.get("/api/v1/state", headers=participant_auth).json()
    assert participant_report["final_report"]["assigned_set"] == "A"
    assert "recoveries" not in participant_report["final_report"]
    assert "dijkstra_mistakes" not in participant_report["final_report"]
