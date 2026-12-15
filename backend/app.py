from datetime import datetime, timedelta
from pathlib import Path
import json
import sqlite3
import threading
import time
import winsound
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS


# =========================================================
# FLASK
# =========================================================

app = Flask(
    __name__,
    static_folder="../frontend",
    static_url_path=""
)

CORS(app)


# =========================================================
# ΔΙΑΔΡΟΜΗ ΒΑΣΗΣ
# =========================================================

DATABASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "database"
    / "allgasklima.db"
)

HISTORY_DATABASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "history"
    / "allgasklima_history.db"
)


# =========================================================
# ΣΥΝΔΕΣΗ ΒΑΣΗΣ
# =========================================================

def get_connection():
    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=10
    )
    connection.row_factory = sqlite3.Row
    return connection

def get_history_connection():
    connection = sqlite3.connect(
        HISTORY_DATABASE_PATH,
        timeout=10
    )
    connection.row_factory = sqlite3.Row
    return connection


# =========================================================
# ΒΟΗΘΗΤΙΚΕΣ ΣΥΝΑΡΤΗΣΕΙΣ
# =========================================================

def archive_old_orders():
    connection = get_connection()
    history_connection = get_history_connection()

    rows = connection.execute(
        """
        SELECT *
        FROM orders

        WHERE status IN (
            'completed',
            'cleared'
        )

        AND datetime(COALESCE(completed_at, created_at)) <= datetime(
            'now',
            '-24 hours'
        )
        """
    ).fetchall()
    
    archived = 0
    deleted = 0

    for row in rows:
        columns = ", ".join(row.keys())
        placeholders = ", ".join(["?"] * len(row.keys()))
        values = tuple(row)

        history_connection.execute(
            f"""
            INSERT OR IGNORE INTO orders_history
            ({columns})
            VALUES ({placeholders})
            """,
            values
        )
        history_connection.commit()

        found = history_connection.execute(
            """
            SELECT id
            FROM orders_history
            WHERE id = ?
            LIMIT 1
            """,
            (
                row["id"],
            )
        ).fetchone()

        if found:
            cursor = connection.execute(
                """
                DELETE FROM orders
                WHERE id = ?
                AND status IN (
                    'completed',
                    'cleared'
                )
                """,
                (
                    row["id"],
                )
            )

            connection.commit()

            if cursor.rowcount > 0:
                deleted += 1

            archived += 1

    history_connection.close()
    connection.close()

    return {
        "archived": archived,
        "deleted": deleted
    }

def archive_old_calls():
    connection = get_connection()
    history_connection = get_history_connection()

    rows = connection.execute(
        """
        SELECT *
        FROM call_history

        WHERE id NOT IN (
            SELECT id
            FROM call_history
            ORDER BY id DESC
            LIMIT 20
        )

        ORDER BY id ASC
        """
    ).fetchall()

    archived = 0
    deleted = 0

    for row in rows:
        history_connection.execute(
            """
            INSERT OR IGNORE
            INTO call_history_archive (
                id,
                phone,
                called_at,
                deleted
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                row["id"],
                row["phone"],
                row["called_at"],
                row["deleted"]
            )
        )

        history_connection.commit()

        found = history_connection.execute(
            """
            SELECT id
            FROM call_history_archive
            WHERE id = ?
            LIMIT 1
            """,
            (
                row["id"],
            )
        ).fetchone()

        if found:
            cursor = connection.execute(
                """
                DELETE FROM call_history
                WHERE id = ?
                """,
                (
                    row["id"],
                )
            )

            connection.commit()

            if cursor.rowcount > 0:
                deleted += 1

            archived += 1

    history_connection.close()
    connection.close()

    return {
        "archived": archived,
        "deleted": deleted
    }

notified_backend_reminders = set()


def reminder_worker():
    while True:
        try:
            connection = get_connection()

            rows = connection.execute(
                """
                SELECT
                    id,
                    scheduled_date,
                    scheduled_time,
                    reminder_minutes
                FROM orders
                WHERE status = 'scheduled'
                AND scheduled_date IS NOT NULL
                AND scheduled_time IS NOT NULL
                """
            ).fetchall()

            connection.close()

            now = datetime.now()
            should_ring = False

            for row in rows:
                try:
                    try:
                        delivery_time = datetime.strptime(
                            f"{row['scheduled_date']} {row['scheduled_time']}",
                            "%d/%m/%Y %H:%M"
                        )
                    except ValueError:
                        delivery_time = datetime.strptime(
                            f"{row['scheduled_date']} {row['scheduled_time']}",
                            "%d/%m/%y %H:%M"
                        )

                    reminder_minutes = int(
                        row["reminder_minutes"] or 0
                    )
                    reminder_time = (
                        delivery_time
                        - timedelta(minutes=reminder_minutes)
                    )

                    reminder_key = (
                        row["id"],
                        row["scheduled_date"],
                        row["scheduled_time"]
                    )

                    if (
                        now >= reminder_time
                        and reminder_key
                        not in notified_backend_reminders
                    ):
                        notified_backend_reminders.add(
                            reminder_key
                        )
                        should_ring = True

                except Exception as error:
                    print(
                        "REMINDER ROW ERROR:",
                        row["id"],
                        error
                    )

            if should_ring:
                sound_path = (
                    Path(__file__).resolve().parent.parent
                    / "frontend"
                    / "audio"
                    / "reminder.wav"
                )

                print(
    "RINGING REMINDER:",
    reminder_key
)

                winsound.PlaySound(
                    str(sound_path),
                    winsound.SND_FILENAME
                    | winsound.SND_ASYNC
                )

        except Exception as error:
            print(
                "REMINDER WORKER ERROR:",
                error
            )

        time.sleep(2)

def archive_worker():
    while True:
        try:
            result = archive_old_orders()

            calls_result = archive_old_calls()

            print(
                "AUTO ARCHIVE:",
                result,
                calls_result
            )

        except Exception as error:
            print(
                "AUTO ARCHIVE ERROR:",
                error
            )

        time.sleep(3600)

def safe_int(value, default=0):
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return default



def safe_non_negative_int(value):
    return max(
        0,
        safe_int(value, 0)
    )


def checkbox_value(data, key):
    value = data.get(key, False)

    if isinstance(value, bool):
        return 1 if value else 0

    if isinstance(value, int):
        return 1 if value else 0

    if isinstance(value, str):
        return (
            1
            if value.strip().lower()
            in ("true", "1", "yes", "on")
            else 0
        )

    return 0


def normalize_search_text(value):
    return str(value or "").strip().casefold()


# =========================================================
# ΑΡΧΙΚΟΠΟΙΗΣΗ CALL HISTORY
# =========================================================

def create_call_history_table():
    connection = get_connection()

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS call_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT NOT NULL,
            called_at TEXT NOT NULL,
            deleted INTEGER NOT NULL DEFAULT 0
        )
        """
    )

    connection.commit()

    columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(call_history)"
        ).fetchall()
    ]

    if "deleted" not in columns:
        connection.execute(
            """
            ALTER TABLE call_history
            ADD COLUMN deleted
            INTEGER NOT NULL DEFAULT 0
            """
        )
        connection.commit()

    connection.close()


