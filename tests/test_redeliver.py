import io
import json

from scripts.redeliver import redeliver_failed


class FakeApp:
    def __init__(self, deliveries):
        self.posted = []
        self._deliveries = deliveries
        self._opener = self

    def _make_jwt(self):
        return "jwt"

    def open(self, request, timeout):
        if request.get_method() == "POST":
            self.posted.append(request.full_url.split("/")[-2])
            return io.BytesIO(b"{}")
        return io.BytesIO(json.dumps(self._deliveries).encode())


def test_resends_each_failed_guid_once_and_skips_recovered_ones():
    app = FakeApp([  # newest first, as GitHub lists them
        {"id": 5, "guid": "recovered", "status": "OK"},
        {"id": 4, "guid": "down", "status": "Invalid HTTP Response: 503"},
        {"id": 3, "guid": "recovered", "status": "failed to connect to host"},
        {"id": 2, "guid": "down", "status": "failed to connect to host"},
        {"id": 1, "guid": "fine", "status": "OK"},
    ])

    assert redeliver_failed(app) == 1
    assert app.posted == ["4"]


def test_redeliver_tolerates_malformed_listing():
    """A non-list body / partial rows must degrade to 0 resends,
    never crash the cron entrypoint."""
    assert redeliver_failed(FakeApp({"unexpected": "shape"})) == 0
    app = FakeApp([{"id": 1}, "garbage", {"guid": "x"}])
    assert redeliver_failed(app) == 0
