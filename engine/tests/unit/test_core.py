import logging

import pytest

from job_radar.core import crypto
from job_radar.core.logging_setup import RedactingFilter, redact, set_sensitive_terms


def test_dpapi_roundtrip():
    secret = "TESTE — Fulano de Tal, fulano@teste.invalid".encode()
    blob = crypto.protect(secret)
    assert blob.startswith(b"DPAPI1:")
    assert secret not in blob
    assert crypto.unprotect(blob) == secret


def test_dpapi_rejects_tampered_data():
    blob = bytearray(crypto.protect(b"TESTE"))
    blob[-1] ^= 0xFF
    with pytest.raises(crypto.CryptoError):
        crypto.unprotect(bytes(blob))


def test_dpapi_rejects_plain_data():
    with pytest.raises(crypto.CryptoError):
        crypto.unprotect(b"texto puro")


def test_redact_patterns():
    text = "contato teste@exemplo.invalid, tel (11) 91234-5678, cpf 123.456.789-09"
    out = redact(text)
    assert "teste@exemplo.invalid" not in out
    assert "91234-5678" not in out
    assert "123.456.789-09" not in out
    assert "[email]" in out and "[telefone]" in out and "[cpf]" in out


def test_redact_sensitive_terms_case_insensitive():
    set_sensitive_terms(["Fulano Teste da Silva", "ab"])  # termos curtos são ignorados
    try:
        assert redact("perfil de FULANO TESTE DA SILVA salvo") == "perfil de [pessoal] salvo"
        assert redact("ab cd") == "ab cd"
    finally:
        set_sensitive_terms([])


def test_filter_applies_to_args():
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "email=%s", ("x@teste.invalid",), None)
    RedactingFilter().filter(record)
    assert record.getMessage() == "email=[email]"