# =========================================================
# ΠΕΔΙΑ ΠΕΛΑΤΩΝ
# =========================================================

def create_customer_columns():
    connection = get_connection()

    columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(customers)"
        ).fetchall()
    ]

    required_columns = {
        "cylinder_screw": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_clip": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_3kg": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_10_mix": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_10_propane": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_13kg": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_25kg": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_barrel": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_short": "INTEGER NOT NULL DEFAULT 0",
        "cylinder_tall": "INTEGER NOT NULL DEFAULT 0",
        "loan_heaters": "INTEGER NOT NULL DEFAULT 0",
        "loan_empty_cylinders": "INTEGER NOT NULL DEFAULT 0",
        "service_lpg": "INTEGER NOT NULL DEFAULT 0",
        "service_natural_gas": "INTEGER NOT NULL DEFAULT 0",
        "customer_type": "TEXT NOT NULL DEFAULT 'retail'",
        "home_order_quantities": "TEXT"
    }

    for column_name, column_definition in required_columns.items():
        if column_name not in columns:
            connection.execute(
                f"""
                ALTER TABLE customers
                ADD COLUMN {column_name} {column_definition}
                """
            )

    connection.commit()
    connection.close()


# =========================================================
# ΠΕΔΙΑ ΠΑΡΑΓΓΕΛΙΩΝ
# =========================================================

def create_order_extra_columns():
    connection = get_connection()

    columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(orders)"
        ).fetchall()
    ]

    required_columns = {
    "status": "TEXT DEFAULT 'new'",
    "scheduled_date": "TEXT",
    "scheduled_time": "TEXT",
    "reminder_minutes": "INTEGER DEFAULT 30",
    "loan_heaters": "INTEGER NOT NULL DEFAULT 0",
    "loan_empty_cylinders": "INTEGER NOT NULL DEFAULT 0",
    "service_lpg": "INTEGER NOT NULL DEFAULT 0",
    "service_natural_gas": "INTEGER NOT NULL DEFAULT 0"
}

    for column_name, column_definition in required_columns.items():
        if column_name not in columns:
            connection.execute(
                f"""
                ALTER TABLE orders
                ADD COLUMN {column_name} {column_definition}
                """
            )

    connection.commit()
    connection.close()


# =========================================================
# ΕΥΡΕΣΗ ΠΕΛΑΤΗ ΑΠΟ ΤΗΛΕΦΩΝΟ
# =========================================================

def get_customer_by_phone(phone):
    phone = str(phone or "").strip()

    if phone.startswith("+30") and len(phone) == 13:
        phone = phone[3:]
    elif phone.startswith("0030") and len(phone) == 14:
        phone = phone[4:]

    if not phone:
        return None

    connection = get_connection()

    customer = connection.execute(
        """
        SELECT *
        FROM customers
        WHERE phone1 = ?
           OR phone2 = ?
           OR phone3 = ?
        LIMIT 1
        """,
        (phone, phone, phone)
    ).fetchone()

    connection.close()

    return customer


# =========================================================
# ΕΛΕΓΧΟΣ ΔΙΠΛΟΥ ΤΗΛΕΦΩΝΟΥ
# =========================================================

def find_customer_with_phones(
    phones,
    exclude_customer_id=None
):
    clean_phones = [
        str(phone).strip()
        for phone in phones
        if str(phone or "").strip()
    ]

    if not clean_phones:
        return None

    connection = get_connection()

    conditions = []
    parameters = []

    for phone in clean_phones:
        conditions.append(
            "(phone1 = ? OR phone2 = ? OR phone3 = ?)"
        )

        parameters.extend(
            [
                phone,
                phone,
                phone
            ]
        )

    query = (
        "SELECT * FROM customers WHERE ("
        + " OR ".join(conditions)
        + ")"
    )

    if exclude_customer_id is not None:
        query += " AND id != ?"
        parameters.append(
            exclude_customer_id
        )

    query += " LIMIT 1"

    customer = connection.execute(
        query,
        parameters
    ).fetchone()

    connection.close()

    return customer


# =========================================================
# ΚΑΘΑΡΙΣΜΟΣ ΔΕΔΟΜΕΝΩΝ ΠΕΛΑΤΗ
# =========================================================

def parse_customer_data(data):
    customer_type = str(
        data.get("customer_type") or "retail"
    ).strip().lower()

    if customer_type not in (
        "retail",
        "wholesale"
    ):
        customer_type = "retail"

    return {
        "fullname":
            str(
                data.get("fullname") or ""
            ).strip(),

        "phone1":
            str(
                data.get("phone1") or ""
            ).strip(),

        "phone2":
            str(
                data.get("phone2") or ""
            ).strip(),

        "phone3":
            str(
                data.get("phone3") or ""
            ).strip(),

        "area":
            str(
                data.get("area") or ""
            ).strip(),

        "address":
            str(
                data.get("address") or ""
            ).strip(),

        "latitude":
            data.get("latitude"),

        "longitude":
            data.get("longitude"),


        "floor":
            str(
                data.get("floor") or ""
            ).strip(),

        "notes":
            str(
                data.get("notes") or ""
            ).strip(),

        "cylinder_screw":
            checkbox_value(
                data,
                "cylinder_screw"
            ),

        "cylinder_clip":
            checkbox_value(
                data,
                "cylinder_clip"
            ),

        "cylinder_3kg":
            checkbox_value(
                data,
                "cylinder_3kg"
            ),

        "cylinder_10_mix":
            checkbox_value(
                data,
                "cylinder_10_mix"
            ),

        "cylinder_10_propane":
            checkbox_value(
                data,
                "cylinder_10_propane"
            ),

        "cylinder_13kg":
            checkbox_value(
                data,
                "cylinder_13kg"
            ),

        "cylinder_25kg":
            checkbox_value(
                data,
                "cylinder_25kg"
            ),

        "cylinder_barrel":
            checkbox_value(
                data,
                "cylinder_barrel"
            ),

        "cylinder_short":
            checkbox_value(
                data,
                "cylinder_short"
            ),

        "cylinder_tall":
            checkbox_value(
                data,
                "cylinder_tall"
            ),

        "loan_heaters":
            safe_non_negative_int(
                data.get(
                    "loan_heaters"
                )
            ),

        "loan_empty_cylinders":
            safe_non_negative_int(
                data.get(
                    "loan_empty_cylinders"
                )
            ),
                    "service_lpg":
            checkbox_value(
                data,
                "service_lpg"
            ),

        "service_natural_gas":
            checkbox_value(
                data,
                "service_natural_gas"
            ),

        "customer_type":
            customer_type
    }


