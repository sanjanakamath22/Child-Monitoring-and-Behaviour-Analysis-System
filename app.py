import os
import uuid
import os
from twilio.rest import Client

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")
from datetime import date, datetime
from dotenv import load_dotenv

load_dotenv()

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session, send_from_directory
)

from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from models.db import get_db_connection


app = Flask(__name__)
app.secret_key = "child-monitoring-development-secret-2026"

UPLOAD_FOLDER = os.path.join(
    app.root_path, "uploads", "children"
)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


# HOME PAGE
@app.route("/")
def home():
    return render_template("index.html")


# PARENT REGISTRATION
@app.route("/parent-register", methods=["GET", "POST"])
def parent_register():

    if request.method == "POST":

        parent_name = request.form.get("parent_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([parent_name, email, phone, password, confirm_password]):
            flash("Please fill in all fields.")
            return redirect(url_for("parent_register"))

        if password != confirm_password:
            flash("Passwords do not match.")
            return redirect(url_for("parent_register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("parent_register"))

        hashed_password = generate_password_hash(
            password, method="pbkdf2:sha256"
        )

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("parent_register"))

        cursor = None

        try:
            cursor = connection.cursor()

            cursor.execute(
                """
                INSERT INTO parents
                (parent_name, email, phone, password)
                VALUES (%s, %s, %s, %s)
                """,
                (parent_name, email, phone, hashed_password)
            )

            connection.commit()
            flash("Parent registered successfully!")
            return redirect(url_for("parent_login"))

        except Exception as error:
            connection.rollback()
            print("Registration error:", error)
            flash("Registration failed. Please check your details.")

        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    return render_template("parent_register.html")


# PARENT LOGIN
@app.route("/parent-login", methods=["GET", "POST"])
def parent_login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("parent_login"))

        cursor = None

        try:
            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT parent_id, parent_name, password
                FROM parents
                WHERE email = %s
                """,
                (email,)
            )

            parent = cursor.fetchone()

            if parent and check_password_hash(parent[2], password):
                session.clear()
                session["parent_id"] = parent[0]
                session["parent_name"] = parent[1]
                return redirect(url_for("parent_dashboard"))

            flash("Invalid email or password.")

        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    return render_template("parent_login.html")


# CHILD REGISTRATION
@app.route("/child-register", methods=["GET", "POST"])
def child_register():

    if "parent_id" not in session:
        flash("Please log in first.")
        return redirect(url_for("parent_login"))

    if request.method == "POST":

        child_name = request.form.get("child_name", "").strip()
        dob_text = request.form.get("dob", "")
        gender = request.form.get("gender", "")
        photo = request.files.get("child_photo")

        if not child_name or not dob_text or not gender or not photo:
            flash("Please complete all child details.")
            return redirect(url_for("child_register"))

        if not photo.filename or not allowed_file(photo.filename):
            flash("Please upload a JPG, JPEG, PNG or WEBP photograph.")
            return redirect(url_for("child_register"))

        try:
            dob = datetime.strptime(dob_text, "%Y-%m-%d").date()

            if dob > date.today():
                flash("Date of birth cannot be in the future.")
                return redirect(url_for("child_register"))

            today = date.today()
            age = today.year - dob.year

            if (today.month, today.day) < (dob.month, dob.day):
                age -= 1

        except ValueError:
            flash("Please enter a valid date of birth.")
            return redirect(url_for("child_register"))

        connection = get_db_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("child_register"))

        cursor = None
        saved_path = None

        try:
            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT parent_name, phone
                FROM parents
                WHERE parent_id = %s
                """,
                (session["parent_id"],)
            )

            parent = cursor.fetchone()

            if not parent:
                flash("Parent account not found.")
                return redirect(url_for("parent_login"))

            safe_name = secure_filename(photo.filename)
            unique_name = str(uuid.uuid4()) + "_" + safe_name

            saved_path = os.path.join(UPLOAD_FOLDER, unique_name)
            photo.save(saved_path)

            relative_path = os.path.relpath(
                saved_path, app.root_path
            )

            cursor.execute(
                """
                INSERT INTO children
                (
                    child_name, age, gender, parent_id,
                    guardian_name, parent_phone, photo_path
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    child_name,
                    age,
                    gender,
                    session["parent_id"],
                    parent[0],
                    parent[1],
                    relative_path
                )
            )

            connection.commit()
            flash("Child registered successfully!")
            return redirect(url_for("parent_dashboard"))

        except Exception as error:
            connection.rollback()

            if saved_path and os.path.exists(saved_path):
                os.remove(saved_path)

            print("Child registration error:", error)
            flash("Child registration failed. Please try again.")

        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    return render_template("child_register.html")


# PARENT DASHBOARD
@app.route("/parent-dashboard")
def parent_dashboard():

    if "parent_id" not in session:
        flash("Please log in first.")
        return redirect(url_for("parent_login"))

    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("parent_login"))

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT child_id, child_name, age, gender, photo_path
            FROM children
            WHERE parent_id = %s
            ORDER BY child_id DESC
            """,
            (session["parent_id"],)
        )

        children = cursor.fetchall()

        child_videos = {}

        for child in children:
            cursor.execute(
                """
                SELECT video_id, video_path
                FROM video_uploads
                WHERE child_id = %s AND parent_id = %s
                ORDER BY upload_date DESC
                """,
                (child[0], session["parent_id"])
            )

            child_videos[child[0]] = cursor.fetchall()

        return render_template(
            "parent_dashboard.html",
            children=children,
            child_videos=child_videos,
            parent_name=session["parent_name"]
        )

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


