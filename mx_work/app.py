import os
import re
import secrets
import shutil
import tempfile
import zipfile
import csv
import json
from collections import defaultdict
from datetime import datetime
from io import BytesIO
from pathlib import Path

import psycopg
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from dotenv import dotenv_values, load_dotenv
from flask import (
    Flask,
    abort,
    g,
    jsonify,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from psycopg.rows import dict_row

from .catalog_thumbnails import catalog_thumbnail_path


APP_DIR = Path(__file__).resolve().parent
load_dotenv(APP_DIR / ".env")

DEFAULT_WORK_DIR = Path(
    r"C:\OneDrive--MEInc\OneDrive\0000 - Montessori Online\work"
)
DEFAULT_CATALOG_DIR = DEFAULT_WORK_DIR / "catalog"
FLIST_HEADER = """[FileList-PC]
Items={items}
Printer="Brother MFC-L5800DW series"
PrinterSettings=<>
d4hUBQAAjHhsAHja7VTNbtNAEP6SRqiCA4gzB8Q9Eq0CLcc4TqpUcRzZDu2Bi0kmyYqN11qvq7aI9+AJeAEeAVehifgxBvAtxaRIkBCiCN8q/XMznw7s3/jABYGDhsItceI
MMIAXUzwDKd4yhbigvaq8St+K+yj1Tm48wnXncFHtFto4fNdc7ikvI/LZnzZPiBrwnmOzcf4e7T2ZJv9HpWvxNk47e3zwvF0/oSUV51HwPvDDz8F2sND7OLuR/+Pfwl/
dON8eGmUnXv1Ab603uKI9XKEHuulh4C9S22AE1q7HB3z7b+gdkpbwKrqNr4Tcnwf0u7r7jmr7h0jjouydoEq0K+dSUXLwiEZpuFkgnmhrFRei2Sp8uymFMx0Tu4sL8Wm
6lYwGWbZMEFslRQud8rQGSdZ0h9nCOtSyzWm8XSIgdHGRmYpiExhkEhldN3Q49KLY8Zcy8yqwqXinCrWOLN5uVGLys/VuRPEoxHOzevpvOxrHZpFvWXOamAKp9a1qSt9
w1MhYcZV71YTcguLJk+i1hsXGOfMtskV2JmpnFhMjd3murElciW2kvGWOuLV6jvxgtnJsW/ILcSnyChtml9JsyXPpDGR0q9/NwxsqkXKTG15bN4hNpRVXmv3m/v+Afyj
4GUvjH71Zr4B
<eos>

"""
TEACHERS = ("Tara", "Andla", "Syed")
DEFAULT_TEACHER = "Andla"


def configured_database_url():
    configured = os.environ.get("DATABASE_URL")
    if configured:
        return configured
    for candidate in (
        APP_DIR.parent.parent / "InPerson" / ".env",
        APP_DIR.parent.parent / "mx_app" / ".env",
    ):
        if candidate.is_file():
            value = dotenv_values(candidate).get("DATABASE_URL")
            if value:
                return value
    return None


def current_teacher():
    teacher = session.get("teacher")
    return teacher if teacher in TEACHERS else DEFAULT_TEACHER


class ConfigurationError(RuntimeError):
    pass


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE_URL=os.environ.get("CATALOG_DATABASE_URL")
        or configured_database_url(),
        CATALOG_DIR=os.environ.get("CATALOG_DIR", str(DEFAULT_CATALOG_DIR)),
        PRINT_CATALOG_DIR=os.environ.get(
            "PRINT_CATALOG_DIR", os.environ.get("CATALOG_DIR", str(DEFAULT_CATALOG_DIR))
        ),
        ALLOW_CATALOG_DELETE=os.environ.get(
            "ALLOW_CATALOG_DELETE", "true"
        ).casefold()
        in ("1", "true", "yes", "on"),
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        CATALOG_MANAGER_TOKEN=os.environ.get("ADMIN_TOKEN"),
    )
    if test_config:
        app.config.update(test_config)

    app.before_request(check_csrf)
    app.teardown_appcontext(close_db)
    register_routes(app)

    @app.errorhandler(psycopg.OperationalError)
    def database_unavailable(error):
        app.logger.error("Database unavailable: %s", error)
        return render_template("error.html", message="The worksheet database is unavailable."), 503

    @app.errorhandler(psycopg.errors.UndefinedTable)
    def worksheet_table_missing(error):
        app.logger.error("Worksheet table missing: %s", error)
        return (
            render_template(
                "error.html",
                message="A required catalog database table could not be found.",
            ),
            503,
        )

    @app.errorhandler(ConfigurationError)
    def configuration_missing(error):
        app.logger.error("Application configuration missing: %s", error)
        return (
            render_template(
                "error.html",
                message="The application database connection is not configured.",
            ),
            503,
        )

    @app.template_global()
    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(24)
        return session["csrf"]

    @app.template_global()
    def selected_teacher():
        return current_teacher()

    @app.template_global()
    def teacher_options():
        return TEACHERS

    return app


def get_db():
    if "db" not in g:
        database_url = g.get("database_url") or (
            __import__("flask").current_app.config.get("DATABASE_URL")
        )
        if not database_url:
            raise ConfigurationError("DATABASE_URL is not configured")
        g.db = psycopg.connect(
            database_url,
            connect_timeout=10,
            row_factory=dict_row,
        )
    return g.db


def close_db(_error):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def check_csrf():
    required_token = __import__("flask").current_app.config.get(
        "CATALOG_MANAGER_TOKEN"
    )
    if required_token:
        submitted_token = (
            request.args.get("token")
            or request.headers.get("Authorization", "").replace("Bearer ", "").strip()
            or session.get("catalog_manager_token")
        )
        if not submitted_token or not secrets.compare_digest(
            submitted_token, required_token
        ):
            abort(401, description="Catalog manager access requires a valid admin token.")
        session["catalog_manager_token"] = submitted_token
    if request.method == "POST":
        submitted = request.headers.get("X-CSRF-Token", "")
        expected = session.get("csrf", "")
        if not expected or not secrets.compare_digest(submitted, expected):
            abort(400, description="Invalid request token. Reload the page and try again.")