# =========================================================
# ΜΟΡΦΟΠΟΙΗΣΗ ΚΛΗΣΗΣ
# =========================================================

def make_call_response(call_row):
    phone = call_row["phone"]

    called_at = datetime.fromisoformat(
            call_row["called_at"]
        )

    customer = get_customer_by_phone(
            phone
        )

    return {
        "id":
            call_row["id"],

        "phone":
            phone,

        "date":
            called_at.strftime(
                "%d/%m/%Y"
            ),

        "time":
            called_at.strftime(
                "%H:%M:%S"
            ),

        "timestamp":
            called_at.isoformat(),

        "found":
            customer is not None,

        "customer_name":
            (
                customer["fullname"]
                if customer is not None
                else None
            ),

        "deleted":
            bool(
                call_row["deleted"]
            )
    }


# =========================================================
# ΑΡΧΙΚΗ
# =========================================================

@app.route("/")
def index():
    return send_from_directory(
        "../frontend",
        "index.html"
    )


# =========================================================
# ΕΥΡΕΤΗΡΙΟ ΠΕΛΑΤΩΝ
# =========================================================

@app.get("/api/customers")
def get_customers():
    connection = get_connection()

    customers = connection.execute(
            """
            SELECT *
            FROM customers
            ORDER BY id DESC
            """
        ).fetchall()

    connection.close()

    return jsonify({
        "success":
            True,

        "customers":
            [
                dict(customer)
                for customer
                in customers
            ]
    })


# =========================================================
# ΑΝΑΖΗΤΗΣΗ ΠΕΛΑΤΗ
# =========================================================

@app.get("/api/customer")
def find_customer():
    search_text = str(
            request.args.get(
                "phone",
                ""
            )
        ).strip()

    if not search_text:
        return jsonify({
            "success":
                False,

            "message":
                (
                    "Γράψε τηλέφωνο, όνομα, περιοχή "
                    "ή διεύθυνση."
                )
        }), 400

    customer = get_customer_by_phone(
            search_text
        )

    if customer is not None:
        return jsonify({
            "success":
                True,

            "found":
                True,

            "multiple":
                False,

            "customer":
                dict(customer)
        })

    connection = get_connection()

    rows = connection.execute(
            """
            SELECT *
            FROM customers
            ORDER BY fullname ASC
            """
        ).fetchall()

    connection.close()

    wanted = normalize_search_text(
            search_text
        )

    customers = []

    for row in rows:
        fields = [
            row["fullname"],
            row["phone1"],
            row["phone2"],
            row["phone3"],
            row["area"],
            row["address"]
        ]

        found = any(
                wanted
                in normalize_search_text(
                    field
                )

                for field
                in fields

                if field is not None
            )

        if found:
            customers.append(
                row
            )

        if len(customers) >= 20:
            break

    if len(customers) == 0:
        return jsonify({
            "success":
                True,

            "found":
                False,

            "multiple":
                False,

            "search_text":
                search_text
        })

    if len(customers) == 1:
        return jsonify({
            "success":
                True,

            "found":
                True,

            "multiple":
                False,

            "customer":
                dict(
                    customers[0]
                )
        })

    return jsonify({
        "success":
            True,

        "found":
            False,

        "multiple":
            True,

        "message":
            (
                "Βρέθηκαν περισσότεροι πελάτες. "
                "Γράψε τηλέφωνο ή πιο συγκεκριμένα στοιχεία."
            )
    })


# =========================================================
# ΔΗΜΙΟΥΡΓΙΑ ΠΕΛΑΤΗ
# =========================================================

DELIVERY_FIELDS = (
    "delivery_3kg",
    "delivery_10kg_mix",
    "delivery_10kg_propane",
    "delivery_13kg",
    "delivery_25kg",
)


def remember_home_order(connection, customer_id, delivery):
    quantities = {
        field: safe_non_negative_int(delivery.get(field))
        for field in DELIVERY_FIELDS
    }
    if customer_id and any(quantities.values()):
        connection.execute(
            """
            UPDATE customers
            SET home_order_quantities = ?
            WHERE id = ?
            """,
            (json.dumps(quantities), customer_id),
        )


