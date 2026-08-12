from shared import db


def test_explicit_path_uses_sqlite_even_with_database_url(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")
    conn = db.connect(str(tmp_path / "test.db"))
    db.init_schema(conn)
    conn.execute(
        "INSERT INTO recipients "
        "(recipient_id, name, email, sectors, companies, min_strength, active) "
        "VALUES (?,?,?,?,?,?,1)",
        ("r1", "Test", "test@example.com", "[]", "[]", "weak"),
    )
    conn.commit()
    row = conn.execute("SELECT name FROM recipients WHERE recipient_id = ?", ("r1",)).fetchone()
    assert row["name"] == "Test"
    conn.close()


def test_postgres_placeholder_translation():
    assert db.PostgresConnection._sql("SELECT * FROM guests WHERE guest_id = ?") == (
        "SELECT * FROM guests WHERE guest_id = %s"
    )