def catalog_summary():
    rows = get_db().execute(
        """
        SELECT files.subject_folder,
               COUNT(*) AS worksheet_count,
               COUNT(DISTINCT classifications.topic) AS topic_count
        FROM work.pdf_files AS files
        JOIN work.pdf_classifications AS classifications
          ON classifications.pdf_id = files.pdf_id
        GROUP BY files.subject_folder
        """
    ).fetchall()
    by_subject = {row["subject_folder"]: row for row in rows}
    subjects = []
    for slug, name in (("english", "English"), ("math", "Math")):
        row = by_subject.get(slug, {})
        subjects.append(
            {
                "slug": slug,
                "name": name,
                "topic_count": row.get("topic_count", 0),
                "worksheet_count": row.get("worksheet_count", 0),
            }
        )
    return {
        "subjects": subjects,
        "worksheet_count": sum(item["worksheet_count"] for item in subjects),
        "topic_count": sum(item["topic_count"] for item in subjects),
    }


def catalog_hierarchy(subject_slug):
    if subject_slug not in ("english", "math"):
        abort(404)
    rows = get_db().execute(
        """
        SELECT files.pdf_id, files.filename, files.flag,
               classifications.topic, classifications.subtopic,
               classifications.worksheet_name,
               classifications.topic_sequence,
               classifications.subtopic_sequence,
               classifications.worksheet_sequence
        FROM work.pdf_files AS files
        JOIN work.pdf_classifications AS classifications
          ON classifications.pdf_id = files.pdf_id
        WHERE files.subject_folder = %s
        ORDER BY classifications.topic_sequence, classifications.topic,
                 classifications.subtopic_sequence, classifications.subtopic NULLS FIRST,
                 classifications.worksheet_sequence,
                 classifications.worksheet_name, files.pdf_id
        """,
        (subject_slug,),
    ).fetchall()
    topics = []
    topic_lookup = {}
    for row in rows:
        topic_key = row["topic"].casefold()
        if topic_key not in topic_lookup:
            topic = {
                "name": row["topic"],
                "sequence": row["topic_sequence"],
                "worksheet_count": 0,
                "subtopics": [],
            }
            topics.append(topic)
            topic_lookup[topic_key] = topic
        topic = topic_lookup[topic_key]
        subtopic_key = (row["subtopic"] or "").casefold()
        subtopic_lookup = {
            (item["name"] or "").casefold(): item
            for item in topic["subtopics"]
        }
        subtopic = subtopic_lookup.get(subtopic_key)
        if subtopic is None:
            subtopic = {
                "name": row["subtopic"],
                "sequence": row["subtopic_sequence"],
                "worksheets": [],
            }
            topic["subtopics"].append(subtopic)
        subtopic["worksheets"].append(
            {
                "pdf_id": row["pdf_id"],
                "name": row["worksheet_name"],
                "filename": row["filename"],
                "sequence": row["worksheet_sequence"],
                "flag": row["flag"],
            }
        )
        topic["worksheet_count"] += 1
    return topics