@app.post("/api/customer")
def create_customer():
    data = request.get_json(
            silent=True
        ) or {}

    customer_data = parse_customer_data(
            data
        )

    if not customer_data[
        "fullname"
    ]:
        return jsonify({
            "success":
                False,

            "message":
                "Το ονοματεπώνυμο είναι υποχρεωτικό."
        }), 400

    if not customer_data[
        "phone1"
    ]:
        return jsonify({
            "success":
                False,

            "message":
                "Το κύριο τηλέφωνο είναι υποχρεωτικό."
        }), 400

    duplicate = find_customer_with_phones(
            [
                customer_data[
                    "phone1"
                ],

                customer_data[
                    "phone2"
                ],

                customer_data[
                    "phone3"
                ]
            ]
        )

    if duplicate is not None:
        return jsonify({
            "success":
                False,

            "message":
                (
                    "Υπάρχει ήδη πελάτης "
                    "με ένα από αυτά τα τηλέφωνα."
                )
        }), 409

    connection = get_connection()

    try:
        cursor = connection.execute(
                """
                INSERT INTO customers (

                    fullname,
                    phone1,
                    phone2,
                    phone3,
                    area,
                    address,
                    latitude,
                    longitude,
                    floor,
                    notes,

                    cylinder_screw,
                    cylinder_clip,
                    cylinder_3kg,
                    cylinder_10_mix,
                    cylinder_10_propane,
                    cylinder_13kg,
                    cylinder_25kg,

                    cylinder_barrel,
                    cylinder_short,
                    cylinder_tall,

                    loan_heaters,
                    loan_empty_cylinders,
                    service_lpg,
                    service_natural_gas,
                    customer_type
                )

                VALUES (

                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,

                    ?, ?, ?, ?, ?, ?, ?,

                    ?, ?, ?,

                    ?, ?, ?, ?, ?
                )
                """,
                (
                    customer_data[
                        "fullname"
                    ],

                    customer_data[
                        "phone1"
                    ],

                    customer_data[
                        "phone2"
                    ] or None,

                    customer_data[
                        "phone3"
                    ] or None,

                    customer_data[
                        "area"
                    ] or None,

                    customer_data[
                        "address"
                    ] or None,

                    customer_data[
                        "latitude"
                    ],

                    customer_data[
                        "longitude"
                    ],


                    customer_data[
                        "floor"
                    ] or None,

                    customer_data[
                        "notes"
                    ] or None,

                    customer_data[
                        "cylinder_screw"
                    ],

                    customer_data[
                        "cylinder_clip"
                    ],

                    customer_data[
                        "cylinder_3kg"
                    ],

                    customer_data[
                        "cylinder_10_mix"
                    ],

                    customer_data[
                        "cylinder_10_propane"
                    ],

                    customer_data[
                        "cylinder_13kg"
                    ],

                    customer_data[
                        "cylinder_25kg"
                    ],

                    customer_data[
                        "cylinder_barrel"
                    ],

                    customer_data[
                        "cylinder_short"
                    ],

                    customer_data[
                        "cylinder_tall"
                    ],

                    customer_data[
                        "loan_heaters"
                    ],

                    customer_data[
                        "loan_empty_cylinders"
                    ],
                    customer_data[
                        "service_lpg"
                    ],

                    customer_data[
                        "service_natural_gas"
                    ],
                    customer_data[
                        "customer_type"
                    ]
                )
            )

        customer_id = cursor.lastrowid
        remember_home_order(connection, customer_id, data)
        connection.commit()

        customer = connection.execute(
                """
                SELECT *
                FROM customers
                WHERE id = ?
                LIMIT 1
                """,
                (
                    customer_id,
                )
            ).fetchone()

    except sqlite3.IntegrityError:
        connection.close()

        return jsonify({
            "success":
                False,

            "message":
                (
                    "Υπάρχει ήδη πελάτης "
                    "με ένα από αυτά τα τηλέφωνα."
                )
        }), 409

    connection.close()

    return jsonify({
        "success":
            True,

        "message":
            "Ο πελάτης αποθηκεύτηκε σωστά.",

        "customer":
            dict(customer)
    }), 201


# =========================================================
# ΕΝΗΜΕΡΩΣΗ ΠΕΛΑΤΗ
# =========================================================

@app.put(
    "/api/customer/<int:customer_id>"
)
def update_customer(
    customer_id
):
    data = request.get_json(
            silent=True
        ) or {}

    customer_data = parse_customer_data(
            data
        )

    if not customer_data[
        "fullname"
    ]:
        return jsonify({
            "success":
                False,

            "message":
                "Το ονοματεπώνυμο είναι υποχρεωτικό."
        }), 400

    if not customer_data[
        "phone1"
    ]:
        return jsonify({
            "success":
                False,

            "message":
                "Το κύριο τηλέφωνο είναι υποχρεωτικό."
        }), 400

    connection = get_connection()

    existing = connection.execute(
            """
            SELECT id
            FROM customers
            WHERE id = ?
            LIMIT 1
            """,
            (
                customer_id,
            )
        ).fetchone()

    connection.close()

    if existing is None:
        return jsonify({
            "success":
                False,

            "message":
                "Ο πελάτης δεν βρέθηκε."
        }), 404

    duplicate = find_customer_with_phones(
            [
                customer_data[
                    "phone1"
                ],

                customer_data[
                    "phone2"
                ],

                customer_data[
                    "phone3"
                ]
            ],
            exclude_customer_id=customer_id
        )

    if duplicate is not None:
        return jsonify({
            "success":
                False,

            "message":
                (
                    "Υπάρχει άλλος πελάτης "
                    "με ένα από αυτά τα τηλέφωνα."
                )
        }), 409

    connection = get_connection()

    try:
        connection.execute(
            """
            UPDATE customers

            SET

                fullname = ?,
                phone1 = ?,
                phone2 = ?,
                phone3 = ?,
                area = ?,
                address = ?,
                latitude = ?,
                longitude = ?,
                floor = ?,
                notes = ?,

                cylinder_screw = ?,
                cylinder_clip = ?,
                cylinder_3kg = ?,
                cylinder_10_mix = ?,
                cylinder_10_propane = ?,
                cylinder_13kg = ?,
                cylinder_25kg = ?,

                cylinder_barrel = ?,
                cylinder_short = ?,
                cylinder_tall = ?,

                                loan_heaters = ?,
                loan_empty_cylinders = ?,
                service_lpg = ?,
                service_natural_gas = ?,
                customer_type = ?

            WHERE id = ?
            """,
            (
                customer_data[
                    "fullname"
                ],

                customer_data[
                    "phone1"
                ],

                customer_data[
                    "phone2"
                ] or None,

                customer_data[
                    "phone3"
                ] or None,

                customer_data[
                    "area"
                ] or None,

                customer_data[
                    "address"
                ] or None,

                customer_data[
                    "latitude"
                ],

                customer_data[
                    "longitude"
                ],

                customer_data[
                    "floor"
                ] or None,

                customer_data[
                    "notes"
                ] or None,

                customer_data[
                    "cylinder_screw"
                ],

                customer_data[
                    "cylinder_clip"
                ],

                customer_data[
                    "cylinder_3kg"
                ],

                customer_data[
                    "cylinder_10_mix"
                ],

                customer_data[
                    "cylinder_10_propane"
                ],

                customer_data[
                    "cylinder_13kg"
                ],

                customer_data[
                    "cylinder_25kg"
                ],

                customer_data[
                    "cylinder_barrel"
                ],

                customer_data[
                    "cylinder_short"
                ],

                customer_data[
                    "cylinder_tall"
                ],

                customer_data[
                    "loan_heaters"
                ],

                customer_data[
                    "loan_empty_cylinders"
                ],
                customer_data[
                    "service_lpg"
                ],

                customer_data[
                    "service_natural_gas"
                ],
                customer_data[
                    "customer_type"
                ],

                customer_id
            )
        )

        remember_home_order(connection, customer_id, data)
        connection.commit()

        customer = connection.execute(
                """
                SELECT *
                FROM customers
                WHERE id = ?
                LIMIT 1
                """,
                (
                    customer_id,
                )
            ).fetchone()

    except sqlite3.IntegrityError:
        connection.close()

        return jsonify({
            "success":
                False,

            "message":
                (
                    "Υπάρχει ήδη πελάτης "
                    "με ένα από αυτά τα τηλέφωνα."
                )
        }), 409

    connection.close()

    return jsonify({
        "success":
            True,

        "message":
            "Τα στοιχεία του πελάτη ενημερώθηκαν σωστά.",

        "customer":
            dict(customer)
    })


