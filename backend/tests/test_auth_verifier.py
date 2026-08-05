"""Token verification and verifier selection — the authentication defence line."""

import uuid

import pytest

from app.auth.factory import build_auth_verifier
from app.auth.fake import FakeVerifier
from app.config import Settings
from app.errors import UnauthorizedError
from tests.factories import FAKE_SECRET, make_token

verifier = FakeVerifier(secret=FAKE_SECRET)


def test_valid_token_returns_identity():
    uid = uuid.uuid4()
    user = verifier.verify(make_token(user_id=uid, email="a@b.com"))
    assert user.id == uid
    assert user.email == "a@b.com"


def test_bad_signature_rejected():
    with pytest.raises(UnauthorizedError):
        verifier.verify(make_token(secret="a-different-secret-of-sufficient-length-32b"))


def test_expired_token_rejected():
    with pytest.raises(UnauthorizedError):
        verifier.verify(make_token(exp_offset=-10))


def test_wrong_audience_rejected():
    with pytest.raises(UnauthorizedError):
        verifier.verify(make_token(audience="some-other-service"))


def test_missing_sub_rejected():
    # Signature is valid but the token carries no subject — unusable as an identity.
    with pytest.raises(UnauthorizedError):
        verifier.verify(make_token(sub=None))


def test_missing_email_rejected():
    with pytest.raises(UnauthorizedError):
        verifier.verify(make_token(email=""))


def test_factory_refuses_fake_in_production():
    settings = Settings(environment="production", auth_provider="fake")
    with pytest.raises(RuntimeError):
        build_auth_verifier(settings)


def test_factory_rejects_unknown_provider():
    with pytest.raises(ValueError):
        build_auth_verifier(Settings(auth_provider="nope"))


def test_factory_supabase_requires_url():
    with pytest.raises(ValueError):
        build_auth_verifier(Settings(auth_provider="supabase", supabase_url=None))