def catalog_file_record(pdf_id):
    row = get_db().execute(
        """
        SELECT pdf_id, subject_folder, filename
        FROM work.pdf_files
        WHERE pdf_id = %s
        """,
        (pdf_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return row


def catalog_file_path(row):
    root = Path(__import__("flask").current_app.config["CATALOG_DIR"]).resolve()
    filename = row["filename"]
    if Path(filename).name != filename:
        abort(404)
    path = (root / row["subject_folder"] / filename).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        abort(404)
    return path


def catalog_thumbnail_file_path(row):
    root = Path(__import__("flask").current_app.config["CATALOG_DIR"]).resolve()
    path = catalog_thumbnail_path(root, row["subject_folder"], row["pdf_id"]).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        abort(404)
    return path


def save_catalog_organization(subject_slug, organization):
    if subject_slug not in ("english", "math"):
        raise ValueError("Select a valid subject.")
    if not isinstance(organization, list) or not organization:
        raise ValueError("The catalog organization cannot be empty.")

    rows = []
    topic_keys = set()
    for topic_position, topic in enumerate(organization, start=1):
        if not isinstance(topic, dict):
            raise ValueError("Each topic must be an object.")
        topic_name = topic.get("name")
        subtopics = topic.get("subtopics")
        if not isinstance(topic_name, str) or not topic_name.strip():
            raise ValueError("Topic names cannot be empty.")
        topic_name = topic_name.strip()
        if len(topic_name) > 120:
            raise ValueError("Topic names must be 120 characters or fewer.")
        topic_key = topic_name.casefold()
        if topic_key in topic_keys:
            raise ValueError("Topic names must be unique within a subject.")
        topic_keys.add(topic_key)
        if not isinstance(subtopics, list) or not subtopics:
            raise ValueError("Each topic must contain at least one group.")
        subtopic_keys = set()
        for subtopic_position, subtopic in enumerate(subtopics, start=1):
            if not isinstance(subtopic, dict):
                raise ValueError("Each subtopic must be an object.")
            subtopic_name = subtopic.get("name")
            worksheet_ids = subtopic.get("pdf_ids")
            if subtopic_name is not None:
                if not isinstance(subtopic_name, str) or not subtopic_name.strip():
                    raise ValueError(
                        "Subtopic names cannot be blank; omit the name for a top-level group."
                    )
                subtopic_name = subtopic_name.strip()
                if len(subtopic_name) > 120:
                    raise ValueError("Subtopics must be 120 characters or fewer.")
            subtopic_key = (subtopic_name or "").casefold()
            if subtopic_key in subtopic_keys:
                raise ValueError("Subtopics must be unique within a topic.")
            subtopic_keys.add(subtopic_key)
            if not isinstance(worksheet_ids, list) or not worksheet_ids:
                raise ValueError("Each group must contain at least one worksheet.")
            seen_in_group = set()
            for worksheet_position, pdf_id in enumerate(worksheet_ids, start=1):
                if not isinstance(pdf_id, int) or isinstance(pdf_id, bool):
                    raise ValueError("Worksheet IDs must be integers.")
                if pdf_id in seen_in_group:
                    raise ValueError("A worksheet cannot appear twice in one group.")
                seen_in_group.add(pdf_id)
                rows.append(
                    {
                        "pdf_id": pdf_id,
                        "topic": topic_name,
                        "subtopic": subtopic_name,
                        "topic_sequence": topic_position,
                        "subtopic_sequence": subtopic_position,
                        "worksheet_sequence": worksheet_position,
                    }
                )

    submitted_ids = [row["pdf_id"] for row in rows]
    if len(set(submitted_ids)) != len(submitted_ids):
        raise ValueError("A worksheet cannot appear in more than one group.")

    connection = get_db()
    with connection.transaction():
        existing_ids = connection.execute(
            """
            SELECT files.pdf_id
            FROM work.pdf_files AS files
            JOIN work.pdf_classifications AS classifications
              ON classifications.pdf_id = files.pdf_id
            WHERE files.subject_folder = %s
            ORDER BY files.pdf_id
            FOR UPDATE OF classifications
            """,
            (subject_slug,),
        ).fetchall()
        current = {row["pdf_id"] for row in existing_ids}
        submitted = set(submitted_ids)
        if current != submitted:
            raise ValueError(
                "The catalog changed while it was being edited. Reload and try again."
            )
        staging_offset = len(rows) + 10
        connection.execute(
            """
            UPDATE work.pdf_classifications AS classifications
            SET topic_sequence = topic_sequence + %s,
                subtopic_sequence = subtopic_sequence + %s,
                worksheet_sequence = worksheet_sequence + %s
            FROM work.pdf_files AS files
            WHERE classifications.pdf_id = files.pdf_id
              AND files.subject_folder = %s
            """,
            (staging_offset, staging_offset, staging_offset, subject_slug),
        )
        payload = json.dumps(rows, separators=(",", ":"))
        updated = connection.execute(
            """
            UPDATE work.pdf_classifications AS classifications
            SET topic = incoming.topic,
                subtopic = incoming.subtopic,
                topic_sequence = incoming.topic_sequence,
                subtopic_sequence = incoming.subtopic_sequence,
                worksheet_sequence = incoming.worksheet_sequence,
                updated_at = CURRENT_TIMESTAMP
            FROM jsonb_to_recordset(%s::jsonb) AS incoming(
                pdf_id bigint,
                topic varchar,
                subtopic varchar,
                topic_sequence integer,
                subtopic_sequence integer,
                worksheet_sequence integer
            )
            WHERE classifications.pdf_id = incoming.pdf_id
            RETURNING classifications.pdf_id
            """,
            (payload,),
        ).fetchall()
        if len(updated) != len(rows):
            raise ValueError("One or more worksheets could not be saved.")


def save_catalog_worksheet_name(subject_slug, pdf_id, worksheet_name):
    if subject_slug not in ("english", "math"):
        raise ValueError("Select a valid subject.")
    if not isinstance(pdf_id, int) or isinstance(pdf_id, bool):
        raise ValueError("Worksheet ID must be an integer.")
    if not isinstance(worksheet_name, str):
        raise ValueError("Enter a worksheet name.")
    worksheet_name = worksheet_name.strip()
    if not worksheet_name:
        raise ValueError("Enter a worksheet name.")
    if len(worksheet_name) > 255:
        raise ValueError("Worksheet names must be 255 characters or fewer.")

    connection = get_db()
    result = connection.execute(
        """
        UPDATE work.pdf_classifications AS classifications
        SET worksheet_name = %s,
            updated_at = CURRENT_TIMESTAMP
        FROM work.pdf_files AS files
        WHERE classifications.pdf_id = files.pdf_id
          AND classifications.pdf_id = %s
          AND files.subject_folder = %s
        RETURNING classifications.worksheet_name
        """,
        (worksheet_name, pdf_id, subject_slug),
    ).fetchone()
    if not result:
        raise ValueError("This worksheet no longer exists.")
    connection.commit()
    return result["worksheet_name"]


def delete_catalog_worksheet(subject_slug, pdf_id, confirmed=False):
    if not __import__("flask").current_app.config.get("ALLOW_CATALOG_DELETE", True):
        raise ValueError("Catalog deletion is disabled in this environment.")
    if subject_slug not in ("english", "math"):
        raise ValueError("Select a valid subject.")
    if not isinstance(pdf_id, int) or isinstance(pdf_id, bool):
        raise ValueError("Worksheet ID must be an integer.")
    if confirmed is not True:
        raise ValueError("Confirm the worksheet deletion.")

    root = Path(__import__("flask").current_app.config["CATALOG_DIR"]).resolve()
    connection = get_db()
    staging_dir = Path(
        tempfile.mkdtemp(prefix=f"delete-{pdf_id}-", dir=root)
    )
    staged_files = []
    try:
        with connection.transaction():
            row = connection.execute(
                """
                SELECT files.pdf_id, files.subject_folder, files.filename,
                       classifications.worksheet_name
                FROM work.pdf_files AS files
                JOIN work.pdf_classifications AS classifications
                  ON classifications.pdf_id = files.pdf_id
                WHERE files.pdf_id = %s
                  AND files.subject_folder = %s
                FOR UPDATE OF files
                """,
                (pdf_id, subject_slug),
            ).fetchone()
            if not row:
                raise ValueError("This worksheet no longer exists.")
            assignment = connection.execute(
                """
                SELECT 1
                FROM work.student_assignments
                WHERE pdf_id = %s
                LIMIT 1
                """,
                (pdf_id,),
            ).fetchone()
            if assignment:
                raise ValueError(
                    "This worksheet cannot be deleted because it is used by an assignment."
                )

            pdf_path = (root / row["subject_folder"] / row["filename"]).resolve()
            thumbnail_path = catalog_thumbnail_path(
                root, row["subject_folder"], row["pdf_id"]
            ).resolve()
            for path in (pdf_path, thumbnail_path):
                try:
                    path.relative_to(root)
                except ValueError:
                    raise ValueError("The worksheet file path is invalid.")

            for path in (pdf_path, thumbnail_path):
                if path.is_file():
                    staged = staging_dir / path.name
                    shutil.move(str(path), str(staged))
                    staged_files.append((staged, path))

            connection.execute(
                """
                INSERT INTO work.pdf_deletions (
                    pdf_id, subject_folder, filename
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (pdf_id) DO NOTHING
                """,
                (row["pdf_id"], row["subject_folder"], row["filename"]),
            )
            deleted = connection.execute(
                """
                DELETE FROM work.pdf_files
                WHERE pdf_id = %s AND subject_folder = %s
                RETURNING pdf_id
                """,
                (pdf_id, subject_slug),
            ).fetchone()
            if not deleted:
                raise ValueError("This worksheet no longer exists.")
        shutil.rmtree(staging_dir)
        return row["worksheet_name"]
    except Exception:
        for staged, original in reversed(staged_files):
            if staged.exists():
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(staged), str(original))
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise


def list_students(teacher=None):
    if teacher is None:
        return get_db().execute(
            """
            SELECT id, teacher, student, active, notes
            FROM work.students
            ORDER BY active DESC, teacher, lower(student), id
            """
        ).fetchall()
    return get_db().execute(
        """
        SELECT id, teacher, student, active, notes
        FROM work.students
        WHERE teacher = %s
        ORDER BY active DESC, lower(student), id
        """,
        (teacher,),
    ).fetchall()


def validate_student(teacher, name, notes):
    if teacher not in TEACHERS:
        raise ValueError("Select a valid teacher.")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Enter a student name.")
    name = name.strip()
    notes = notes.strip() if isinstance(notes, str) else ""
    if len(name) > 160:
        raise ValueError("Student names must be 160 characters or fewer.")
    if len(notes) > 1000:
        raise ValueError("Notes must be 1,000 characters or fewer.")
    return name, notes


def create_student(teacher, name, notes=""):
    name, notes = validate_student(teacher, name, notes)
    row = get_db().execute(
        """
        INSERT INTO work.students (teacher, student, active, notes)
        VALUES (%s, %s, TRUE, %s)
        RETURNING id, teacher, student, active, notes
        """,
        (teacher, name, notes),
    ).fetchone()
    get_db().commit()
    return row


def update_student(student_id, teacher, name, notes, active):
    name, notes = validate_student(teacher, name, notes)
    if not isinstance(active, bool):
        raise ValueError("Active must be true or false.")
    row = get_db().execute(
        """
        UPDATE work.students
        SET teacher = %s, student = %s, notes = %s,
            active = %s, updated_at = CURRENT_TIMESTAMP
        WHERE id = %s
        RETURNING id, teacher, student, active, notes
        """,
        (teacher, name, notes, active, student_id),
    ).fetchone()
    if not row:
        raise ValueError("This student no longer exists.")
    get_db().commit()
    return row


def student_assignments(student_id):
    return get_db().execute(
        """
        SELECT id, pdf_id, student_name, collection_type, subject,
               filename, topic, subtopic, worksheet, relative_path,
               status, notes, topic_sequence, subtopic_sequence,
               worksheet_sequence, assigned_at, archived_at
        FROM work.student_assignments
        WHERE student_id = %s
        ORDER BY assigned_at DESC, id DESC
        """,
        (student_id,),
    ).fetchall()


def assign_catalog_worksheet(student_id, pdf_id, notes):
    if not isinstance(pdf_id, int) or isinstance(pdf_id, bool):
        raise ValueError("Select a valid worksheet.")
    notes = notes.strip() if isinstance(notes, str) else ""
    if len(notes) > 1000:
        raise ValueError("Notes must be 1,000 characters or fewer.")
    connection = get_db()
    student = connection.execute(
        "SELECT id, teacher, student FROM work.students WHERE id = %s AND active = TRUE",
        (student_id,),
    ).fetchone()
    if not student:
        raise ValueError("Select an active student.")
    worksheet = connection.execute(
        """
        SELECT files.pdf_id, files.subject_folder, files.filename,
               classifications.topic, classifications.subtopic,
               classifications.worksheet_name,
               classifications.topic_sequence,
               classifications.subtopic_sequence,
               classifications.worksheet_sequence
        FROM work.pdf_files AS files
        JOIN work.pdf_classifications AS classifications
          ON classifications.pdf_id = files.pdf_id
        WHERE files.pdf_id = %s
        """,
        (pdf_id,),
    ).fetchone()
    if not worksheet:
        raise ValueError("This worksheet is no longer available.")
    return insert_catalog_assignment(connection, student, worksheet, notes)


def insert_catalog_assignment(connection, student, worksheet, notes):
    subject_name = (
        "Math" if worksheet["subject_folder"] == "math" else "English"
    )
    result = connection.execute(
        """
        INSERT INTO work.student_assignments (
            student_id, student_name, teacher, pdf_id, collection_type,
            subject, folder_name, filename, topic, subtopic, worksheet,
            relative_path, notes, topic_sequence, subtopic_sequence,
            worksheet_sequence
        )
        VALUES (%s, %s, %s, %s, 'Catalog', %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s)
        RETURNING *
        """,
        (
            student["id"],
            student["student"],
            student["teacher"],
            worksheet["pdf_id"],
            subject_name,
            worksheet["subject_folder"],
            worksheet["filename"],
            worksheet["topic"],
            worksheet["subtopic"],
            worksheet["worksheet_name"],
            f"{worksheet['subject_folder']}/{worksheet['filename']}",
            notes,
            worksheet["topic_sequence"],
            worksheet["subtopic_sequence"],
            worksheet["worksheet_sequence"],
        ),
    ).fetchone()
    connection.commit()
    return result


def assign_catalog_worksheets(student_id, pdf_ids):
    if not isinstance(pdf_ids, list) or not pdf_ids:
        raise ValueError("Select one or more worksheets.")
    if len(set(pdf_ids)) != len(pdf_ids):
        raise ValueError("A worksheet cannot be selected more than once.")
    if any(not isinstance(pdf_id, int) or isinstance(pdf_id, bool) for pdf_id in pdf_ids):
        raise ValueError("Worksheet IDs must be integers.")
    connection = get_db()
    with connection.transaction():
        student = connection.execute(
            "SELECT id, teacher, student FROM work.students WHERE id = %s AND active = TRUE",
            (student_id,),
        ).fetchone()
        if not student:
            raise ValueError("Select an active student.")
        worksheets = connection.execute(
            """
            SELECT files.pdf_id, files.subject_folder, files.filename,
                   classifications.topic, classifications.subtopic,
                   classifications.worksheet_name,
                   classifications.topic_sequence,
                   classifications.subtopic_sequence,
                   classifications.worksheet_sequence
            FROM work.pdf_files AS files
            JOIN work.pdf_classifications AS classifications
              ON classifications.pdf_id = files.pdf_id
            WHERE files.pdf_id = ANY(%s)
            """,
            (pdf_ids,),
        ).fetchall()
        if len(worksheets) != len(pdf_ids):
            raise ValueError("One or more selected worksheets are no longer available.")
        results = []
        for worksheet in sorted(
            worksheets, key=lambda row: pdf_ids.index(row["pdf_id"])
        ):
            subject_name = (
                "Math" if worksheet["subject_folder"] == "math" else "English"
            )
            results.append(connection.execute(
                """
                INSERT INTO work.student_assignments (
                    student_id, student_name, teacher, pdf_id, collection_type,
                    subject, folder_name, filename, topic, subtopic, worksheet,
                    relative_path, notes, topic_sequence, subtopic_sequence,
                    worksheet_sequence
                )
                VALUES (%s, %s, %s, %s, 'Catalog', %s, %s, %s, %s, %s, %s,
                        %s, '', %s, %s, %s)
                RETURNING *
                """,
                (
                    student["id"],
                    student["student"],
                    student["teacher"],
                    worksheet["pdf_id"],
                    subject_name,
                    worksheet["subject_folder"],
                    worksheet["filename"],
                    worksheet["topic"],
                    worksheet["subtopic"],
                    worksheet["worksheet_name"],
                    f"{worksheet['subject_folder']}/{worksheet['filename']}",
                    worksheet["topic_sequence"],
                    worksheet["subtopic_sequence"],
                    worksheet["worksheet_sequence"],
                ),
            ).fetchone())
    return results


def safe_manifest_name(value):
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "", value).strip(" .")
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned or "Student"