# SECURE CHILD PHOTO DISPLAY
@app.route("/child-photo/<int:child_id>")
def child_photo(child_id):

    if "parent_id" not in session:
        return redirect(url_for("parent_login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed.", 500

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT photo_path
            FROM children
            WHERE child_id = %s AND parent_id = %s
            """,
            (child_id, session["parent_id"])
        )

        child = cursor.fetchone()

        if not child or not child[0]:
            return "Photo not found.", 404

        filename = os.path.basename(child[0])

        return send_from_directory(
            UPLOAD_FOLDER,
            filename
        )

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

# VIDEO UPLOAD
@app.route("/upload-video", methods=["GET", "POST"])
def upload_video():

    if "parent_id" not in session:
        flash("Please log in first.")
        return redirect(url_for("parent_login"))

    video_folder = os.path.join(
        app.root_path, "uploads", "videos"
    )
    os.makedirs(video_folder, exist_ok=True)

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed.", 500

    cursor = None

    try:
        cursor = connection.cursor()

        if request.method == "GET":
            cursor.execute(
                """
                SELECT child_id, child_name
                FROM children
                WHERE parent_id = %s
                """,
                (session["parent_id"],)
            )

            children = cursor.fetchall()

            return render_template(
                "video_upload.html",
                children=children
            )

        child_id = request.form.get("child_id")
        video = request.files.get("child_video")

        if not child_id or not video or not video.filename:
            flash("Please select a child and video.")
            return redirect(url_for("upload_video"))

        extension = video.filename.rsplit(".", 1)[-1].lower()

        if "." not in video.filename or extension not in {
            "mp4", "mov", "avi", "mkv", "webm"
        }:
            flash("Please upload a supported video file.")
            return redirect(url_for("upload_video"))

        cursor.execute(
            """
            SELECT child_id
            FROM children
            WHERE child_id = %s AND parent_id = %s
            """,
            (child_id, session["parent_id"])
        )

        child = cursor.fetchone()

        if not child:
            flash("Invalid child selection.")
            return redirect(url_for("upload_video"))

        filename = str(uuid.uuid4()) + "." + extension
        video_path = os.path.join(video_folder, filename)

        video.save(video_path)

        relative_path = os.path.relpath(
            video_path, app.root_path
        )

        cursor.execute(
            """
            INSERT INTO video_uploads
            (child_id, parent_id, video_path)
            VALUES (%s, %s, %s)
            """,
            (
                child_id,
                session["parent_id"],
                relative_path
            )
        )

        connection.commit()

        flash("Video uploaded successfully!")
        return redirect(url_for("upload_video"))

    except Exception as error:
        connection.rollback()
        print("Video upload error:", error)
        flash("Video upload failed. Please try again.")
        return redirect(url_for("upload_video"))

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()
        
  # SECURE CHILD VIDEO PLAYBACK
@app.route("/child-video/<int:video_id>")
def child_video(video_id):

    if "parent_id" not in session:
        return redirect(url_for("parent_login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed.", 500

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT video_path
            FROM video_uploads
            WHERE video_id = %s AND parent_id = %s
            """,
            (video_id, session["parent_id"])
        )

        video = cursor.fetchone()

        if not video:
            return "Video not found or access denied.", 404

        return send_from_directory(
            app.root_path,
            video[0]
        )

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()    
 # PARENT ACTIVITY RECORDS
@app.route("/activity-records")
def activity_records():

    if "parent_id" not in session:
        return redirect(url_for("parent_login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed.", 500

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT c.child_name,
                   a.activity_type,
                   a.activity_description,
                   a.activity_time
            FROM activity_records a
            JOIN children c ON a.child_id = c.child_id
            WHERE c.parent_id = %s
            ORDER BY a.activity_time DESC
            """,
            (session["parent_id"],)
        )

        records = cursor.fetchall()

        return render_template(
            "activity_records.html",
            records=records
        )

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()  
# PARENT REPORTS
@app.route("/reports")
def parent_reports():

    if "parent_id" not in session:
        return redirect(url_for("parent_login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed.", 500

    cursor = None

    try:
        cursor = connection.cursor()

        # Get all registered children and their activity counts
        cursor.execute(
            """
            SELECT
                c.child_id,
                c.child_name,
                COUNT(a.activity_id) AS total_activities
            FROM children c
            LEFT JOIN activity_records a
                ON c.child_id = a.child_id
            WHERE c.parent_id = %s
            GROUP BY c.child_id, c.child_name
            ORDER BY c.child_id DESC
            """,
            (session["parent_id"],)
        )

        children = cursor.fetchall()

        reports = []

        for child in children:

            child_id = child[0]
            child_name = child[1]
            total_activities = child[2]

            # Get activity summary for this child
            cursor.execute(
                """
                SELECT activity_type, COUNT(*)
                FROM activity_records
                WHERE child_id = %s
                GROUP BY activity_type
                """,
                (child_id,)
            )

            activity_summary = cursor.fetchall()

            if total_activities > 0:
                summary = ", ".join(
                    str(item[0]) + ": " + str(item[1])
                    for item in activity_summary
                )
                remarks = "AI activity summary: " + summary
            else:
                remarks = "No activities detected yet."

            # Create a report
            cursor.execute(
                """
                INSERT INTO reports
                (child_id, report_date, total_activities, remarks)
                VALUES (%s, CURDATE(), %s, %s)
                """,
                (child_id, total_activities, remarks)
            )

            reports.append((
                child_name,
                "Today",
                total_activities,
                remarks
            ))

        connection.commit()

        return render_template(
            "reports.html",
            reports=reports
        )

    except Exception as error:
        connection.rollback()
        print("Report generation error:", error)
        return "Unable to generate report. Check Terminal.", 500

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()
# AI VIDEO ANALYSIS
@app.route("/analyze-video/<int:video_id>", methods=["POST"])
def analyze_child_video(video_id):

    if "parent_id" not in session:
        return redirect(url_for("parent_login"))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed.", 500

    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT video_path
            FROM video_uploads
            WHERE video_id = %s AND parent_id = %s
            """,
            (video_id, session["parent_id"])
        )

        video = cursor.fetchone()

        if not video:
            return "Video not found.", 404

        input_path = os.path.join(app.root_path, video[0])

        from ai.video_analysis import analyze_video

        output_folder = os.path.join(
            app.root_path, "uploads", "processed"
        )
        os.makedirs(output_folder, exist_ok=True)

        output_filename = str(uuid.uuid4()) + ".mp4"
        output_path = os.path.join(
            output_folder, output_filename
        )

        result = analyze_video(input_path, output_path)
        cursor.execute(
            """
            SELECT child_id
            FROM video_uploads
            WHERE video_id = %s AND parent_id = %s
            """,
            (video_id, session["parent_id"])
        )

        child = cursor.fetchone()

        if child:
            for activity in result["activities"]:
                cursor.execute(
                    """
                    INSERT INTO activity_records
                    (child_id, activity_type, activity_description, activity_time)
                    VALUES (%s, %s, %s, NOW())
                    """,
                    (
                        child[0],
                        activity,
                        "Activity estimated by AI from uploaded video"
                    )
                )

        relative_path = os.path.relpath(
            output_path, app.root_path
        )

        cursor.execute(
            """
            UPDATE video_uploads
            SET video_path = %s
            WHERE video_id = %s AND parent_id = %s
            """,
            (relative_path, video_id, session["parent_id"])
        )

        connection.commit()

        flash(
            "AI analysis completed! Frames: "
            + str(result["total_frames"])
        )

        return redirect(url_for("parent_dashboard"))

    except Exception as error:
        connection.rollback()
        print("AI analysis error:", error)
        flash("AI analysis failed. Please check Terminal.")

        return redirect(url_for("parent_dashboard"))

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()
# ADMIN LOGIN PAGE - AUTHENTICATION NOT YET IMPLEMENTED
@app.route("/admin-login")
def admin_login():
    return render_template("admin_login.html")


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out successfully.")
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=True)