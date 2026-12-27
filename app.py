import os
import requests

from datetime import date
from functools import wraps

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)

from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-this-secret-key")

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")


# =====================================
# SUPABASE CONNECTION
# =====================================

def supabase_request(method, endpoint, token=None, params=None, data=None):

    if not SUPABASE_URL or not SUPABASE_KEY:
        return {"error": "Supabase credentials missing. Check .env file."}

    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {token or SUPABASE_KEY}",
        "Content-Type": "application/json"
    }

    try:
        response = requests.request(
            method,
            f"{SUPABASE_URL}{endpoint}",
            headers=headers,
            params=params,
            json=data,
            timeout=20
        )

        result = response.json() if response.text else {}

        if not response.ok:
            if isinstance(result, dict):
                return {
                    "error": result.get("message")
                    or result.get("msg")
                    or result.get("error_description")
                    or str(result)
                }

            return {"error": str(result)}

        return {"data": result}

    except requests.RequestException as error:
        return {"error": str(error)}


# =====================================
# AUTHENTICATION
# =====================================

def register_user(name, email, password, role):

    return supabase_request(
        "POST",
        "/auth/v1/signup",
        data={
            "email": email,
            "password": password,
            "data": {
                "full_name": name,
                "role": role
            }
        }
    )


def login_user(email, password):

    return supabase_request(
        "POST",
        "/auth/v1/token",
        params={"grant_type": "password"},
        data={
            "email": email,
            "password": password
        }
    )


def logout_user():

    token = session.get("access_token")

    if token:
        supabase_request(
            "POST",
            "/auth/v1/logout",
            token=token
        )

    session.clear()


# =====================================
# DATABASE FUNCTIONS
# =====================================

def get_profile():

    user_id = session.get("user_id")
    token = session.get("access_token")

    result = supabase_request(
        "GET",
        "/rest/v1/profiles",
        token=token,
        params={
            "id": f"eq.{user_id}",
            "select": "*",
            "limit": 1
        }
    )

    if "error" in result:
        return None

    profiles = result.get("data", [])

    return profiles[0] if profiles else None


def get_doctors():

    result = supabase_request(
        "GET",
        "/rest/v1/doctor_profiles",
        token=session.get("access_token"),
        params={
            "status": "eq.approved",
            "select": "*,profiles(full_name)",
            "order": "created_at.desc"
        }
    )

    return result.get("data", [])


def get_doctor_profile():

    result = supabase_request(
        "GET",
        "/rest/v1/doctor_profiles",
        token=session.get("access_token"),
        params={
            "user_id": f"eq.{session.get('user_id')}",
            "select": "*",
            "limit": 1
        }
    )

    profiles = result.get("data", [])

    return profiles[0] if profiles else None


def get_patient_appointments():

    result = supabase_request(
        "GET",
        "/rest/v1/appointments",
        token=session.get("access_token"),
        params={
            "patient_id": f"eq.{session.get('user_id')}",
            "select": "*,profiles!appointments_doctor_id_fkey(full_name)",
            "order": "created_at.desc"
        }
    )

    return result.get("data", [])

def get_doctor_appointments():

    result = supabase_request(
        "GET",
        "/rest/v1/appointments",
        token=session.get("access_token"),
        params={
            "doctor_id": f"eq.{session.get('user_id')}",
            "select": "*,profiles!appointments_patient_id_fkey(full_name)",
            "order": "created_at.desc"
        }
    )

    return result.get("data", [])


# =====================================
# LOGIN REQUIRED
# =====================================

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not session.get("access_token"):
            flash("Please login first.", "warning")
            return redirect(url_for("index"))

        return function(*args, **kwargs)

    return wrapper


def role_required(role):

    def decorator(function):

        @wraps(function)
        def wrapper(*args, **kwargs):

            if not session.get("access_token"):
                return redirect(url_for("index"))

            if session.get("role") != role:
                flash("You are not authorized.", "danger")
                return redirect(url_for("index"))

            return function(*args, **kwargs)

        return wrapper

    return decorator


# =====================================
# HOME PAGE
# =====================================