def print_conductor_flist(paths):
    unique_paths = list(dict.fromkeys(paths))
    content = FLIST_HEADER.format(items=len(unique_paths))
    for index, file_path in enumerate(unique_paths, start=1):
        content += (
            f"\n[I{index}]\n"
            f'Path="{file_path}"\n'
            'Type="File"\n'
        )
    return content


def teacher_print_archive(teacher, catalog_root, print_catalog_root=None):
    if teacher not in TEACHERS:
        raise ValueError("Select a valid teacher.")
    connection = get_db()
    with connection.transaction():
        rows = connection.execute(
            """
            SELECT assignments.id, assignments.student_id,
                   assignments.student_name, assignments.relative_path
            FROM work.student_assignments AS assignments
            JOIN work.students AS students
              ON students.id = assignments.student_id
            WHERE students.teacher = %s
              AND assignments.status = 'Assigned'
            ORDER BY lower(assignments.student_name), assignments.assigned_at,
                     assignments.id
            FOR UPDATE OF assignments
            """,
            (teacher,),
        ).fetchall()
        if not rows:
            raise ValueError(f"{teacher} has no Assigned work to prepare.")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        by_student = defaultdict(list)
        for row in rows:
            by_student[(row["student_id"], row["student_name"])].append(row["relative_path"])

        archive = BytesIO()
        with zipfile.ZipFile(
            archive, mode="w", compression=zipfile.ZIP_DEFLATED
        ) as package:
            used_names = defaultdict(int)
            for (_student_id, student_name), relative_paths in by_student.items():
                base_name = f"{safe_manifest_name(student_name)}_{timestamp}.flist"
                used_names[base_name] += 1
                if used_names[base_name] > 1:
                    stem, suffix = base_name.rsplit(".", 1)
                    base_name = f"{stem}_{used_names[base_name]}.{suffix}"
                root = Path(catalog_root).resolve()
                print_root = Path(print_catalog_root or catalog_root)
                paths = []
                for relative_path in relative_paths:
                    candidate = (root / relative_path).resolve()
                    try:
                        candidate.relative_to(root)
                    except ValueError as error:
                        raise ValueError(
                            f"Invalid catalog path in assignment: {relative_path}"
                        ) from error
                    if not candidate.is_file():
                        raise ValueError(f"Catalog PDF is missing: {candidate}")
                    print_path = print_root / relative_path
                    paths.append(str(print_path))
                package.writestr(base_name, print_conductor_flist(paths))

        assignment_ids = [row["id"] for row in rows]
        connection.execute(
            """
            UPDATE work.student_assignments
            SET status = 'Ready'
            WHERE id = ANY(%s)
            """,
            (assignment_ids,),
        )
    archive.seek(0)
    return archive.getvalue(), f"print_{safe_manifest_name(teacher)}_{timestamp}.zip", len(rows)


