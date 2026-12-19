import json
import re
import sqlite3
import threading
from collections import OrderedDict
from contextlib import contextmanager
from hashlib import sha256
from uuid import uuid4

import numpy as np
from qdrant_client import QdrantClient, models

STOP = set("a an and are as at be by can did do does for from how i in is it me of on or that the these this to was we what when where which who why will with you your my document documents file files tell please".split())


def words(text):
    return list(dict.fromkeys(t for t in re.findall(r"[^\W_]+", text.lower()) if t not in STOP))[:32]


def units(text):
    """Group brief sentences and break exceptionally long lines at whitespace."""
    buf = ""
    for line in re.split(r"(?<!\d\.)(?<=[.!?。！？])\s+|\n+", text):
        line = line.strip()
        if buf and len(buf) + len(line) > 290:
            yield buf
            buf = ""
        while len(line) > 360:
            pos = line.rfind(" ", 160, 360)
            pos = pos if pos > 0 else 360
            yield line[:pos]
            line = line[pos:].strip()
        buf = (buf + "\n" + line).strip()
    if buf:
        yield buf


def chunk(pages, embed=None):
    parts = [(n, method, t) for n, method, body in pages for t in units(body)]
    vecs = embed([p[2] for p in parts]) if embed else None
    start = 0
    for i, (n, method, text) in enumerate(parts):
        if i == start:
            length = 0
        elif (parts[start][0] != n or length + len(text) > 1050 or
              (vecs is not None and length >= 220 and vecs[i-1] @ vecs[i] < 0.52)):
            yield merged(parts, vecs, start, i)
            start, length = i, 0
        length += len(text) + 1
    if parts:
        yield merged(parts, vecs, start, len(parts))


def merged(parts, vecs, start, end):
    page, method, _ = parts[start]
    body = "\n".join(p[2] for p in parts[start:end])
    vector = np.mean(vecs[start:end], axis=0).tolist() if vecs is not None else None
    return page, method, body, vector


