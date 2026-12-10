import httpx2 as httpx

from tests.engine.test_streams import event, local_server, login, wait_for

API = "/api/v1"


def test_scoped_team_board_and_reconnect_after_visibility_change(
    game_event, provision, command_body
):
    settings = game_event[0].model_copy(update={"stream_heartbeat_seconds": 0.25})
    _, details = provision()
    _, organiser = provision(role="organiser")
    with local_server(settings) as (base, app):
        api = base + API
        admin = login(base, organiser, "organiser")
        gameplay = login(base, details)
        viewer = login(base, {**details, "board_only": True})
        assert httpx.get(api + "/state", headers=gameplay).status_code == 200
        assert httpx.get(api + "/state", headers=viewer).status_code == 403
        assert httpx.get(api + "/stream/team", headers=viewer).status_code == 403
        assert httpx.get(api + "/stream/admin", headers=viewer).status_code == 403

        def visibility(revision, mode):
            response = httpx.post(
                api + "/organiser/actions",
                headers=admin,
                json=command_body(
                    revision,
                    action="set_visibility",
                    parameters={"visibility": mode},
                    confirmed=True,
                    reason="Stream rehearsal",
                ),
            )
            assert response.status_code == 200, response.text

        assert httpx.get(api + "/stream/board", headers=viewer).status_code == 403
        visibility(0, "visible")
        with (
            httpx.stream("GET", api + "/stream/board", headers=viewer) as board,
            httpx.stream("GET", api + "/stream/admin", headers=admin) as control,
        ):
            board_lines, admin_lines = board.iter_lines(), control.iter_lines()
            assert event(board_lines)["revision"] == event(admin_lines)["revision"] == 1
            visibility(1, "hidden")
            assert event(admin_lines)["kind"] == "organiser_changed"
            while event(board_lines)["kind"] != "session_revoked":
                pass
            assert not any(board_lines)
            assert (
                httpx.get(api + "/leaderboard", headers=viewer).json()["entries"] == []
            )
            assert httpx.get(api + "/stream/board", headers=viewer).status_code == 403
        wait_for(lambda: app.app.app.app.state.broadcast.total == 0)
        visibility(2, "visible")
        with httpx.stream("GET", api + "/stream/board", headers=viewer) as board:
            assert event(board.iter_lines())["revision"] == 3
            current = httpx.get(api + "/leaderboard", headers=viewer).json()
            assert current["accessible"] and current["revision"] == 3
        gameplay = login(base, details)
        assert httpx.get(api + "/leaderboard", headers=viewer).status_code == 200
        assert httpx.delete(api + "/auth/session", headers=viewer).status_code == 204
        assert httpx.get(api + "/state", headers=gameplay).status_code == 200
        assert httpx.get(api + "/leaderboard", headers=viewer).status_code == 401