def archive_ready_assignments(teacher):
    if teacher not in TEACHERS:
        raise ValueError("Select a valid teacher.")
    connection = get_db()
    with connection.transaction():
        ready = connection.execute(
            """
            SELECT assignments.id, assignments.student_id,
                   assignments.student_name, assignments.teacher,
                   assignments.subject, assignments.topic,
                   assignments.subtopic, assignments.worksheet_sequence
            FROM work.student_assignments AS assignments
            JOIN work.students AS students
              ON students.id = assignments.student_id
            WHERE students.teacher = %s
              AND assignments.status = 'Ready'
            ORDER BY assignments.student_id, assignments.topic_sequence,
                     assignments.subtopic_sequence, assignments.worksheet_sequence,
                     assignments.id
            FOR UPDATE OF assignments
            """,
            (teacher,),
        ).fetchall()
        if not ready:
            raise ValueError(f"{teacher} has no Ready work to archive.")

        ready_ids = [row["id"] for row in ready]
        connection.execute(
            """
            UPDATE work.student_assignments
            SET status = 'History',
                archived_at = CURRENT_TIMESTAMP
            WHERE id = ANY(%s)
            """,
            (ready_ids,),
        )

        groups = defaultdict(list)
        for row in ready:
            groups[
                (row["student_id"], row["subject"], row["topic"], row["subtopic"])
            ].append(row)

        proposed = []
        for (student_id, subject, topic, subtopic), rows in groups.items():
            subject_folder = "math" if subject == "Math" else "english"
            last_sequence = max(row["worksheet_sequence"] for row in rows)
            next_worksheet = connection.execute(
                """
                SELECT files.pdf_id, files.subject_folder, files.filename,
                       classifications.topic, classifications.subtopic,
                       classifications.worksheet_name,
                       classifications.topic_sequence,
                       classifications.subtopic_sequence,
                       classifications.worksheet_sequence
                FROM work.pdf_files AS files
                JOIN work.pdf_classifications AS classifications
                  ON classifications.pdf_id = files.pdf_id
                WHERE files.subject_folder = %s
                  AND classifications.topic = %s
                  AND classifications.subtopic IS NOT DISTINCT FROM %s
                  AND classifications.worksheet_sequence > %s
                ORDER BY classifications.worksheet_sequence, files.pdf_id
                LIMIT 1
                """,
                (subject_folder, topic, subtopic, last_sequence),
            ).fetchone()
            if next_worksheet is None:
                continue
            already_proposed = connection.execute(
                """
                SELECT id
                FROM work.student_assignments
                WHERE student_id = %s
                  AND pdf_id = %s
                  AND status = 'Proposed'
                """,
                (student_id, next_worksheet["pdf_id"]),
            ).fetchone()
            if already_proposed:
                continue
            student = connection.execute(
                "SELECT id, student, teacher FROM work.students WHERE id = %s",
                (student_id,),
            ).fetchone()
            proposed.append(
                connection.execute(
                    """
                    INSERT INTO work.student_assignments (
                        student_id, student_name, teacher, pdf_id,
                        collection_type, subject, folder_name, filename,
                        topic, subtopic, worksheet, relative_path,
                        notes, topic_sequence, subtopic_sequence,
                        worksheet_sequence, status
                    )
                    VALUES (
                        %s, %s, %s, %s, 'Catalog', %s, %s, %s,
                        %s, %s, %s, %s, '', %s, %s, %s, 'Proposed'
                    )
                    RETURNING id
                    """,
                    (
                        student["id"],
                        student["student"],
                        student["teacher"],
                        next_worksheet["pdf_id"],
                        "Math" if subject_folder == "math" else "English",
                        subject_folder,
                        next_worksheet["filename"],
                        next_worksheet["topic"],
                        next_worksheet["subtopic"],
                        next_worksheet["worksheet_name"],
                        f"{subject_folder}/{next_worksheet['filename']}",
                        next_worksheet["topic_sequence"],
                        next_worksheet["subtopic_sequence"],
                        next_worksheet["worksheet_sequence"],
                    ),
                ).fetchone()
            )
    return len(ready), len(proposed)


