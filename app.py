import base64
import io
import ipaddress
import os
import re
import sqlite3
import time
import zipfile
import zlib
from pathlib import Path
from urllib.parse import urlparse, urljoin
import requests
from flask import Flask, jsonify, request, Response

app = Flask(__name__)

# 페이지(index.html)의 <meta name="app-version"> 와 함께 올린다.
APP_VERSION = "2026.12.14-r4"

# --- 제작자가 만든 다른 앱 목록 (공용 모듈) ----------------------------------
# 목록은 mini-apps/_shared/dev_app_list.json 한 곳에만 두고, tools/sync_dev_app_list.py 가
# 각 앱 폴더에 dev_app_list.py 로 내려 준다. 이 앱은 그 모듈을 기본값으로 쓰고,
# 📲 앱 설치 창의 '원심무형이 만든 다른 앱' 카드와 /api/load 의 dev_apps 도 여기서 나온다.
# 목록을 바꾸려면 json 을 고치고 --sync 를 돌린 뒤 다시 배포한다.
try:
    from dev_app_list import DEFAULT_DEV_APPS as _DEV_MODULE_APPS
except Exception:  # noqa: BLE001  (모듈이 아직 없는 폴더에서도 그대로 돈다)
    _DEV_MODULE_APPS = [
        {"id": "game-yongho-yuhui", "label": "🎮 용호유희",
         "url": "https://the-way-of-big-fury-prototype.driedgoat8.chatgpt.site/",
         "kind": "game", "order": 1},
        {"id": "mini-app-messenger", "label": "💬 전용 메신저",
         "url": "pickle://mini-app?id=fa4b343f-bd39-4d6a-9f53-b5af814faa72",
         "kind": "mini-app", "order": 2},
        {"id": "mini-app-travel-planner", "label": "✈️ 여행 계획 및 비용",
         "url": "pickle://mini-app?id=cb5ad903-4dd3-49af-a761-adb469ee206b",
         "kind": "mini-app", "order": 3},
        {"id": "mini-app-plan-studio", "label": "📝 기획안 정리소",
         "url": "pickle://mini-app?id=ff4c020e-8b98-4077-a961-9170ee1b75e4",
         "kind": "mini-app", "order": 4},
        {"id": "mini-app-arcade", "label": "🎮 게임 공유 플랫폼",
         "url": "pickle://mini-app?id=d69b7610-8dbd-4e99-a4c8-443155802c20",
         "kind": "mini-app", "order": 5},
    ]

DEV_APPS = [dict(x) for x in _DEV_MODULE_APPS]
SELF_APP_ID = "mini-app-arcade"

DATA_DIR = os.environ.get("DATA_DIR", ".")
DB_PATH = os.path.join(DATA_DIR, "arcade.db")

