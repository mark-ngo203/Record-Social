import datetime as dt

from app.repositories.revoked_token_repository import RevokedTokenRepository


def _from_now(minutes: int) -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=minutes)


class TestRevokedTokenRepository:
    def test_token_exists_only_after_it_is_revoked(self, db_session):
        repo = RevokedTokenRepository(db_session)
        assert repo.exists("a" * 32) is False

        repo.create("a" * 32, _from_now(5))

        assert repo.exists("a" * 32) is True
        assert repo.exists("b" * 32) is False

    def test_revoking_twice_is_not_an_error(self, db_session):
        repo = RevokedTokenRepository(db_session)

        repo.create("a" * 32, _from_now(5))
        repo.create("a" * 32, _from_now(5))

        assert repo.exists("a" * 32) is True

    def test_create_deletes_expired_tokens_and_keeps_the_rest(self, db_session):
        repo = RevokedTokenRepository(db_session)
        repo.create("a" * 32, _from_now(-1))
        repo.create("b" * 32, _from_now(5))

        repo.create("c" * 32, _from_now(5))

        assert repo.exists("a" * 32) is False
        assert repo.exists("b" * 32) is True