@app.route("/")
def index():

    if session.get("role") == "patient":
        return redirect(url_for("patient_dashboard"))

    if session.get("role") == "doctor":
        return redirect(url_for("doctor_dashboard"))

    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    return render_template("index.html", page="home")


# =====================================
# REGISTER
# =====================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "patient")

        if not name or not email or len(password) < 8:
            flash("Enter valid details. Password must be at least 8 characters.", "danger")
            return redirect(url_for("register"))

        if role not in ["patient", "doctor"]:
            flash("Invalid account type.", "danger")
            return redirect(url_for("register"))

        result = register_user(name, email, password, role)

        if "error" in result:
            flash(result["error"], "danger")
        else:
            flash(
                "Registration successful. Confirm your email if required, then login.",
                "success"
            )
            return redirect(url_for("index"))

    return render_template("index.html", page="register")


# =====================================
# LOGIN
# =====================================
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        result = login_user(email, password)

        # Check login error
        if not isinstance(result, dict) or result.get("error"):
            error_message = (
                result.get("error", "Login failed.")
                if isinstance(result, dict)
                else "Invalid login response."
            )
            flash(str(error_message), "danger")
            return redirect(url_for("login"))

        # Handle Supabase response
        auth_data = result.get("data") or result

        access_token = auth_data.get("access_token")
        refresh_token = auth_data.get("refresh_token")
        user = auth_data.get("user") or result.get("user") or {}

        if not access_token or not user.get("id"):
            flash(
                "Login failed. Supabase did not return valid authentication data.",
                "danger"
            )
            return redirect(url_for("login"))

        # Create session
        session.clear()

        session["access_token"] = access_token
        session["refresh_token"] = refresh_token
        session["user_id"] = user["id"]

        # Get user profile
        profile = get_profile()

        if not profile:
            session.clear()
            flash("Profile not found. Please contact admin.", "danger")
            return redirect(url_for("login"))

        session["role"] = profile["role"]
        session["full_name"] = profile["full_name"]

        flash("Login successful!", "success")

        return redirect(url_for("index"))

    return render_template("index.html", page="login")

# =====================================
# LOGOUT
# =====================================

@app.route("/logout")
def logout():

    logout_user()

    flash("Logged out successfully.", "success")

    return redirect(url_for("index"))


# =====================================
# PATIENT DASHBOARD
# =====================================

@app.route("/patient")
@role_required("patient")
def patient_dashboard():

    doctors = get_doctors()
    appointments = get_patient_appointments()

    return render_template(
        "index.html",
        page="patient",
        doctors=doctors,
        appointments=appointments
    )


# =====================================
# PATIENT BOOK APPOINTMENT
# =====================================

@app.route("/book/<doctor_id>", methods=["POST"])
@role_required("patient")
def book_appointment(doctor_id):

    appointment_date = request.form.get("requested_date")
    reason = request.form.get("reason", "").strip()

    if not appointment_date:
        flash("Please select an appointment date.", "danger")
        return redirect(url_for("patient_dashboard"))

    try:
        selected_date = date.fromisoformat(appointment_date)

        if selected_date < date.today():
            flash("Please select today or a future date.", "danger")
            return redirect(url_for("patient_dashboard"))

    except ValueError:
        flash("Invalid date.", "danger")
        return redirect(url_for("patient_dashboard"))

    doctor = supabase_request(
        "GET",
        "/rest/v1/doctor_profiles",
        token=session.get("access_token"),
        params={
            "user_id": f"eq.{doctor_id}",
            "status": "eq.approved",
            "select": "user_id",
            "limit": 1
        }
    )

    if "error" in doctor or not doctor.get("data"):
        flash("Doctor not available.", "danger")
        return redirect(url_for("patient_dashboard"))

    result = supabase_request(
        "POST",
        "/rest/v1/appointments",
        token=session.get("access_token"),
        data={
            "patient_id": session["user_id"],
            "doctor_id": doctor_id,
            "requested_date": appointment_date,
            "reason": reason,
            "status": "pending"
        }
    )

    if "error" in result:
        flash(result["error"], "danger")
    else:
        flash("Appointment request sent successfully.", "success")

    return redirect(url_for("patient_dashboard"))