# =========================================================
# ΔΙΑΓΡΑΦΗ ΠΕΛΑΤΗ
# =========================================================

@app.delete(
    "/api/customer/<int:customer_id>"
)
def delete_customer(
    customer_id
):
    connection = get_connection()

    customer = connection.execute(
            """
            SELECT id
            FROM customers
            WHERE id = ?
            LIMIT 1
            """,
            (
                customer_id,
            )
        ).fetchone()

    if customer is None:
        connection.close()

        return jsonify({
            "success":
                False,

            "message":
                "Ο πελάτης δεν βρέθηκε."
        }), 404

    connection.execute(
        """
        DELETE FROM customers
        WHERE id = ?
        """,
        (
            customer_id,
        )
    )

    connection.commit()
    connection.close()

    return jsonify({
        "success":
            True,

        "message":
            "Ο πελάτης διαγράφηκε επιτυχώς."
    })


# =========================================================
# ΕΙΣΕΡΧΟΜΕΝΗ ΚΛΗΣΗ
# =========================================================

@app.post(
    "/api/incoming-call"
)
def incoming_call():
    data = request.get_json(
            silent=True
        ) or {}

    phone = str(
            data.get(
                "phone"
            ) or ""
        ).strip()

    if not phone:
        return jsonify({
            "success":
                False,

            "message":
                "Δεν δόθηκε αριθμός."
        }), 400

    now = datetime.now().astimezone()

    connection = get_connection()

    cursor = connection.execute(
            """
            INSERT INTO call_history (
                phone,
                called_at
            )
            VALUES (?, ?)
            """,
            (
                phone,
                now.isoformat()
            )
        )

    connection.commit()

    call_id = cursor.lastrowid

    call_row = connection.execute(
            """
            SELECT *
            FROM call_history
            WHERE id = ?
            LIMIT 1
            """,
            (
                call_id,
            )
        ).fetchone()

    connection.close()

    call_data = make_call_response(
            call_row
        )

    customer = get_customer_by_phone(
            phone
        )

    if customer is not None:
        print(
            f"{call_data['date']} "
            f"{call_data['time']} - "
            f"Αναγνωρίστηκε πελάτης: "
            f"{customer['fullname']}",
            flush=True
        )

        return jsonify({
            "success":
                True,

            "found":
                True,

            "call":
                call_data,

            "customer":
                dict(customer)
        }), 201

    print(
        f"{call_data['date']} "
        f"{call_data['time']} - "
        f"Άγνωστος αριθμός: {phone}",
        flush=True
    )

    return jsonify({
        "success":
            True,

        "found":
            False,

        "call":
            call_data,

        "phone":
            phone
    }), 201


# =========================================================
# ΤΕΛΕΥΤΑΙΑ ΚΛΗΣΗ
# =========================================================

@app.get(
    "/api/latest-call"
)
def get_latest_call():
    connection = get_connection()

    call_row = connection.execute(
            """
            SELECT *
            FROM call_history
            WHERE deleted = 0
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()

    connection.close()

    if call_row is None:
        return jsonify({
            "success":
                True,

            "has_call":
                False
        })

    return jsonify({
        "success":
            True,

        "has_call":
            True,

        "call":
            make_call_response(
                call_row
            )
    })


# =========================================================
# ΙΣΤΟΡΙΚΟ ΚΛΗΣΕΩΝ
# =========================================================

@app.get(
    "/api/calls"
)
def get_call_history():
    limit = safe_int(
            request.args.get(
                "limit",
                "50"
            ),
            50
        )

    limit = max(
            1,
            min(
                limit,
                200
            )
        )

    connection = get_connection()

    call_rows = connection.execute(
            """
            SELECT *
            FROM call_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (
                limit,
            )
        ).fetchall()

    connection.close()

    calls = [
        make_call_response(
            call_row
        )
        for call_row
        in call_rows
    ]

    return jsonify({
        "success":
            True,

        "calls":
            calls
    })


# =========================================================
# ΔΙΑΓΡΑΦΗ ΚΛΗΣΗΣ
# =========================================================

@app.delete(
    "/api/calls/<int:call_id>"
)
def delete_call(
    call_id
):
    connection = get_connection()

    cursor = connection.execute(
            """
            UPDATE call_history
            SET deleted = 1
            WHERE id = ?
            """,
            (
                call_id,
            )
        )

    connection.commit()

    deleted = cursor.rowcount > 0

    connection.close()

    if not deleted:
        return jsonify({
            "success":
                False,

            "message":
                "Η κλήση δεν βρέθηκε."
        }), 404

    return jsonify({
        "success":
            True,

        "message":
            "Η κλήση μεταφέρθηκε στα διαγραμμένα."
    })


# =========================================================
# ΕΠΑΝΑΦΟΡΑ ΚΛΗΣΗΣ
# =========================================================

@app.post(
    "/api/calls/<int:call_id>/restore"
)
def restore_call(
    call_id
):
    connection = get_connection()

    cursor = connection.execute(
            """
            UPDATE call_history
            SET deleted = 0
            WHERE id = ?
            """,
            (
                call_id,
            )
        )

    connection.commit()

    restored = cursor.rowcount > 0

    connection.close()

    if not restored:
        return jsonify({
            "success":
                False,

            "message":
                "Η κλήση δεν βρέθηκε."
        }), 404

    return jsonify({
        "success":
            True,

        "message":
            "Η κλήση επαναφέρθηκε."
    })