def accept_proposed_assignments(teacher):
    if teacher not in TEACHERS:
        raise ValueError("Select a valid teacher.")
    connection = get_db()
    result = connection.execute(
        """
        UPDATE work.student_assignments AS assignments
        SET status = 'Assigned'
        FROM work.students AS students
        WHERE assignments.student_id = students.id
          AND students.teacher = %s
          AND assignments.status = 'Proposed'
        RETURNING assignments.id
        """,
        (teacher,),
    ).fetchall()
    connection.commit()
    if not result:
        raise ValueError(f"{teacher} has no Proposed work to accept.")
    return len(result)


def assignment_review(teacher, statuses=None):
    if teacher not in TEACHERS:
        raise ValueError("Select a valid teacher.")
    allowed_statuses = ("Assigned", "Ready", "Hold", "History", "Proposed")
    if statuses is None:
        statuses = list(allowed_statuses)
    if (
        not isinstance(statuses, list)
        or not statuses
        or any(status not in allowed_statuses for status in statuses)
    ):
        raise ValueError("Select one or more valid assignment statuses.")
    rows = get_db().execute(
        """
        SELECT assignments.id, assignments.pdf_id,
               assignments.student_id, assignments.student_name,
               assignments.subject, assignments.topic, assignments.subtopic,
               assignments.worksheet, assignments.topic_sequence,
               assignments.subtopic_sequence, assignments.worksheet_sequence,
               assignments.status, assignments.assigned_at, assignments.archived_at
        FROM work.student_assignments AS assignments
        JOIN work.students AS students
          ON students.id = assignments.student_id
        WHERE students.teacher = %s
          AND assignments.status = ANY(%s)
        ORDER BY lower(assignments.student_name),
                 assignments.subject,
                 assignments.topic_sequence,
                 assignments.subtopic_sequence,
                 assignments.worksheet_sequence,
                 assignments.assigned_at,
                 assignments.id
        """,
        (teacher, statuses),
    ).fetchall()
    counts = {status: 0 for status in allowed_statuses}
    for row in rows:
        counts[row["status"]] += 1
    return {
        "assignments": rows,
        "counts": counts,
        "total": len(rows),
        "student_count": len({row["student_id"] for row in rows}),
    }


def proposal_report_rows(teacher):
    if teacher not in TEACHERS:
        raise ValueError("Select a valid teacher.")
    rows = get_db().execute(
        """
        SELECT assignments.id, assignments.student_id, assignments.student_name,
               assignments.subject, assignments.topic, assignments.subtopic,
               assignments.worksheet, assignments.topic_sequence,
               assignments.subtopic_sequence, assignments.worksheet_sequence,
               assignments.status, assignments.archived_at
        FROM work.student_assignments AS assignments
        JOIN work.students AS students
          ON students.id = assignments.student_id
        WHERE students.teacher = %s
          AND assignments.status IN ('History', 'Proposed', 'Hold')
        ORDER BY lower(assignments.student_name),
                 CASE assignments.subject WHEN 'Math' THEN 0 ELSE 1 END,
                 assignments.topic_sequence,
                 assignments.subtopic_sequence,
                 assignments.worksheet_sequence,
                 assignments.id
        """,
        (teacher,),
    ).fetchall()
    report_rows = []
    for student_id in sorted(
        {row["student_id"] for row in rows},
        key=lambda value: next(
            row["student_name"].casefold()
            for row in rows
            if row["student_id"] == value
        ),
    ):
        student_rows = [row for row in rows if row["student_id"] == student_id]
        student_name = student_rows[0]["student_name"]
        for subject in ("Math", "English"):
            subject_rows = [row for row in student_rows if row["subject"] == subject]
            if not subject_rows:
                continue
            grouped = defaultdict(
                lambda: {"last": [], "proposed": [], "hold": []}
            )
            for row in subject_rows:
                key = (row["topic_sequence"], row["topic"], row["subtopic_sequence"], row["subtopic"])
                if row["status"] == "Proposed":
                    grouped[key]["proposed"].append(row)
                elif row["status"] == "Hold":
                    grouped[key]["hold"].append(row)
                else:
                    grouped[key]["last"].append(row)
            for key in sorted(grouped):
                values = grouped[key]
                last_rows = values["last"]
                latest_date = max(
                    (
                        row["archived_at"].date()
                        for row in last_rows
                        if row["archived_at"] is not None
                    ),
                    default=None,
                )
                last_rows = [
                    row for row in last_rows
                    if latest_date is None
                    or (
                        row["archived_at"] is not None
                        and row["archived_at"].date() == latest_date
                    )
                ]
                row_count = max(
                    len(last_rows),
                    len(values["proposed"]),
                    len(values["hold"]),
                    1,
                )
                for index in range(row_count):
                    def format_item(items, date=None):
                        if index >= len(items):
                            return ""
                        item = items[index]
                        title = " · ".join(
                            part for part in (item["topic"], item["subtopic"]) if part
                        )
                        lines = []
                        if index == 0:
                            if date is not None:
                                lines.append(date.strftime("%d %b"))
                            lines.append(title)
                        lines.append(
                            f"{item['topic_sequence']}."
                            f"{item['worksheet_sequence']} · {item['worksheet']}"
                        )
                        return "\n".join(lines)

                    report_rows.append(
                        {
                            "student_id": student_id,
                            "student_name": student_name,
                            "last": format_item(last_rows, latest_date),
                            "proposed": format_item(values["proposed"]),
                            "hold": format_item(values["hold"]),
                        }
                    )
    return report_rows


