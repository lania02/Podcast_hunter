"""DLP gate (NP rule #2): outbound payloads must never carry client identity."""
import pytest

from shared import dlp


def test_clean_transcript_passes():
    payload = "Palmer Luckey said Anduril signed a new defense contract this quarter."
    dlp.assert_clean(payload, denylist=[])  # should not raise


def test_denylisted_client_name_aborts():
    payload = "Match against demand from Acme Family Office for AI infra."
    with pytest.raises(dlp.DLPViolation):
        dlp.assert_clean(payload, denylist=["acme family office"])


def test_email_aborts():
    with pytest.raises(dlp.DLPViolation):
        dlp.assert_clean("contact lp@example.com", denylist=[])


def test_phone_aborts():
    with pytest.raises(dlp.DLPViolation):
        dlp.assert_clean("call me at +1 415 555 0199", denylist=[])


def test_is_clean_helper():
    assert dlp.is_clean("public podcast quote", denylist=[]) is True
    assert dlp.is_clean("secret client Foo Capital", denylist=["foo capital"]) is False
