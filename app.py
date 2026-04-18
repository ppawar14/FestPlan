from flask import Flask, render_template, request, redirect, url_for
from db import get_conn

app = Flask(__name__)

@app.route("/")
def index():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT e.EventID, e.title, e.event_date, e.location, u.display_name
        FROM Event e
        JOIN Users u ON u.UserID = e.host_id
        ORDER BY e.event_date;
    """)
    events = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("index.html", events=events)

@app.route("/event/create", methods=["GET", "POST"])
def create_event():
    conn = get_conn()
    cur = conn.cursor()
    if request.method == "POST":
        title = request.form["title"]
        event_date = request.form["event_date"]
        location = request.form["location"]
        host_id = request.form["host_id"]
        cur.execute("""
            INSERT INTO Event (title, event_date, location, host_id)
            VALUES (%s, %s, %s, %s) RETURNING EventID;
        """, (title, event_date, location, host_id))
        event_id = cur.fetchone()[0]

        slots = request.form.getlist("slots[]")
        for slot in slots:
            slot = slot.strip()
            if slot:
                cur.execute("""
                    INSERT INTO Contribution_slot (event_id, slot_type, is_fulfilled)
                    VALUES (%s, %s, FALSE);
                """, (event_id, slot))

        conn.commit()
        cur.close()
        conn.close()
        return redirect(url_for("event_detail", event_id=event_id))
    cur.execute("SELECT UserID, display_name FROM Users ORDER BY display_name;")
    users = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("create_event.html", users=users)

@app.route("/event/<int:event_id>")
def event_detail(event_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT title, event_date, location FROM Event WHERE EventID = %s", (event_id,))
    event = cur.fetchone()
    cur.execute("""
        SELECT u.display_name, ea.rsvp_status
        FROM Event_attendee ea
        JOIN Users u ON u.UserID = ea.user_id
        WHERE ea.event_id = %s
        ORDER BY ea.rsvp_status, u.display_name;
    """, (event_id,))
    guests = cur.fetchall()
    cur.execute("""
        SELECT rsvp_status, COUNT(*) FROM Event_attendee
        WHERE event_id = %s GROUP BY rsvp_status;
    """, (event_id,))
    rsvp_counts = cur.fetchall()
    cur.execute("""
        SELECT cs.slot_type, cs.is_fulfilled, u.display_name
        FROM Contribution_slot cs
        LEFT JOIN Users u ON u.UserID = cs.claimed_by
        WHERE cs.event_id = %s;
    """, (event_id,))
    slots = cur.fetchall()
    cur.execute("""
        SELECT u.display_name,
               COALESCE(SUM(es.share_amount), 0) AS owes,
               COALESCE((SELECT SUM(e2.amount) FROM Expense e2
                         WHERE e2.event_id = %s AND e2.paid_by = u.UserID), 0) AS paid
        FROM Users u
        JOIN Event_attendee ea ON ea.user_id = u.UserID AND ea.event_id = %s
        JOIN Expense_split es ON es.user_id = u.UserID
        JOIN Expense e ON e.ExpenseID = es.expense_id AND e.event_id = %s
        WHERE ea.rsvp_status = 'accepted'
        GROUP BY u.UserID, u.display_name
        ORDER BY u.display_name;
    """, (event_id, event_id, event_id))
    balances = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("event.html", event=event, event_id=event_id,
                           guests=guests, rsvp_counts=rsvp_counts,
                           slots=slots, balances=balances)

@app.route("/users")
def users():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT UserID, display_name, username, email FROM Users ORDER BY display_name;")
    users = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("users.html", users=users)

@app.route("/users/create", methods=["POST"])
def create_user():
    username = request.form["username"]
    email = request.form["email"]
    display_name = request.form["display_name"]
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO Users (username, email, display_name)
        VALUES (%s, %s, %s);
    """, (username, email, display_name))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for("users"))

@app.route("/forecast/<int:event_id>")
def forecast(event_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT title FROM Event WHERE EventID = %s", (event_id,))
    event = cur.fetchone()
    cur.execute("""
        SELECT u.display_name,
               COUNT(ea2.AttendeeID) AS total_invites,
               SUM(CASE WHEN ea2.rsvp_status = 'accepted' THEN 1 ELSE 0 END) AS accepted_count,
               ROUND(
                   SUM(CASE WHEN ea2.rsvp_status = 'accepted' THEN 1.0 ELSE 0 END)
                   / NULLIF(COUNT(ea2.AttendeeID), 0) * 100, 1
               ) AS reliability_pct
        FROM Event_attendee ea
        JOIN Users u ON u.UserID = ea.user_id
        LEFT JOIN Event_attendee ea2 ON ea2.user_id = ea.user_id
        WHERE ea.event_id = %s
        GROUP BY u.UserID, u.display_name
        ORDER BY reliability_pct DESC;
    """, (event_id,))
    scores = cur.fetchall()
    total_invited = len(scores)
    predicted = sum(round(float(row[3] or 0) / 100) for row in scores)
    confidence = round(sum(float(row[3] or 0) for row in scores) / total_invited, 1) if total_invited else 0
    cur.close()
    conn.close()
    return render_template("forecast.html", event=event, event_id=event_id,
                           scores=scores, predicted=predicted,
                           total_invited=total_invited, confidence=confidence)

if __name__ == "__main__":
    app.run(debug=True)