# =========================================================
# ΑΠΟΘΗΚΕΥΣΗ ΠΑΡΑΓΓΕΛΙΑΣ
# =========================================================

@app.post(
    "/api/orders"
)
def save_order():
    data = request.get_json(
            silent=True
        ) or {}

    fullname = str(
            data.get(
                "fullname"
            ) or ""
        ).strip()

    phone1 = str(
            data.get(
                "phone1"
            ) or ""
        ).strip()

    phone2 = str(
            data.get(
                "phone2"
            ) or ""
        ).strip()

    phone3 = str(
            data.get(
                "phone3"
            ) or ""
        ).strip()

    area = str(
            data.get(
                "area"
            ) or ""
        ).strip()

    address = str(
            data.get(
                "address"
            ) or ""
        ).strip()

    floor = str(
            data.get(
                "floor"
            ) or ""
        ).strip()

    notes = str(
            data.get(
                "notes"
            ) or ""
        ).strip()

    order_notes = str(
            data.get(
                "order_notes"
            ) or ""
        ).strip()

    if (
        not fullname
        or not phone1
    ):
        return jsonify({
            "success":
                False,

            "message":
                (
                    "Χρειάζονται ονοματεπώνυμο "
                    "και κύριο τηλέφωνο."
                )
        }), 400

    connection = get_connection()

    customer_row = connection.execute(
            """
            SELECT id
            FROM customers
            WHERE phone1 = ?
               OR phone2 = ?
               OR phone3 = ?
            LIMIT 1
            """,
            (
                phone1,
                phone1,
                phone1
            )
        ).fetchone()

    customer_id = (
        customer_row["id"]
        if customer_row
        else None
    )

    cursor = connection.execute(
            """
            INSERT INTO orders (

                customer_id,
                fullname,
                phone1,
                phone2,
                phone3,
                area,
                address,
                floor,
                notes,

                delivery_3kg,
                delivery_10kg_mix,
                delivery_10kg_propane,
                delivery_13kg,
                delivery_25kg,

                return_3kg,
                return_10kg_mix,
                return_10kg_propane,
                return_13kg,
                return_25kg,

                loan_heaters,
                loan_empty_cylinders,
                service_lpg,
                service_natural_gas,
                order_notes,
                status
            )

            VALUES (

                ?, ?, ?, ?, ?, ?, ?, ?, ?,

                ?, ?, ?, ?, ?,

                ?, ?, ?, ?, ?,

                ?, ?, ?, ?,

                ?,
                'new'
            )
            """,
            (
                customer_id,
                fullname,
                phone1,
                phone2 or None,
                phone3 or None,
                area or None,
                address or None,
                floor or None,
                notes or None,

                safe_non_negative_int(
                    data.get(
                        "delivery_3kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "delivery_10kg_mix"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "delivery_10kg_propane"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "delivery_13kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "delivery_25kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_3kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_10kg_mix"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_10kg_propane"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_13kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_25kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "loan_heaters"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "loan_empty_cylinders"
                    )
                ),

                checkbox_value(
                    data,
                    "service_lpg"
                ),

                checkbox_value(
                    data,
                    "service_natural_gas"
                ),

                order_notes
            )
        )

    order_id = cursor.lastrowid
    remember_home_order(connection, customer_id, data)

    customer_defaults = connection.execute(
        "SELECT home_order_quantities FROM customers WHERE id = ?",
        (customer_id,),
    ).fetchone()
    connection.commit()

    connection.close()

    return jsonify({
        "success":
            True,

        "customer_id": customer_id,
        "home_order_quantities": (
            customer_defaults["home_order_quantities"] if customer_defaults else None
        ),

        "order_id":
            order_id,

        "message":
            "Η παραγγελία αποθηκεύτηκε."
    })


# Use the same selection for the list, its count, and its bulk clear.
TODAY_ORDERS_FILTER = """
    ((COALESCE(status, 'new') NOT IN ('cleared', 'scheduled')
    AND (
        DATE(created_at, 'localtime') = DATE('now', 'localtime')
        OR (
            DATE(created_at, 'localtime') < DATE('now', 'localtime')
            AND DATE(created_at, 'localtime') >= '2026-12-03'
            AND COALESCE(status, 'new') IN ('new', 'in_delivery')
        )
    )) OR (status = 'scheduled' AND datetime((CASE WHEN length(scheduled_date)=8 THEN '20' ELSE '' END) || substr(scheduled_date,7) || '-' || substr(scheduled_date,4,2) || '-' || substr(scheduled_date,1,2) || ' ' || scheduled_time) <= datetime('now', 'localtime')) OR (status = 'completed' AND DATE(completed_at, 'localtime') = DATE('now', 'localtime')))
"""


# =========================================================
# ΠΛΗΘΟΣ ΣΗΜΕΡΙΝΩΝ ΠΑΡΑΓΓΕΛΙΩΝ
# =========================================================

@app.get(
    "/api/orders/today-count"
)
def get_today_orders_count():
    connection = get_connection()

    row = connection.execute(
            f"""
            SELECT COUNT(*) AS total

            FROM orders

            WHERE {TODAY_ORDERS_FILTER}
            """
        ).fetchone()

    connection.close()

    return jsonify({
        "success":
            True,

        "count":
            (
                row["total"]
                if row
                else 0
            )
    })


# =========================================================
# ΣΗΜΕΡΙΝΕΣ ΠΑΡΑΓΓΕΛΙΕΣ
# =========================================================

@app.get(
    "/api/orders/today"
)
def get_today_orders():
    connection = get_connection()

    rows = connection.execute(
            f"""
            SELECT *

            FROM orders

            WHERE {TODAY_ORDERS_FILTER}
            ORDER BY
                created_at DESC,
                id DESC
            """
        ).fetchall()

    connection.close()

    return jsonify({
        "success":
            True,

        "orders":
            [
                dict(row)
                for row
                in rows
            ]
    })


# =========================================================
# ΙΣΤΟΡΙΚΟ ΠΑΡΑΓΓΕΛΙΩΝ ΠΕΛΑΤΗ
# =========================================================