class Library:
    def __init__(self, root, models_client):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "library.sqlite"
        self.models = models_client
        self.vectors = QdrantClient(path=str(root / "vectors"), force_disable_check_same_thread=True)
        self.lock = threading.RLock()
        self.policy_index = threading.Lock()
        self.cache = OrderedDict()
        with self.db() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS chats(
                    id TEXT PRIMARY KEY, title TEXT, changed REAL, summary TEXT DEFAULT '',
                    through INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS docs(
                    id TEXT PRIMARY KEY, chat TEXT REFERENCES chats ON DELETE CASCADE,
                    name TEXT, digest TEXT, pages TEXT, count INTEGER, scans INTEGER,
                    model TEXT DEFAULT '', collection TEXT DEFAULT '', UNIQUE(chat,digest));
                CREATE TABLE IF NOT EXISTS sheets(
                    doc TEXT REFERENCES docs ON DELETE CASCADE, name TEXT, sheet_rows TEXT,
                    PRIMARY KEY(doc,name));
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(
                    body, chat UNINDEXED, doc UNINDEXED, page UNINDEXED, method UNINDEXED,
                    point UNINDEXED, tokenize='unicode61 remove_diacritics 2');
                CREATE TABLE IF NOT EXISTS turns(
                    id INTEGER PRIMARY KEY, chat TEXT REFERENCES chats ON DELETE CASCADE,
                    question TEXT, answer TEXT, sources TEXT, mode TEXT, steps TEXT);
                CREATE INDEX IF NOT EXISTS by_chat ON turns(chat,id);
            """)
            if "attachments" not in {r["name"] for r in db.execute("PRAGMA table_info(turns)")}:
                db.execute("ALTER TABLE turns ADD COLUMN attachments TEXT")
            if "owner" not in {r["name"] for r in db.execute("PRAGMA table_info(chats)")}:
                db.execute("ALTER TABLE chats ADD COLUMN owner TEXT NOT NULL DEFAULT 'owner'")
            db.execute("CREATE INDEX IF NOT EXISTS owned_chats ON chats(owner,changed)")
            if "policy" not in {r["name"] for r in db.execute("PRAGMA table_info(docs)")}:
                db.execute("ALTER TABLE docs ADD COLUMN policy INTEGER NOT NULL DEFAULT 0")
            db.execute("CREATE INDEX IF NOT EXISTS policies ON docs(digest,model) WHERE policy=1")
            live = {r[0] for r in db.execute("SELECT collection FROM docs")}
            for c in self.vectors.get_collections().collections:
                if c.name.startswith("doc_") and c.name not in live:
                    self.vectors.delete_collection(c.name)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def owns(self, owner, chat):
        with self.db() as db:
            return bool(db.execute("SELECT 1 FROM chats WHERE owner=? AND id=?", (owner,chat)).fetchone())

    def list_chats(self, owner):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT id,title FROM chats WHERE owner=? ORDER BY changed DESC", (owner,))]

    def read(self, chat):
        with self.db() as db:
            row = db.execute("SELECT * FROM chats WHERE id=?", (chat,)).fetchone()
            if not row:
                raise KeyError("Chat not found")
            docs = db.execute("SELECT id,name,count,scans,model,policy FROM docs WHERE chat=? ORDER BY rowid", (chat,))
            turns = db.execute("SELECT * FROM turns WHERE chat=? ORDER BY id", (chat,))
            return {**dict(row), "docs": [dict(r) for r in docs],
                    "turns": [{**dict(t), "sources": json.loads(t["sources"]),
                               "attachments": json.loads(t["attachments"] or "null"),
                               "steps": json.loads(t["steps"])} for t in turns]}

    def create(self, owner):
        chat = uuid4().hex
        with self.db() as db:
            db.execute("INSERT INTO chats(id,title,changed,owner) VALUES(?,'New chat',unixepoch('subsec'),?)", (chat,owner))
        return chat

    def save_turn(self, chat, q, answer, sources, mode, steps, summary, through):
        with self.db() as db:
            db.execute("""UPDATE chats SET summary=?,through=?,changed=unixepoch('subsec'),
                       title=CASE WHEN through=0 AND NOT EXISTS(SELECT 1 FROM turns WHERE chat=?)
                       THEN ? ELSE title END WHERE id=?""", (summary, through, chat, q[:65], chat))
            # The chat reservation prevents imports/removals during a request.
            attachments = [r[0] for r in db.execute("SELECT id FROM docs WHERE chat=? ORDER BY rowid", (chat,))]
            db.execute("INSERT INTO turns(chat,question,answer,sources,mode,steps,attachments) VALUES(?,?,?,?,?,?,?)",
                       (chat, q, answer, json.dumps(sources), mode, json.dumps(steps), json.dumps(attachments)))

    def remove(self, chat, doc=None):
        with self.db() as db:
            collections = [r[0] for r in db.execute(
                "SELECT collection FROM docs WHERE chat=? AND (? IS NULL OR id=?)", (chat, doc, doc))]
            if doc is not None and not collections:
                raise KeyError("File not found")
            db.execute("DELETE FROM chunks WHERE chat=? AND (? IS NULL OR doc=?)", (chat, doc, doc))
            if doc is not None:
                db.execute("DELETE FROM docs WHERE chat=? AND id=?", (chat, doc))
                db.execute("DELETE FROM turns WHERE chat=?", (chat,))
                db.execute("UPDATE chats SET title='New chat', summary='',through=0 WHERE id=?", (chat,))
            else:
                db.execute("DELETE FROM chats WHERE id=?", (chat,))
        with self.lock:
            for key in list(self.cache):
                if key[0] == chat:
                    del self.cache[key]
        for collection in collections:
            self.release(collection)

    def release(self, collection):
        if not collection:
            return
        with self.lock, self.db() as db:
            if not db.execute("SELECT 1 FROM docs WHERE collection=?", (collection,)).fetchone():
                if self.vectors.collection_exists(collection):
                    self.vectors.delete_collection(collection)

    def has(self, chat, digest):
        with self.db() as db:
            return bool(db.execute("SELECT 1 FROM docs WHERE chat=? AND digest=?", (chat, digest)).fetchone())

    def add(self, chat, name, digest, pages, tables=(), *, policy=False):
        doc = uuid4().hex
        with self.db() as db:
            db.execute("""INSERT INTO docs(id,chat,name,digest,pages,count,scans,policy)
                        VALUES(?,?,?,?,?,?,?,?)""",
                       (doc, chat, name, digest, json.dumps(pages, ensure_ascii=False), len(pages),
                        sum(m == "OCR" for _, m, _ in pages), policy))
            db.executemany("INSERT INTO sheets VALUES(?,?,?)",
                           ((doc, sheet, json.dumps(rows, ensure_ascii=False)) for sheet, rows in tables))
            db.executemany("INSERT INTO chunks VALUES(?,?,?,?,?,?)",
                           ((body, chat, doc, page, method, uuid4().hex)
                            for page, method, body, _ in chunk(pages)))
            db.execute("""UPDATE chats SET changed=unixepoch('subsec'),
                       title=CASE WHEN title='New chat' THEN ? ELSE title END WHERE id=?""",
                       (name, chat))

    def policy_pages(self, digest):
        with self.db() as db:
            row = db.execute("SELECT pages FROM docs WHERE policy=1 AND digest=? LIMIT 1", (digest,)).fetchone()
            return json.loads(row[0]) if row else None

    def reuse_policy(self, chat, doc, digest, model):
        # Keep chat-specific document IDs and FTS rows, share only immutable vectors.
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            source = db.execute("""SELECT id,collection FROM docs WHERE policy=1 AND digest=?
                                   AND model=? AND collection!='' LIMIT 1""", (digest, model)).fetchone()
            if not source:
                return False
            db.execute("DELETE FROM chunks WHERE doc=?", (doc,))
            db.execute("""INSERT INTO chunks SELECT body,?,?,page,method,point FROM chunks
                          WHERE doc=?""", (chat, doc, source["id"]))
            db.execute("UPDATE docs SET model=?,collection=? WHERE id=?", (model, source["collection"], doc))
            return True

    def index(self, chat, model, progress):
        with self.db() as db:
            pending = db.execute("SELECT id,collection,policy,digest FROM docs WHERE chat=? AND model!=?",
                                 (chat, model)).fetchall()
        for position, (doc, old, policy, digest) in enumerate(pending, 1):
            progress(f"Indexing file {position} of {len(pending)}")
            if policy:
                with self.policy_index:
                    if not self.reuse_policy(chat, doc, digest, model):
                        self.build_vectors(chat, doc, model)
            else:
                self.build_vectors(chat, doc, model)
            self.release(old)

    def build_vectors(self, chat, doc, model):
        with self.db() as db:
            pages = json.loads(db.execute("SELECT pages FROM docs WHERE id=?", (doc,)).fetchone()[0])
        rows, points = [], []
        for page, method, body, vector in chunk(pages, lambda ts: self.models.embed(model, ts)):
            point = uuid4().hex
            rows.append((body, chat, doc, page, method, point))
            points.append(models.PointStruct(id=point, vector=vector))
        # Publish the new collection only after all vectors have been written.
        name = "doc_" + uuid4().hex
        try:
            with self.lock:
                self.vectors.create_collection(name, vectors_config=models.VectorParams(
                    size=len(points[0].vector), distance=models.Distance.COSINE))
                self.vectors.upsert(name, points)
            with self.db() as db:
                db.execute("DELETE FROM chunks WHERE doc=?", (doc,))
                db.executemany("INSERT INTO chunks VALUES(?,?,?,?,?,?)", rows)
                db.execute("UPDATE docs SET model=?,collection=? WHERE id=?", (model, name, doc))
        except Exception:
            with self.lock:
                self.vectors.delete_collection(name)
            raise

    def query_vector(self, chat, model, query):
        key = (chat, model, sha256(query.encode()).digest())
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
        vec = self.models.embed(model, [query])[0].tolist()
        with self.lock:
            self.cache[key] = vec
            if len(self.cache) > 128:
                self.cache.popitem(last=False)
        return vec

    def search(self, chat, query, model="", overview=False, limit=10):
        terms = words(query)
        ranks, scores = {}, {}
        with self.db() as db:
            if terms:
                expr = " OR ".join(f'"{w}"' for w in terms)
                matches = db.execute("""SELECT point FROM chunks WHERE chunks MATCH ? AND chat=?
                                      ORDER BY rank LIMIT 24""", (expr, chat))
                ranks.update((r[0], 1/(20+i)) for i, r in enumerate(matches))
            if model:
                vec = self.query_vector(chat, model, query)
                cols = db.execute("SELECT collection FROM docs WHERE chat=? AND model=?", (chat, model))
                with self.lock:
                    for col, in cols:
                        hits = self.vectors.query_points(col, query=vec, limit=12).points
                        scores.update((str(p.id).replace("-", ""), p.score) for p in hits if p.score > 0.22)
                for i, point in enumerate(sorted(scores, key=scores.get, reverse=True)[:24]):
                    ranks[point] = ranks.get(point, 0) + 1/(20+i)
            if overview:
                for doc, in db.execute("SELECT id FROM docs WHERE chat=? ORDER BY rowid LIMIT 8", (chat,)):
                    ids = [r[0] for r in db.execute("SELECT point FROM chunks WHERE doc=? ORDER BY rowid", (doc,))]
                    for i, point in enumerate(dict.fromkeys([ids[0], ids[len(ids)//2], ids[-1]])):
                        ranks[point] = ranks.get(point, 0) + 0.15/(i+1)
            best = sorted(ranks, key=ranks.get, reverse=True)[:limit]
            rows = db.execute(f"""SELECT point,body,name,page,method,doc FROM chunks
                              JOIN docs ON doc=docs.id WHERE chunks.chat=? AND point IN
                              ({','.join('?' for _ in best)})""", (chat, *best))
            found = {r["point"]: dict(r, similarity=scores.get(r["point"], 0)) for r in rows}
            return [found[p] for p in best if p in found]