def proposal_report_workbook(teacher):
    rows = proposal_report_rows(teacher)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Proposal Report"
    sheet.freeze_panes = "B2"
    sheet.append(["Student", "Last printed", "Proposed", "Hold"])
    green = "196B4C"
    pale_green = "E5F2EB"
    thin = Side(style="thin", color="DCE2DC")
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor=green)
        cell.font = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    start = 2
    for row in rows:
        sheet.append([row["student_name"], row["last"], row["proposed"], row["hold"]])
        for cell in sheet[sheet.max_row]:
            cell.font = Font(name="Calibri", size=11)
            cell.alignment = Alignment(
                horizontal="left", vertical="center", wrap_text=True
            )
            cell.border = Border(bottom=thin)
    group_starts = []
    for offset, row in enumerate(rows, start=2):
        if offset == 2 or row["student_id"] != rows[offset - 3]["student_id"]:
            group_starts.append(offset)
    group_starts.append(sheet.max_row + 1)
    for group_start, group_end in zip(group_starts, group_starts[1:]):
        if group_end - group_start > 1:
            sheet.merge_cells(
                start_row=group_start,
                start_column=1,
                end_row=group_end - 1,
                end_column=1,
            )
        student_cell = sheet.cell(group_start, 1)
        student_cell.fill = PatternFill("solid", fgColor=pale_green)
        student_cell.font = Font(name="Calibri", size=12, bold=True, color="0E4F38")
        student_cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.column_dimensions["A"].width = 24
    for column in ("B", "C", "D"):
        sheet.column_dimensions[column].width = 58
    sheet.auto_filter.ref = f"A1:D{sheet.max_row}"
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output

def set_assignment_hold(student_id, assignment_id, hold):
    if not isinstance(hold, bool):
        raise ValueError("Hold must be true or false.")
    connection = get_db()
    row = connection.execute(
        """
        SELECT status
        FROM work.student_assignments
        WHERE id = %s AND student_id = %s
        FOR UPDATE
        """,
        (assignment_id, student_id),
    ).fetchone()
    if row is None:
        raise ValueError("This assignment no longer exists.")
    current = row["status"]
    if hold:
        if current not in ("Assigned", "Proposed"):
            raise ValueError(
                f"Only Assigned or Proposed work can be put on Hold; this item is {current}."
            )
        next_status = "Hold"
    else:
        if current != "Hold":
            raise ValueError("This assignment is not on Hold.")
        next_status = "Assigned"
    connection.execute(
        """
        UPDATE work.student_assignments
        SET status = %s
        WHERE id = %s AND student_id = %s
        RETURNING status
        """,
        (next_status, assignment_id, student_id),
    ).fetchone()
    connection.commit()
    return next_status