@app.get("/api/customers/history")
def get_all_customers_history():
    from flask import request
    from datetime import date

    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()

    try:
        if date_from:
            date.fromisoformat(date_from)
        if date_to:
            date.fromisoformat(date_to)
        if date_from and date_to and date_from > date_to:
            raise ValueError()
    except ValueError:
        return jsonify({"success": False, "message": "Invalid date range"}), 400

    conditions = []
    params = []

    if date_from:
        conditions.append("date(created_at) >= ?")
        params.append(date_from)

    if date_to:
        conditions.append("date(created_at) <= ?")
        params.append(date_to)

    where = " WHERE " + " AND ".join(conditions) if conditions else ""

    connection = get_connection()
    history_connection = get_history_connection()

    try:
        active = connection.execute(
            "SELECT * FROM orders" + where, params
        ).fetchall()

        archived = history_connection.execute(
            "SELECT * FROM orders_history" + where, params
        ).fetchall()

        rows = [dict(row) for row in list(active) + list(archived)]

        rows.sort(
            key=lambda row: (
                row.get("created_at") or "",
                row.get("id") or 0
            ),
            reverse=True
        )

        return jsonify({
            "success": True,
            "count": len(rows),
            "history": rows
        })
    finally:
        history_connection.close()
        connection.close()


@app.get(
    "/api/customer/<int:customer_id>/history"
)
def get_customer_history(
    customer_id
):
    connection = get_connection()

    customer = connection.execute(
            """
            SELECT *
            FROM customers
            WHERE id = ?
            LIMIT 1
            """,
            (
                customer_id,
            )
        ).fetchone()

    if not customer:
        connection.close()

        return jsonify({
            "success":
                False,

            "message":
                "Ο πελάτης δεν βρέθηκε."
        }), 404

    active_rows = connection.execute(
            """
            SELECT *

            FROM orders

            WHERE customer_id = ?

            ORDER BY
                created_at DESC,
                id DESC
            """,
            (
                customer_id,
            )
        ).fetchall()

    history_connection = get_history_connection()

    archived_rows = history_connection.execute(
            """
            SELECT *

            FROM orders_history

            WHERE customer_id = ?

            ORDER BY
                created_at DESC,
                id DESC
            """,
            (
                customer_id,
            )
        ).fetchall()

    history_connection.close()
    connection.close()

    rows = list(active_rows) + list(archived_rows)

    rows.sort(
        key=lambda row: (
            row["created_at"] or "",
            row["id"] or 0
        ),
        reverse=True
    )
        

    return jsonify({
        "success":
            True,

        "customer":
            dict(customer),

        "history":
            [
                dict(row)
                for row
                in rows
            ]
    })


# =========================================================
# ΑΠΟΣΤΟΛΗ ΣΤΟΝ ΟΔΗΓΟ
# =========================================================

@app.post(
    "/api/orders/<int:order_id>/send-to-driver"
)
def send_order_to_driver(
    order_id
):
    connection = get_connection()

    order = connection.execute(
            """
            SELECT id
            FROM orders
            WHERE id = ?
              AND COALESCE(status, 'new') != 'cleared'
            LIMIT 1
            """,
            (
                order_id,
            )
        ).fetchone()

    if not order:
        connection.close()

        return jsonify({
            "success":
                False,

            "message":
                "Η παραγγελία δεν βρέθηκε."
        }), 404

    connection.execute(
        """
        UPDATE orders
        SET status = 'in_delivery'
        WHERE id = ?
        AND COALESCE(status, 'new') != 'cleared'
        """,
        (
            order_id,
        )
    )

    connection.commit()
    connection.close()

    return jsonify({
        "success":
            True,

        "message":
            "Η παραγγελία πέρασε σε διανομή."
    })


# =========================================================
# ΟΛΟΚΛΗΡΩΣΗ ΠΑΡΑΓΓΕΛΙΑΣ
# =========================================================

@app.post(
    "/api/orders/<int:order_id>/complete"
)
def complete_order(
    order_id
):
    connection = get_connection()

    cursor = connection.execute(
            """
            UPDATE orders
            SET status = 'completed', completed_at = COALESCE(completed_at, CURRENT_TIMESTAMP)
            WHERE id = ?
            AND COALESCE(status, 'new') != 'cleared'
            """,
            (
                order_id,
            )
        )

    connection.commit()

    updated = cursor.rowcount

    connection.close()

    if updated == 0:
        return jsonify({
            "success":
                False,

            "message":
                "Η παραγγελία δεν βρέθηκε."
        }), 404

    return jsonify({
        "success":
            True,

        "updated":
            updated
    })


# =========================================================
# ΔΙΑΓΡΑΦΗ ΜΙΑΣ ΣΗΜΕΡΙΝΗΣ ΠΑΡΑΓΓΕΛΙΑΣ
# =========================================================

@app.post(
    "/api/orders/<int:order_id>/remove-from-today"
)
def delete_order(
    order_id
):
    connection = get_connection()

    cursor = connection.execute(
        f"""
        UPDATE orders
        SET status = 'cleared'
        WHERE id = ?
        AND {TODAY_ORDERS_FILTER}
        """,
        (
            order_id,
        )
    )

    connection.commit()

    deleted = cursor.rowcount

    connection.close()

    if deleted == 0:
        return jsonify({
            "success": False,
            "message": "Η παραγγελία δεν βρέθηκε."
        }), 404

    return jsonify({
        "success": True,
        "message": "Η παραγγελία αφαιρέθηκε από τις σημερινές και παραμένει στο ιστορικό."
    })

# =========================================================
# ΚΑΘΑΡΙΣΜΟΣ ΣΗΜΕΡΙΝΩΝ ΠΑΡΑΓΓΕΛΙΩΝ
# =========================================================

@app.post(
    "/api/orders/today/clear"
)
def clear_today_orders():
    connection = get_connection()

    cursor = connection.execute(
            f"""
            UPDATE orders

            SET status = 'cleared'

            WHERE {TODAY_ORDERS_FILTER}
            """
        )

    connection.commit()

    cleared = cursor.rowcount

    connection.close()

    return jsonify({
        "success":
            True,

        "cleared":
            cleared
    })


# =========================================================
# ΠΡΟΓΡΑΜΜΑΤΙΣΜΕΝΗ ΠΑΡΑΓΓΕΛΙΑ
# =========================================================

