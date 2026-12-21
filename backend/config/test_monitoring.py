from config import monitoring


def test_without_dsn_nothing_is_started():
    assert monitoring.init_sentry({}) is False
    assert monitoring.init_sentry({"SENTRY_DSN": "   "}) is False


def test_with_dsn_it_starts_without_personal_data(monkeypatch):
    import sentry_sdk

    seen = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: seen.update(kw))
    assert monitoring.init_sentry({"SENTRY_DSN": "https://k@o0.ingest.sentry.io/1", "RENDER_GIT_COMMIT": "abc"}) is True
    assert seen["send_default_pii"] is False and seen["max_request_body_size"] == "never"
    assert seen["traces_sample_rate"] == 0 and seen["release"] == "abc" and seen["before_send"] is monitoring.scrub_event


def test_scrub_removes_personal_data_but_keeps_the_error():
    event = {
        "exception": {"values": [{"type": "ValueError"}]},
        "request": {"url": "https://api/x/", "method": "POST", "data": {"password": "segredo"}, "cookies": {"wtx_rt": "t"}, "headers": {"Authorization": "Bearer t"}, "query_string": "token=1"},
        "user": {"email": "a@a.com", "ip_address": "1.2.3.4"},
        "extra": {"body": "x"},
        "breadcrumbs": {"values": [{"message": "m", "data": {"email": "a@a.com"}}]},
    }
    out = monitoring.scrub_event(event)
    assert out["exception"] and out["request"] == {"url": "https://api/x/", "method": "POST"}
    assert "user" not in out and "extra" not in out and "data" not in out["breadcrumbs"]["values"][0]