# =====================================
# DOCTOR DASHBOARD
# =====================================

@app.route("/doctor")
@role_required("doctor")
def doctor_dashboard():

    doctor_profile = get_doctor_profile()
    appointments = get_doctor_appointments()

    return render_template(
        "index.html",
        page="doctor",
        doctor_profile=doctor_profile,
        appointments=appointments
    )


# =====================================
# DOCTOR PROFILE
# =====================================

@app.route("/doctor/profile", methods=["POST"])
@role_required("doctor")
def save_doctor_profile():

    specialization = request.form.get("specialization", "").strip()
    qualification = request.form.get("qualification", "").strip()
    bio = request.form.get("bio", "").strip()

    try:
        experience = int(request.form.get("experience_years", 0))

        if experience < 0 or experience > 70:
            raise ValueError()

    except ValueError:
        flash("Enter valid experience.", "danger")
        return redirect(url_for("doctor_dashboard"))

    if not specialization:
        flash("Specialization is required.", "danger")
        return redirect(url_for("doctor_dashboard"))

    result = supabase_request(
        "POST",
        "/rest/v1/doctor_profiles",
        token=session.get("access_token"),
        params={"on_conflict": "user_id"},
        data={
            "user_id": session["user_id"],
            "specialization": specialization,
            "qualification": qualification,
            "experience_years": experience,
            "bio": bio
        }
    )

    if "error" in result:
        flash(result["error"], "danger")
    else:
        flash("Profile saved. Waiting for admin approval.", "success")

    return redirect(url_for("doctor_dashboard"))


# =====================================
# DOCTOR ACCEPT / REJECT
# =====================================

@app.route("/doctor/appointment/<appointment_id>/<action>", methods=["POST"])
@role_required("doctor")
def update_appointment(appointment_id, action):

    if action not in ["accepted", "rejected"]:
        flash("Invalid action.", "danger")
        return redirect(url_for("doctor_dashboard"))

    result = supabase_request(
        "PATCH",
        "/rest/v1/appointments",
        token=session.get("access_token"),
        params={
            "id": f"eq.{appointment_id}",
            "doctor_id": f"eq.{session['user_id']}",
            "status": "eq.pending"
        },
        data={"status": action}
    )

    if "error" in result:
        flash(result["error"], "danger")
    else:
        flash("Appointment updated.", "success")

    return redirect(url_for("doctor_dashboard"))


# =====================================
# ADMIN DASHBOARD
# =====================================

@app.route("/admin")
@role_required("admin")
def admin_dashboard():

    doctors = supabase_request(
        "GET",
        "/rest/v1/doctor_profiles",
        token=session.get("access_token"),
        params={
            "select": "*,profiles(full_name,email)",
            "order": "created_at.desc"
        }
    )

    users = supabase_request(
        "GET",
        "/rest/v1/profiles",
        token=session.get("access_token"),
        params={
            "select": "id,full_name,email,role,created_at",
            "order": "created_at.desc"
        }
    )

    return render_template(
        "index.html",
        page="admin",
        doctors=doctors.get("data", []),
        users=users.get("data", [])
    )


# =====================================
# ADMIN APPROVE / REJECT DOCTOR
# =====================================

@app.route("/admin/doctor/<doctor_id>/<status>", methods=["POST"])
@role_required("admin")
def doctor_status(doctor_id, status):

    if status not in ["approved", "rejected", "pending"]:
        flash("Invalid status.", "danger")
        return redirect(url_for("admin_dashboard"))

    result = supabase_request(
        "PATCH",
        "/rest/v1/doctor_profiles",
        token=session.get("access_token"),
        params={"id": f"eq.{doctor_id}"},
        data={"status": status}
    )

    if "error" in result:
        flash(result["error"], "danger")
    else:
        flash("Doctor status updated.", "success")

    return redirect(url_for("admin_dashboard"))


# =====================================
# ERROR HANDLER
# =====================================

@app.errorhandler(404)
def page_not_found(error):

    return render_template(
        "index.html",
        page="404"
    ), 404


# =====================================
# RUN APPLICATION
# =====================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5000)),
        debug=os.getenv("FLASK_DEBUG") == "1"
    )