def register_routes(app):
    @app.post("/api/context/teacher")
    def select_teacher():
        payload = request.get_json(silent=True)
        teacher = payload.get("teacher") if isinstance(payload, dict) else None
        if teacher not in TEACHERS:
            return jsonify(error="Select a valid teacher."), 400
        session["teacher"] = teacher
        return jsonify(teacher=teacher)

    @app.get("/")
    def home():
        return render_template("catalog_home.html", repository=catalog_summary())

    @app.get("/catalog")
    def catalog_home():
        return render_template("catalog_home.html", repository=catalog_summary())

    @app.get("/catalog/<subject_slug>")
    def catalog_subject(subject_slug):
        if subject_slug not in ("english", "math"):
            abort(404)
        topics = catalog_hierarchy(subject_slug)
        return render_template(
            "catalog_subject.html",
            subject_slug=subject_slug,
            subject_name=subject_slug.title(),
            topics=topics,
            allow_catalog_delete=__import__("flask").current_app.config[
                "ALLOW_CATALOG_DELETE"
            ],
        )

    @app.get("/catalog/<subject_slug>/quick")
    def catalog_quick(subject_slug):
        if subject_slug not in ("english", "math"):
            abort(404)
        topics = catalog_hierarchy(subject_slug)
        return render_template(
            "catalog_quick.html",
            subject_slug=subject_slug,
            subject_name=subject_slug.title(),
            topics=topics,
        )

    @app.post("/api/catalog/<subject_slug>/organization")
    def save_catalog_subject_organization(subject_slug):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="A JSON request body is required."), 400
        try:
            save_catalog_organization(subject_slug, payload.get("topics"))
        except ValueError as error:
            return jsonify(error=str(error)), 409
        return jsonify(saved=True, message="Catalog organization saved.")

    @app.post("/api/catalog/<subject_slug>/<int:pdf_id>/worksheet-name")
    def save_catalog_worksheet_name_route(subject_slug, pdf_id):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="A JSON request body is required."), 400
        try:
            saved_name = save_catalog_worksheet_name(
                subject_slug, pdf_id, payload.get("worksheet")
            )
        except ValueError as error:
            return jsonify(error=str(error)), 400
        return jsonify(message="Worksheet name saved.", worksheet=saved_name)

    @app.post("/api/catalog/<subject_slug>/<int:pdf_id>/delete")
    def delete_catalog_worksheet_route(subject_slug, pdf_id):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="A JSON request body is required."), 400
        try:
            worksheet_name = delete_catalog_worksheet(
                subject_slug, pdf_id, payload.get("confirmed")
            )
        except ValueError as error:
            return jsonify(error=str(error)), 409
        return jsonify(message=f'"{worksheet_name}" deleted.')

    @app.get("/catalog/pdf/<int:pdf_id>")
    def catalog_pdf(pdf_id):
        row = catalog_file_record(pdf_id)
        path = catalog_file_path(row)
        if not path.is_file():
            abort(404)
        return send_file(path)

    @app.get("/catalog/thumbnail/<int:pdf_id>")
    def catalog_thumbnail(pdf_id):
        row = catalog_file_record(pdf_id)
        path = catalog_thumbnail_file_path(row)
        if not path.is_file():
            abort(404)
        return send_file(path, mimetype="image/png", max_age=86400)

    @app.get("/students")
    def students_page():
        return render_template("students.html")

    @app.get("/api/students")
    def students():
        return jsonify(
            {
                "teachers": TEACHERS,
                "selected_teacher": current_teacher(),
                "students": list_students(current_teacher()),
            }
        )

    @app.post("/api/students")
    def add_student():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="A JSON request body is required."), 400
        try:
            row = create_student(
                payload.get("teacher"),
                payload.get("student"),
                payload.get("notes", ""),
            )
        except ValueError as error:
            return jsonify(error=str(error)), 400
        return jsonify(student=row), 201

    @app.post("/api/students/<int:student_id>")
    def edit_student(student_id):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="A JSON request body is required."), 400
        try:
            row = update_student(
                student_id,
                payload.get("teacher"),
                payload.get("student"),
                payload.get("notes", ""),
                payload.get("active"),
            )
        except ValueError as error:
            return jsonify(error=str(error)), 400
        return jsonify(student=row)

    @app.get("/api/students/<int:student_id>/assignments")
    def list_student_assignments(student_id):
        assignments = []
        for assignment in student_assignments(student_id):
            item = dict(assignment)
            item["pdf_url"] = url_for("catalog_pdf", pdf_id=item["pdf_id"])
            assignments.append(item)
        return jsonify(assignments=assignments)

    @app.get("/students/<int:student_id>/assignments")
    def student_assignment_page(student_id):
        student = get_db().execute(
            "SELECT id, teacher, student, active, notes FROM work.students WHERE id = %s",
            (student_id,),
        ).fetchone()
        if not student:
            abort(404)
        session["teacher"] = student["teacher"]
        context_students = [
            row
            for row in list_students(student["teacher"])
            if row["active"]
        ]
        return render_template(
            "assignments.html",
            student=student,
            context_students=context_students,
        )

    @app.post("/api/assignments/print")
    def print_teacher_assignments():
        try:
            archive, filename, assignment_count = teacher_print_archive(
                current_teacher(),
                app.config["CATALOG_DIR"],
                app.config["PRINT_CATALOG_DIR"],
            )
        except ValueError as error:
            return jsonify(error=str(error)), 409
        response = send_file(
            BytesIO(archive),
            mimetype="application/zip",
            as_attachment=True,
            download_name=filename,
        )
        response.headers["X-Assignment-Count"] = str(assignment_count)
        return response

    @app.post("/api/assignments/archive")
    def archive_teacher_assignments():
        try:
            archived, proposed = archive_ready_assignments(current_teacher())
        except ValueError as error:
            return jsonify(error=str(error)), 409
        return jsonify(
            archived=archived,
            proposed=proposed,
            message=f"{archived} assignment(s) archived; {proposed} proposed.",
        )

    @app.post("/api/assignments/accept-proposed")
    def accept_teacher_proposals():
        try:
            accepted = accept_proposed_assignments(current_teacher())
        except ValueError as error:
            return jsonify(error=str(error)), 409
        return jsonify(
            accepted=accepted,
            message=f"{accepted} proposed assignment(s) accepted.",
        )

    @app.get("/api/assignments/review")
    def review_teacher_assignments():
        statuses = request.args.getlist("status")
        try:
            review = assignment_review(
                current_teacher(),
                statuses if statuses else None,
            )
        except ValueError as error:
            return jsonify(error=str(error)), 400
        assignments = []
        for assignment in review["assignments"]:
            item = dict(assignment)
            item["pdf_url"] = url_for("catalog_pdf", pdf_id=item["pdf_id"])
            assignments.append(item)
        return jsonify(
            counts=review["counts"],
            total=review["total"],
            student_count=review["student_count"],
            assignments=assignments,
        )

    @app.get("/api/assignments/review.csv")
    def export_teacher_assignments():
        statuses = request.args.getlist("status")
        try:
            review = assignment_review(
                current_teacher(),
                statuses if statuses else None,
            )
        except ValueError as error:
            return jsonify(error=str(error)), 400
        output = BytesIO()
        writer = csv.writer(
            __import__("codecs").getwriter("utf-8")(output),
            lineterminator="\r\n",
        )
        writer.writerow(
            [
                "Student",
                "Subject",
                "Topic Sequence",
                "Topic",
                "Subtopic Sequence",
                "Subtopic",
                "Worksheet Sequence",
                "Worksheet",
                "Status",
                "Assigned At",
                "PDF ID",
            ]
        )
        for assignment in review["assignments"]:
            writer.writerow(
                [
                    assignment["student_name"],
                    assignment["subject"],
                    assignment["topic_sequence"],
                    assignment["topic"],
                    assignment["subtopic_sequence"],
                    assignment["subtopic"] or "",
                    assignment["worksheet_sequence"],
                    assignment["worksheet"],
                    assignment["status"],
                    assignment["assigned_at"].isoformat()
                    if assignment.get("assigned_at")
                    else "",
                    assignment["pdf_id"],
                ]
            )
        output.seek(0)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return send_file(
            output,
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"assignments_{safe_manifest_name(current_teacher())}_{timestamp}.csv",
        )

    @app.get("/api/assignments/proposal-report.xlsx")
    def export_proposal_report():
        try:
            output = proposal_report_workbook(current_teacher())
        except ValueError as error:
            return jsonify(error=str(error)), 409
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return send_file(
            output,
            mimetype=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            as_attachment=True,
            download_name=f"proposal_report_{safe_manifest_name(current_teacher())}_{timestamp}.xlsx",
        )

    @app.get("/assignments")
    def assignments_home():
        teacher = current_teacher()
        student = get_db().execute(
            """
            SELECT id
            FROM work.students
            WHERE teacher = %s AND active = TRUE
            ORDER BY lower(student), id
            LIMIT 1
            """,
            (teacher,),
        ).fetchone()
        if not student:
            return render_template(
                "assignments.html",
                student=None,
                context_students=[],
            )
        return __import__("flask").redirect(
            url_for("student_assignment_page", student_id=student["id"])
        )

    @app.post("/api/students/<int:student_id>/assignments")
    def add_student_assignment(student_id):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="A JSON request body is required."), 400
        try:
            assignment = assign_catalog_worksheet(
                student_id,
                payload.get("pdf_id"),
                payload.get("notes", ""),
            )
        except ValueError as error:
            return jsonify(error=str(error)), 400
        return jsonify(assignment=assignment), 201

    @app.post("/api/students/<int:student_id>/assignments/batch")
    def add_student_assignments(student_id):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="A JSON request body is required."), 400
        try:
            assignments = assign_catalog_worksheets(student_id, payload.get("pdf_ids"))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        return jsonify(assignments=assignments), 201

    @app.post("/api/students/<int:student_id>/assignments/<int:assignment_id>/delete")
    def delete_student_assignment(student_id, assignment_id):
        result = get_db().execute(
            """
            DELETE FROM work.student_assignments
            WHERE id = %s AND student_id = %s
            RETURNING id
            """,
            (assignment_id, student_id),
        ).fetchone()
        if not result:
            return jsonify(error="This assignment no longer exists."), 404
        get_db().commit()
        return jsonify(deleted=True)

    @app.post("/api/students/<int:student_id>/assignments/<int:assignment_id>/hold")
    def hold_student_assignment(student_id, assignment_id):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="A JSON request body is required."), 400
        try:
            status = set_assignment_hold(
                student_id, assignment_id, payload.get("hold")
            )
        except ValueError as error:
            return jsonify(error=str(error)), 409
        return jsonify(status=status)

    @app.get("/api/assign/catalog/<subject_slug>")
    def catalog_assignment_hierarchy(subject_slug):
        return jsonify(topics=catalog_hierarchy(subject_slug))


app = create_app()


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5021")),
        debug=os.environ.get("FLASK_DEBUG", "").casefold()
        in ("1", "true", "yes", "on"),
    )
