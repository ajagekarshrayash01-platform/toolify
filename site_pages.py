"""Support, Privacy Policy and Contact pages."""
import os

from flask import render_template

SITE = {
    "name": "Toolify",
    "updated": "December 2026",
}


def register(app):
    # Set CONTACT_EMAIL in Render > Environment (for example hello@gmail.com).
    email = os.environ.get("CONTACT_EMAIL", "").strip()
    user, _, domain = email.partition("@")
    has_email = bool(user and domain)

    @app.context_processor
    def inject_site():
        return {
            "SITE": SITE,
            "HAS_EMAIL": has_email,
            "EMAIL_USER": user if has_email else "",
            "EMAIL_DOMAIN": domain if has_email else "",
        }

    @app.route("/support")
    def support():
        return render_template("support.html")

    @app.route("/privacy")
    def privacy():
        return render_template("privacy.html")

    @app.route("/contact")
    def contact():
        return render_template("contact.html")
