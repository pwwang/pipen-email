from pipen_email import PipenEmailPlugin


def test_get_recipients():
    p = PipenEmailPlugin()
    opts = {"email_to": "a@x.com, b@x.com", "email_cc": ["c@x.com"], "email_bcc": "d@x.com"}
    assert p._get_recipients(opts) == ["a@x.com", "b@x.com", "c@x.com", "d@x.com"]
    assert p._get_recipients({"email_to": None}) == []


def test_send_email_no_recipients_returns_false():
    p = PipenEmailPlugin()
    assert p._send_email("subj", "body", {"email_from": "x@y"}) is False