def get_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS games (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            url TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            creator_id TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            build_mode TEXT NOT NULL DEFAULT 'external',
            build_note TEXT NOT NULL DEFAULT '',
            internal_url TEXT NOT NULL DEFAULT '',
            api_proxy_target TEXT NOT NULL DEFAULT '',
            build_progress INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    existing_cols = {
        r["name"] for r in conn.execute("PRAGMA table_info(games)").fetchall()
    }
    for col, ddl in [
        ("build_mode", "TEXT NOT NULL DEFAULT 'external'"),
        ("build_note", "TEXT NOT NULL DEFAULT ''"),
        ("internal_url", "TEXT NOT NULL DEFAULT ''"),
        ("api_proxy_target", "TEXT NOT NULL DEFAULT ''"),
        ("build_progress", "INTEGER NOT NULL DEFAULT 0"),
    ]:
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE games ADD COLUMN {col} {ddl}")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL,
            reviewer TEXT NOT NULL,
            rating INTEGER NOT NULL,
            comment TEXT NOT NULL,
            reviewer_id TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS game_deletions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            deleted_by TEXT NOT NULL,
            deleter_role TEXT NOT NULL,
            reason TEXT NOT NULL,
            deleted_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS platform_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            game_id INTEGER NOT NULL DEFAULT 0,
            user_id TEXT NOT NULL,
            user_role TEXT NOT NULL DEFAULT 'member',
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reviews_game ON reviews(game_id, id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_events_type ON platform_events(event_type, game_id, user_id)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_meta (
            k TEXT PRIMARY KEY,
            v TEXT NOT NULL DEFAULT ''
        )
        """
    )
    # 사람 수 (방장만 본다). 정상 호출(owner·member)마다 사람별 한 줄씩 남긴다.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_visitors (
            user_id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL DEFAULT '',
            first_seen INTEGER NOT NULL DEFAULT 0,
            last_seen INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.commit()
    return conn

def get_caller():
    user_id = (request.headers.get("X-User") or "").strip()
    role = (request.headers.get("X-User-Role") or "").strip().lower()
    if role not in ("owner", "member"):
        role = "viewer"
    return user_id or "anonymous", role

# --- 사람 수 (방장만 본다) ---------------------------------------------------
def record_visitor(conn, user_id, role, name=""):
    """정상 호출(owner·member)을 사람별 한 줄로 남긴다. 익명(viewer)은 기록하지 않는다."""
    user_id = (user_id or "").strip()
    if not user_id or user_id == "anonymous" or role not in ("owner", "member"):
        return
    now = int(time.time() * 1000)
    try:
        conn.execute(
            "INSERT INTO app_visitors (user_id, name, role, first_seen, last_seen)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET"
            " last_seen = excluded.last_seen,"
            " role = CASE WHEN app_visitors.role = 'owner' THEN 'owner' ELSE excluded.role END,"
            " name = CASE WHEN excluded.name != '' THEN excluded.name ELSE app_visitors.name END",
            (user_id, (name or "").strip()[:24], role, now, now),
        )
        conn.commit()
    except sqlite3.Error:
        pass

def owner_stats(conn):
    """방장 화면에만 내려 줄 사람 수. total_users = 본인 포함, member_users = 본인 외."""
    try:
        rows = conn.execute("SELECT user_id, role FROM app_visitors").fetchall()
    except sqlite3.Error:
        return {"total_users": 0, "member_users": 0}
    members = 0
    for r in rows:
        if (r["role"] or "") == "owner":
            continue
        members += 1
    # 방장 줄이 아직 없으면 본인을 포함한 수로 본다
    return {"total_users": len(rows), "member_users": members}

def seed_app_visitors(conn):
    """처음 한 번: 이미 이 플랫폼을 쓰던 사람(게임 등록자·접속·플레이·리뷰)을 사람 수에 채운다."""
    try:
        row = conn.execute("SELECT v FROM app_meta WHERE k = 'migr_app_visitors'").fetchone()
    except sqlite3.Error:
        row = None
    if row and row["v"] == "1":
        return
    people = set()

    def add(uid):
        uid = (uid or "").strip()
        if uid and uid != "anonymous":
            people.add(uid)

    for r in conn.execute("SELECT creator_id FROM games").fetchall():
        add(r["creator_id"])
    for r in conn.execute("SELECT DISTINCT user_id FROM platform_events").fetchall():
        add(r["user_id"])
    for r in conn.execute("SELECT DISTINCT reviewer_id FROM reviews").fetchall():
        add(r["reviewer_id"])
    now = int(time.time() * 1000)
    for uid in people:
        try:
            conn.execute(
                "INSERT INTO app_visitors (user_id, name, role, first_seen, last_seen)"
                " VALUES (?, '', 'member', ?, ?) ON CONFLICT(user_id) DO NOTHING",
                (uid, now, now),
            )
        except sqlite3.Error:
            pass
    conn.execute(
        "CREATE TABLE IF NOT EXISTS app_meta (k TEXT PRIMARY KEY, v TEXT NOT NULL DEFAULT '')"
    )
    conn.execute(
        "INSERT INTO app_meta (k, v) VALUES ('migr_app_visitors', '1')"
        " ON CONFLICT(k) DO UPDATE SET v = excluded.v"
    )
    conn.commit()

@app.before_request
def _touch_app_visitor():
    """이 앱을 여는 정상 호출마다 그 사람을 사람 수에 남긴다 (익명은 빠진다)."""
    if not request.path.startswith("/api/"):
        return None
    user_id, role = get_caller()
    if not user_id or user_id == "anonymous" or role not in ("owner", "member"):
        return None
    try:
        conn = get_db()
        try:
            record_visitor(conn, user_id, role)
        finally:
            conn.close()
    except Exception:  # noqa: BLE001  (사람 수 기록 때문에 요청을 막지 않는다)
        pass
    return None

def is_valid_http_url(url):
    try:
        p = urlparse(url)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False

def is_private_host(host):
    """안쪽/사설 주소인가 (SSRF 차단). 이름은 그대로 두고 IP만 본다."""
    host = (host or "").strip().lower().strip("[]")
    if not host:
        return True
    if host in ("localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"):
        return True
    if host.endswith((".local", ".localhost", ".internal", ".home.arpa")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not ip.is_global

def safe_proxy_target(base_url, subpath):
    """게임별 통신 대상(base) 안의 상대 경로만 목적지로 삼는다.

    절대 URL(http://, https://, //)이나 내부·사설 IP 로 가는 길을 원천 차단한다.
    돌려주는 값: (목적지 URL, "") 또는 ("", 거절 이유)
    """
    if not is_valid_http_url(base_url):
        return "", "유효하지 않은 외부 URL입니다."
    base = urlparse(base_url)
    if is_private_host(base.hostname):
        return "", "안쪽 주소로는 연결할 수 없습니다."
    path = (subpath or "").strip()
    if not path:
        return base_url, ""
    low = path.lower()
    if "\\" in path or path.startswith("//") or "@" in path:
        return "", "경로에는 주소를 넣을 수 없습니다."
    if re.match(r"^[a-z][a-z0-9+.\-]*:", low):
        return "", "경로에는 주소를 넣을 수 없습니다."
    target = urljoin(base_url.rstrip("/") + "/", path)
    if not is_valid_http_url(target):
        return "", "유효하지 않은 외부 URL입니다."
    got = urlparse(target)
    if got.scheme != base.scheme or (got.hostname or "").lower() != (base.hostname or "").lower():
        return "", "이 게임의 통신 대상 밖으로는 나갈 수 없습니다."
    if (got.port or 0) != (base.port or 0):
        return "", "이 게임의 통신 대상 밖으로는 나갈 수 없습니다."
    if is_private_host(got.hostname):
        return "", "안쪽 주소로는 연결할 수 없습니다."
    return target, ""

def fetch_games_payload(conn, user_id=None, role=None):
    games = [
        dict(g)
        for g in conn.execute(
            """
            SELECT id, title, author, url, description, creator_id, created_at,
                   build_mode, build_note, internal_url, api_proxy_target, build_progress
            FROM games ORDER BY id DESC
            """
        ).fetchall()
    ]
    reviews_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT id, game_id, reviewer, rating, comment, created_at FROM reviews ORDER BY id DESC"
        ).fetchall()
    ]
    by_game = {}
    for r in reviews_rows:
        by_game.setdefault(r["game_id"], []).append(r)

    for g in games:
        revs = by_game.get(g["id"], [])
        g["reviews"] = revs
        g["review_count"] = len(revs)
        g["avg_rating"] = round(sum(r["rating"] for r in revs) / len(revs), 1) if revs else 0.0
        if role == "owner":
            g["can_delete"] = True
        elif user_id and g.get("creator_id") == user_id:
            g["can_delete"] = True
        else:
            g["can_delete"] = False
        g["can_edit_url"] = bool(user_id and user_id != "anonymous" and g.get("creator_id") == user_id)
    return games

def fetch_deletions_payload(conn):
    try:
        rows = conn.execute(
            "SELECT id, game_id, title, author, deleted_by, deleter_role, reason, deleted_at FROM game_deletions ORDER BY id DESC LIMIT 30"
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []

def fetch_stats_payload(conn):
    try:
        visitors = conn.execute(
            "SELECT COUNT(DISTINCT user_id) AS u, COUNT(*) AS c FROM platform_events WHERE event_type = 'visit'"
        ).fetchone()
        players = conn.execute(
            "SELECT COUNT(DISTINCT user_id) AS u, COUNT(*) AS c FROM platform_events WHERE event_type = 'play'"
        ).fetchone()
        creators = conn.execute(
            "SELECT COUNT(DISTINCT creator_id) AS u, COUNT(*) AS c FROM games"
        ).fetchone()
        deleters = conn.execute(
            "SELECT COUNT(DISTINCT deleted_by) AS u, COUNT(*) AS c FROM game_deletions"
        ).fetchone()
        per_game_rows = conn.execute(
            "SELECT game_id, COUNT(DISTINCT user_id) AS u, COUNT(*) AS c FROM platform_events WHERE event_type = 'play' AND game_id > 0 GROUP BY game_id"
        ).fetchall()
        per_game = {
            str(r["game_id"]): {"players": r["u"] or 0, "plays": r["c"] or 0}
            for r in per_game_rows
        }
        return {
            "platform_visitors": (visitors["u"] if visitors else 0) or 0,
            "platform_visits": (visitors["c"] if visitors else 0) or 0,
            "total_players": (players["u"] if players else 0) or 0,
            "total_plays": (players["c"] if players else 0) or 0,
            "game_creators": (creators["u"] if creators else 0) or 0,
            "total_games": (creators["c"] if creators else 0) or 0,
            "game_deleters": (deleters["u"] if deleters else 0) or 0,
            "total_deletions": (deleters["c"] if deleters else 0) or 0,
            "per_game": per_game,
        }
    except Exception:
        return {
            "platform_visitors": 0,
            "platform_visits": 0,
            "total_players": 0,
            "total_plays": 0,
            "game_creators": 0,
            "total_games": 0,
            "game_deleters": 0,
            "total_deletions": 0,
            "per_game": {},
        }

@app.get("/api/load")
def load():
    conn = get_db()
    try:
        games = fetch_games_payload(conn, None, "viewer")
        deletions = fetch_deletions_payload(conn)
        stats = fetch_stats_payload(conn)
        return jsonify(
            ok=True, role="viewer", app_version=APP_VERSION,
            games=games, deletions=deletions, stats=stats,
            dev_apps=DEV_APPS,
        )
    finally:
        conn.close()

@app.get("/api/games")
def list_games():
    user_id, role = get_caller()
    conn = get_db()
    try:
        if user_id and user_id != "anonymous" and role in ("owner", "member"):
            now = int(time.time() * 1000)
            last = conn.execute(
                "SELECT created_at FROM platform_events WHERE event_type = 'visit' AND user_id = ? ORDER BY id DESC LIMIT 1",
                (user_id,),
            ).fetchone()
            if not last or (now - last["created_at"]) > 30 * 60 * 1000:
                conn.execute(
                    "INSERT INTO platform_events (event_type, game_id, user_id, user_role, created_at) VALUES ('visit', 0, ?, ?, ?)",
                    (user_id, role, now),
                )
                conn.commit()
        games = fetch_games_payload(conn, user_id, role)
        deletions = fetch_deletions_payload(conn)
        stats = fetch_stats_payload(conn)
        if role == "owner":
            # 사람 수는 방장에게만. seed 는 방장 신원을 아는 이 순간에만 돌린다.
            try:
                seed_app_visitors(conn)
            except sqlite3.Error:
                pass
            record_visitor(conn, user_id, role)
        return jsonify(
            ok=True,
            role=role,
            user_id=user_id,
            admin_name="박영규",
            app_version=APP_VERSION,
            games=games,
            deletions=deletions,
            stats=stats,
            # 사람 수는 방장에게만 나간다 (다른 응답에는 이 열쇠 자체가 없다)
            **({"owner_stats": owner_stats(conn)} if role == "owner" else {}),
            dev_apps=DEV_APPS,
        )
    finally:
        conn.close()

@app.post("/api/track")
def track_event():
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    event_type = (body.get("event_type") or "play").strip().lower()
    if event_type not in ("visit", "play"):
        event_type = "play"
    try:
        game_id = int(body.get("game_id") or 0)
    except Exception:
        game_id = 0
    now = int(time.time() * 1000)
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO platform_events (event_type, game_id, user_id, user_role, created_at) VALUES (?, ?, ?, ?, ?)",
            (event_type, game_id, user_id, role, now),
        )
        conn.commit()
        return jsonify(ok=True, stats=fetch_stats_payload(conn))
    finally:
        conn.close()

@app.post("/api/games")
def create_game():
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    title = (body.get("title") or "").strip()[:60]
    author = (body.get("author") or "").strip()[:30]
    url = (body.get("url") or "").strip()
    description = (body.get("description") or "").strip()[:400]

    if not title or not author or not url:
        return jsonify(ok=False, error="게임 제목, 만든이, 링크를 모두 입력해 주세요."), 400
    if not is_valid_http_url(url):
        return jsonify(ok=False, error="링크는 http:// 또는 https:// 로 시작해야 합니다."), 400

    now = int(time.time() * 1000)
    conn = get_db()
    try:
        conn.execute(
            """
            INSERT INTO games (title, author, url, description, creator_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (title, author, url, description, user_id, now),
        )
        conn.commit()
        return jsonify(
            ok=True,
            games=fetch_games_payload(conn, user_id, role),
            deletions=fetch_deletions_payload(conn),
        )
    finally:
        conn.close()

@app.post("/api/reviews")
def create_review():
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    game_id = body.get("game_id")
    reviewer = (body.get("reviewer") or "").strip()[:30]
    comment = (body.get("comment") or "").strip()[:400]
    try:
        rating = int(body.get("rating", 5))
    except Exception:
        rating = 5
    rating = max(1, min(5, rating))

    if not game_id or not reviewer or not comment:
        return jsonify(ok=False, error="작성자 이름과 리뷰 소감을 입력해 주세요."), 400

    now = int(time.time() * 1000)
    conn = get_db()
    try:
        exists = conn.execute("SELECT id FROM games WHERE id = ?", (game_id,)).fetchone()
        if not exists:
            return jsonify(ok=False, error="해당 게임을 찾을 수 없습니다."), 404
        conn.execute(
            """
            INSERT INTO reviews (game_id, reviewer, rating, comment, reviewer_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (game_id, reviewer, rating, comment, user_id, now),
        )
        conn.commit()
        return jsonify(
            ok=True,
            games=fetch_games_payload(conn, user_id, role),
            deletions=fetch_deletions_payload(conn),
        )
    finally:
        conn.close()

@app.delete("/api/games/<int:game_id>")
def delete_game(game_id):
    user_id, role = get_caller()
    body = request.get_json(silent=True) or {}
    reason = (body.get("reason") or request.args.get("reason") or "").strip()[:200]
    deleter_name = (body.get("deleter_name") or request.args.get("deleter_name") or "").strip()[:30]

    if not reason:
        return jsonify(ok=False, error="삭제 사유를 입력해 주세요."), 400

    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT id, title, author, creator_id FROM games WHERE id = ?", (game_id,)
        ).fetchone()
        if not existing:
            return jsonify(ok=False, error="해당 게임을 찾을 수 없습니다."), 404

        is_owner = (role == "owner")
        is_creator = (existing["creator_id"] == user_id)
        if not (is_owner or is_creator):
            return jsonify(ok=False, error="삭제 권한은 관리자(박영규) 또는 해당 게임을 등록한 사람에게만 있습니다."), 403

        now = int(time.time() * 1000)
        who = deleter_name or ("관리자(박영규)" if is_owner else f"등록자({existing['author']})")
        conn.execute(
            """
            INSERT INTO game_deletions (game_id, title, author, deleted_by, deleter_role, reason, deleted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (game_id, existing["title"], existing["author"], who, role, reason, now),
        )
        conn.execute("DELETE FROM reviews WHERE game_id = ?", (game_id,))
        conn.execute("DELETE FROM games WHERE id = ?", (game_id,))
        conn.commit()
        return jsonify(
            ok=True,
            games=fetch_games_payload(conn, user_id, role),
            deletions=fetch_deletions_payload(conn),
        )
    finally:
        conn.close()

@app.post("/api/games/<int:game_id>/url")
def update_game_url(game_id):
    user_id, role = get_caller()
    if role == "viewer" or not user_id or user_id == "anonymous":
        return jsonify(ok=False, error="참여 권한이 필요합니다."), 403
    body = request.get_json(silent=True) or {}
    new_url = (body.get("url") or "").strip()
    if not is_valid_http_url(new_url):
        return jsonify(ok=False, error="주소는 http:// 또는 https:// 로 시작해야 합니다."), 400

    conn = get_db()
    try:
        row = conn.execute("SELECT id, creator_id FROM games WHERE id = ?", (game_id,)).fetchone()
        if not row:
            return jsonify(ok=False, error="해당 게임을 찾을 수 없습니다."), 404
        if row["creator_id"] != user_id:
            return jsonify(ok=False, error="게임 주소 변경은 등록한 사람 본인만 가능합니다."), 403
        conn.execute("UPDATE games SET url = ? WHERE id = ?", (new_url, game_id))
        conn.commit()
        return jsonify(
            ok=True,
            games=fetch_games_payload(conn, user_id, role),
            deletions=fetch_deletions_payload(conn),
        )
    finally:
        conn.close()

@app.post("/api/games/<int:game_id>/build")
def update_game_build(game_id):
    user_id, role = get_caller()
    if role != "owner":
        return jsonify(ok=False, error="빌드 상태 변경은 관리자(박영규)만 가능합니다."), 403
    body = request.get_json(silent=True) or {}
    build_mode = (body.get("build_mode") or "external").strip()[:30]
    if build_mode not in ("external", "checking", "building", "embedded", "external_only"):
        build_mode = "external"
    build_note = (body.get("build_note") or "").strip()[:300]
    internal_url = (body.get("internal_url") or "").strip()[:200]
    api_proxy_target = (body.get("api_proxy_target") or "").strip()[:300]
    try:
        build_progress = int(body.get("build_progress", 100 if build_mode == "embedded" else 0))
    except Exception:
        build_progress = 0
    build_progress = max(0, min(100, build_progress))
    if api_proxy_target and not is_valid_http_url(api_proxy_target):
        return jsonify(ok=False, error="프록시 대상 URL은 http:// 또는 https:// 이어야 합니다."), 400

    conn = get_db()
    try:
        exists = conn.execute("SELECT id FROM games WHERE id = ?", (game_id,)).fetchone()
        if not exists:
            return jsonify(ok=False, error="해당 게임을 찾을 수 없습니다."), 404
        conn.execute(
            """
            UPDATE games
            SET build_mode = ?, build_note = ?, internal_url = ?, api_proxy_target = ?, build_progress = ?
            WHERE id = ?
            """,
            (build_mode, build_note, internal_url, api_proxy_target, build_progress, game_id),
        )
        conn.commit()
        return jsonify(
            ok=True,
            games=fetch_games_payload(conn, user_id, role),
            deletions=fetch_deletions_payload(conn),
        )
    finally:
        conn.close()

@app.route("/api/proxy/<int:game_id>", methods=["GET", "POST", "PUT", "DELETE"])
def proxy_game_api(game_id):
    # ① 이 플랫폼을 함께 쓰는 사람(owner·member)만 프록시를 쓸 수 있다. 익명·보기 전용은 막는다.
    user_id, role = get_caller()
    if not user_id or user_id == "anonymous" or role not in ("owner", "member"):
        return jsonify(ok=False, error="이 플랫폼을 함께 쓰는 사람만 쓸 수 있어요."), 403
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT api_proxy_target FROM games WHERE id = ?", (game_id,)
        ).fetchone()
    finally:
        conn.close()
    if not row or not row["api_proxy_target"]:
        return jsonify(ok=False, error="이 게임에 설정된 외부 통신 대상이 없습니다."), 404

    # ② 목적지는 그 게임의 통신 대상 안의 상대 경로만 — 절대 URL·내부망으로는 가지 않는다.
    target_url, why = safe_proxy_target(row["api_proxy_target"], request.args.get("path") or "")
    if not target_url:
        return jsonify(ok=False, error=why or "유효하지 않은 외부 URL입니다."), 400

    try:
        resp = requests.request(
            method=request.method,
            url=target_url,
            json=request.get_json(silent=True) if request.method in ("POST", "PUT") else None,
            timeout=8,
            allow_redirects=False,
        )
        content_type = resp.headers.get("Content-Type", "application/json")
        return resp.text[:180000], resp.status_code, {"Content-Type": content_type}
    except Exception as exc:
        return jsonify(ok=False, error=f"외부 통신 오류: {exc}"), 502

@app.delete("/api/reviews/<int:review_id>")
def delete_review(review_id):
    user_id, role = get_caller()
    if role != "owner":
        return jsonify(ok=False, error="삭제 권한은 관리자(박영규)에게만 있습니다."), 403
    conn = get_db()
    try:
        conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        conn.commit()
        return jsonify(
            ok=True,
            games=fetch_games_payload(conn, user_id, role),
            deletions=fetch_deletions_payload(conn),
        )
    finally:
        conn.close()

# --- 설치 파일(.zip) --------------------------------------------------------
# 이 미니앱의 소스(index.html · app.py · qr.js · dev_app_list.py · README.md)를 zip 한 개로 담아 준다.
# 받은 사람이 자기 피클 채팅에 이 파일을 올리면 같은 플랫폼을 자기 계정에 다시 만든다.
#
# 이 플랫폼은 백엔드 실행 폴더에 app.py(와 다른 .py)만 넣고 페이지·그림은 넣지 않는다.
# 그래서 ① 실행 폴더에 원본이 있으면 그것을 담고(로컬·시험 환경),
#           ② 없으면 bundle_source.py 에 담아 둔 배포본 사본(base64(zlib))으로 담는다.
# 사본은 tools/build_gah_bundle_source.py 가 만들며, 페이지를 고치면 다시 돌린다.
BUNDLE_NAME = "game-arcade-hub.zip"
BUNDLE_PAGE = "index.html"
# bundle_source.py 도 상자에 넣는다. 그래야 이 .zip 으로 새로 만든 사본도 자기 설치 파일을
# 다시 만들어 다른 사람에게 내려 줄 수 있다(사본의 실행 폴더에는 페이지가 없다).
BUNDLE_FILES = (BUNDLE_PAGE, "app.py", "qr.js", "dev_app_list.py", "bundle_source.py")
BUNDLE_DIRS = ()
# 게임·리뷰가 든 DB, 캐시, 시험 코드, 숨김 파일은 절대 상자에 넣지 않는다.
BUNDLE_SKIP_DIRS = ("__pycache__", "tests", "test")
BUNDLE_SKIP_EXT = (
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite",
    ".sqlite3",
    ".pyc",
    ".pyo",
)

try:  # 배포본에 담아 둔 페이지·스크립트 사본 (없으면 실행 폴더의 원본만 쓴다)
    import bundle_source
except Exception:  # noqa: BLE001
    bundle_source = None

def bundle_allowed(rel_path):
    """상자에 넣어도 되는 파일인가. (숨김·DB·캐시·시험 폴더 제외)"""
    for part in rel_path.replace("\\", "/").split("/"):
        if not part or part.startswith("."):
            return False
        if part in BUNDLE_SKIP_DIRS:
            return False
    return not rel_path.lower().endswith(BUNDLE_SKIP_EXT)

def bundle_files_from_disk(root):
    """실행 폴더에 있는 원본들. (이름 → 절대 경로)"""
    out = []
    for name in BUNDLE_FILES:
        path = root / name
        if path.is_file() and bundle_allowed(name):
            out.append((name, str(path)))
    for folder in BUNDLE_DIRS:
        base = root / folder
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if bundle_allowed(rel) and rel != "bundle_source.py":
                out.append((rel, str(path)))
    return out

def bundle_bytes_from_source():
    """bundle_source.py 에 담아 둔 사본. (이름 → 바이트)"""
    out = {}
    if bundle_source is None:
        return out
    for name, entry in getattr(bundle_source, "FILES", {}).items():
        if not bundle_allowed(name):
            continue
        try:
            out[name] = zlib.decompress(base64.b64decode(entry["z"]))
        except Exception:  # noqa: BLE001
            continue
    return out

def bundle_zip_info(name):
    """같은 원본이면 같은 바이트가 나오도록 시각을 고정한다."""
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    return info

@app.get("/api/bundle")
def bundle():
    """설치 파일(.zip) — 이 미니앱의 페이지·서버 코드·스크립트를 그대로 담는다."""
    root = Path(__file__).resolve().parent
    buf = io.BytesIO()
    written = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for name, path in bundle_files_from_disk(root):
            with open(path, "rb") as fh:
                data = fh.read()
            zf.writestr(bundle_zip_info(name), data,
                        compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
            written.append(name)
        # 실행 폴더에 없는 것(페이지·qr.js)은 배포본에 담아 둔 사본으로 채운다
        for name, data in sorted(bundle_bytes_from_source().items()):
            if name in written:
                continue
            zf.writestr(bundle_zip_info(name), data,
                        compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
            written.append(name)
    if BUNDLE_PAGE not in written or "app.py" not in written:
        return jsonify(ok=False, error="설치 파일로 담을 원본을 찾지 못했어요."), 500
    payload = buf.getvalue()
    if len(payload) > 192 * 1024:
        return jsonify(ok=False, error="설치 파일이 너무 커서 담을 수 없어요."), 500
    return Response(
        payload,
        mimetype="application/zip",
        headers={
            "Content-Disposition": "attachment; filename=%s" % BUNDLE_NAME,
            "Cache-Control": "no-store",
        },
    )