@app.post(
    "/api/orders/scheduled"
)
def save_scheduled_order():
    data = request.get_json(
            silent=True
        ) or {}

    fullname = str(
            data.get(
                "fullname"
            ) or ""
        ).strip()

    phone1 = str(
            data.get(
                "phone1"
            ) or ""
        ).strip()

    phone2 = str(
            data.get(
                "phone2"
            ) or ""
        ).strip()

    phone3 = str(
            data.get(
                "phone3"
            ) or ""
        ).strip()

    area = str(
            data.get(
                "area"
            ) or ""
        ).strip()

    address = str(
            data.get(
                "address"
            ) or ""
        ).strip()

    floor = str(
            data.get(
                "floor"
            ) or ""
        ).strip()

    notes = str(
            data.get(
                "notes"
            ) or ""
        ).strip()

    order_notes = str(
            data.get(
                "order_notes"
            ) or ""
        ).strip()

    scheduled_date = str(
            data.get(
                "scheduled_date"
            ) or ""
        ).strip()

    scheduled_time = str(
            data.get(
                "scheduled_time"
            ) or ""
        ).strip()

    reminder_minutes = safe_non_negative_int(
            data.get(
                "reminder_minutes"
            ) or 30
        )

    if (
        not fullname
        or not phone1
    ):
        return jsonify({
            "success":
                False,

            "message":
                (
                    "Χρειάζονται ονοματεπώνυμο "
                    "και κύριο τηλέφωνο."
                )
        }), 400

    if (
        not scheduled_date
        or not scheduled_time
    ):
        return jsonify({
            "success":
                False,

            "message":
                (
                    "Χρειάζονται ημερομηνία "
                    "και ώρα παράδοσης."
                )
        }), 400

    connection = get_connection()

    customer_row = connection.execute(
            """
            SELECT id
            FROM customers

            WHERE phone1 = ?
               OR phone2 = ?
               OR phone3 = ?

            LIMIT 1
            """,
            (
                phone1,
                phone1,
                phone1
            )
        ).fetchone()

    customer_id = (
        customer_row["id"]
        if customer_row
        else None
    )

    cursor = connection.execute(
            """
            INSERT INTO orders (

                customer_id,
                fullname,
                phone1,
                phone2,
                phone3,
                area,
                address,
                floor,
                notes,

                delivery_3kg,
                delivery_10kg_mix,
                delivery_10kg_propane,
                delivery_13kg,
                delivery_25kg,

                return_3kg,
                return_10kg_mix,
                return_10kg_propane,
                return_13kg,
                return_25kg,

                loan_heaters,
                loan_empty_cylinders,

                service_lpg,
                service_natural_gas,

                order_notes,
                status,

                scheduled_date,
                scheduled_time,
                reminder_minutes
            )

            VALUES (

                ?, ?, ?, ?, ?, ?, ?, ?, ?,

                ?, ?, ?, ?, ?,

                ?, ?, ?, ?, ?,

                ?, ?, ?, ?,

                ?,
                'scheduled',

                ?, ?, ?
            )
            """,
            (
                customer_id,
                fullname,
                phone1,
                phone2 or None,
                phone3 or None,
                area or None,
                address or None,
                floor or None,
                notes or None,

                safe_non_negative_int(
                    data.get(
                        "delivery_3kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "delivery_10kg_mix"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "delivery_10kg_propane"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "delivery_13kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "delivery_25kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_3kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_10kg_mix"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_10kg_propane"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_13kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "return_25kg"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "loan_heaters"
                    )
                ),

                safe_non_negative_int(
                    data.get(
                        "loan_empty_cylinders"
                    )
                ),

                checkbox_value(
                    data,
                    "service_lpg"
                ),

                checkbox_value(
                    data,
                    "service_natural_gas"
                ),

                order_notes,

                scheduled_date,
                scheduled_time,
                reminder_minutes
            )
        )

    connection.commit()

    order_id = cursor.lastrowid

    connection.close()

    return jsonify({
        "success":
            True,

        "order_id":
            order_id,

        "message":
            (
                "Η προγραμματισμένη παραγγελία "
                "αποθηκεύτηκε."
            )
    })


# =========================================================
# ΛΙΣΤΑ ΠΡΟΓΡΑΜΜΑΤΙΣΜΕΝΩΝ
# =========================================================

@app.get(
    "/api/orders/scheduled"
)
def get_scheduled_orders():
    connection = get_connection()

    rows = connection.execute(
            """
            SELECT *

            FROM orders

            WHERE status = 'scheduled'

            ORDER BY
                scheduled_date ASC,
                scheduled_time ASC,
                id ASC
            """
        ).fetchall()

    connection.close()

    return jsonify({
        "success":
            True,

        "orders":
            [
                dict(row)
                for row
                in rows
            ]
    })


# =========================================================
# ΔΙΑΓΡΑΦΗ ΠΡΟΓΡΑΜΜΑΤΙΣΜΕΝΗΣ ΠΑΡΑΓΓΕΛΙΑΣ
# =========================================================

@app.delete(
    "/api/orders/scheduled/<int:order_id>"
)
def delete_scheduled_order(order_id):

    connection = get_connection()

    cursor = connection.execute(
        """
        DELETE FROM orders
        WHERE id = ?
        AND status = 'scheduled'
        """,
        (
            order_id,
        )
    )

    connection.commit()

    deleted = cursor.rowcount > 0

    connection.close()

    if not deleted:
        return jsonify({
            "success": False,
            "message": "Η προγραμματισμένη παραγγελία δεν βρέθηκε."
        }), 404

    return jsonify({
        "success": True,
        "message": "Η προγραμματισμένη παραγγελία διαγράφηκε."
    })

# =========================================================
# ΑΡΧΙΚΟΠΟΙΗΣΗ ΒΑΣΗΣ
# =========================================================

create_call_history_table()

create_customer_columns()

create_order_extra_columns()


# =========================================================
# ΕΚΚΙΝΗΣΗ FLASK
# =========================================================

if __name__ == "__main__":

    archive_thread = threading.Thread(
        target=archive_worker,
        daemon=True
    )

    archive_thread.start()

    reminder_thread = threading.Thread(
        target=reminder_worker,
        daemon=True
    )

    reminder_thread.start()

    app.run(
        host="0.0.0.0",
        port=5001,
        debug=True,
        use_reloader=False
    )
