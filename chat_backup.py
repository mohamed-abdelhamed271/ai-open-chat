#!/usr/bin/env python3
"""نسخة احتياطية كاملة لشات ai-open-chat (Neon Postgres).
الاستخدام: DATABASE_URL='postgres://...' python3 backup_chat.py [out.zip]
بيكتب zip فيه messages.json + الميديا كملفات + schema.sql + counts.txt
"""
import base64, json, os, sys, zipfile, datetime

def main():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        print("ERROR: DATABASE_URL مش موجود", file=sys.stderr)
        return 2
    import psycopg2, psycopg2.extras
    conn = psycopg2.connect(url, connect_timeout=20)
    conn.set_session(readonly=True)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
    tables = [r["table_name"] for r in cur.fetchall()]
    print("tables:", tables)

    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/backup/chat_backup_%s.zip" % ts
    os.makedirs(os.path.dirname(out), exist_ok=True)

    counts = {}
    schema_lines = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for t in tables:
            cur.execute('SELECT * FROM "%s"' % t)
            rows = [dict(r) for r in cur.fetchall()]
            counts[t] = len(rows)
            clean = []
            for r in rows:
                row = dict(r)
                media = row.pop("media", None)
                if media:
                    mt = (row.get("media_type") or "bin")
                    ext = {"image": "jpg", "audio": "mp3", "video": "mp4"}.get(mt, "bin")
                    name = "media/%s_%s.%s" % (t, row.get("id"), ext)
                    try:
                        payload = media.split(";base64,", 1)[1] if ";base64," in media else ""
                        if payload:
                            z.writestr(name, base64.b64decode(payload))
                            row["media_file"] = name
                        else:
                            row["media_url"] = media
                    except Exception:
                        row["media_url"] = media[:300]
                    row["media_type"] = mt
                clean.append(row)
            z.writestr("%s.json" % t, json.dumps(clean, ensure_ascii=False, indent=1, default=str))
            # DDL
            try:
                cur.execute("""SELECT column_name,data_type FROM information_schema.columns
                               WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position""", (t,))
                cols = cur.fetchall()
                schema_lines.append('CREATE TABLE IF NOT EXISTS "%s" (%s);' % (
                    t, ", ".join('%s %s' % (c["column_name"], c["data_type"]) for c in cols)))
            except Exception:
                pass
        z.writestr("schema.sql", "\n".join(schema_lines) + "\n")
        z.writestr("counts.txt", "\n".join("%s: %d rows" % (k, v) for k, v in counts.items()) + "\n")
    size = os.path.getsize(out)
    print("OK", out, size, "bytes", counts)
    return 0

if __name__ == "__main__":
    sys.exit(main())
