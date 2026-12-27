document.addEventListener("DOMContentLoaded", function () {

    // Automatically hide flash messages after 5 seconds
    const alerts = document.querySelectorAll(".alert");

    alerts.forEach(function (alert) {
        setTimeout(function () {
            alert.style.transition = "opacity 0.5s ease";
            alert.style.opacity = "0";

            setTimeout(function () {
                alert.remove();
            }, 500);

        }, 5000);
    });

    // Prevent appointment dates in the past
    const dateInputs = document.querySelectorAll('input[name="requested_date"]');

    const today = new Date();
    const localDate = new Date(
        today.getTime() - today.getTimezoneOffset() * 60000
    ).toISOString().split("T")[0];

    dateInputs.forEach(function (input) {
        input.setAttribute("min", localDate);
    });

    // Confirmation before accepting or rejecting appointments
    const appointmentForms = document.querySelectorAll(
        'form[action*="/doctor/appointment/"]'
    );

    appointmentForms.forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const action = form.getAttribute("action");

            if (action.includes("accepted")) {
                if (!confirm("Are you sure you want to accept this appointment?")) {
                    event.preventDefault();
                }
            }

            if (action.includes("rejected")) {
                if (!confirm("Are you sure you want to reject this appointment?")) {
                    event.preventDefault();
                }
            }
        });
    });

    // Confirmation before admin approval or rejection
    const adminForms = document.querySelectorAll(
        'form[action*="/admin/doctor/"]'
    );

    adminForms.forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const action = form.getAttribute("action");

            if (action.includes("approved")) {
                if (!confirm("Approve this doctor profile?")) {
                    event.preventDefault();
                }
            }

            if (action.includes("rejected")) {
                if (!confirm("Reject this doctor profile?")) {
                    event.preventDefault();
                }
            }
        });
    });

});