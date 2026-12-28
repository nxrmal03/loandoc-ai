"""Removes deleted document text from Chroma's SQLite file.

    python -I scrub.py path/to/chroma.sqlite3

Deleting from Chroma leaves the text in three places: its write-ahead queue
(embeddings_queue), the full-text index, and free pages of the file. This runs as
its own process while the server has the file open; see DocumentProcessor._scrub.
It depends on Chroma's table layout, so re-run the tests after upgrading Chroma.
"""
import sqlite3
import sys

# Queue rows that their collection's metadata segment has applied no longer need
# their text. The rows stay, because the vector index may still have to replay
# them after a restart. A row's topic ends with its collection's id.
CLEAR_QUEUE = """
UPDATE embeddings_queue SET metadata = NULL
WHERE metadata IS NOT NULL AND seq_id <= COALESCE((
    SELECT m.seq_id FROM segments s JOIN max_seq_id m ON m.segment_id = s.id
    WHERE s.scope = 'METADATA' AND embeddings_queue.topic LIKE '%/' || s.collection
), -1)
"""


def scrub(path: str) -> None:
    conn = sqlite3.connect(path, timeout=30)
    try:
        conn.execute("PRAGMA secure_delete = ON")
        with conn:
            conn.execute(CLEAR_QUEUE)
            conn.execute(
                "INSERT INTO embedding_fulltext_search(embedding_fulltext_search) "
                "VALUES('optimize')"
            )
        conn.execute("VACUUM")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # does nothing without a WAL
    finally:
        conn.close()


if __name__ == "__main__":
    scrub(sys.argv[1])
