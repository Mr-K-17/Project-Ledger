"""
Registration notifications — sent from the SERVER, not the browser. This is the
key advantage over the old offline HTML version: no CORS restrictions, no browser
mail-client dependency, and secrets (SMTP password, SMS API key) never reach the
client at all.

Email uses Django's standard send_mail() — configure EMAIL_* settings via
environment variables (see config/settings.py and README.md).

SMS uses Fast2SMS's Quick SMS route via a plain server-to-server HTTP request.
Configure FAST2SMS_API_KEY as an environment variable. If it's not set, SMS sending
is silently skipped (email still sends).
"""
import logging

import requests
from django.conf import settings
from django.core.mail import send_mail

from .models import CollegeSettings

logger = logging.getLogger(__name__)


def send_registration_notifications(faculty_profile, plain_password):
    """Fires email and SMS independently — one failing never blocks the other."""
    send_registration_email(faculty_profile, plain_password)
    send_registration_sms(faculty_profile, plain_password)


def _registration_message(faculty_profile, plain_password):
    college = CollegeSettings.load()
    roles = []
    if faculty_profile.can_be_guide:
        roles.append('Project Guide')
    if faculty_profile.can_be_evaluator:
        roles.append('Evaluator')
    return (
        f"Dear {faculty_profile.name},\n\n"
        f"You have been registered on the {college.college_name} Project Ledger — "
        f"{college.dept_name} project evaluation system.\n\n"
        f"Employee Code (username): {faculty_profile.emp_code}\n"
        f"Temporary Password: {plain_password}\n"
        f"Designation: {faculty_profile.designation}\n"
        f"Eligible Roles: {', '.join(roles) or '—'}\n\n"
        f"Please sign in and change your password at your earliest convenience.\n\n"
        f"Regards,\n{college.coordinator1 or 'Project Coordinator'}\n{college.dept_name}"
    )


def send_registration_email(faculty_profile, plain_password):
    if not faculty_profile.email:
        return False
    college = CollegeSettings.load()
    try:
        send_mail(
            subject=f'Registration Confirmation — {college.dept_name}',
            message=_registration_message(faculty_profile, plain_password),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[faculty_profile.email],
            fail_silently=False,
        )
        logger.info('Registration email sent to %s', faculty_profile.email)
        return True
    except Exception:
        logger.exception('Failed to send registration email to %s', faculty_profile.email)
        return False


def send_registration_sms(faculty_profile, plain_password):
    api_key = getattr(settings, 'FAST2SMS_API_KEY', '')
    if not api_key or not faculty_profile.mobile:
        return False
    college = CollegeSettings.load()
    message = (
        f"{college.college_name}: Hello {faculty_profile.name}, you're registered on the "
        f"{college.dept_name} Project Ledger. Username: {faculty_profile.emp_code}, "
        f"Password: {plain_password}."
    )
    try:
        resp = requests.get(
            'https://www.fast2sms.com/dev/bulkV2',
            params={
                'authorization': api_key,
                'message': message,
                'language': 'english',
                'route': 'q',
                'numbers': faculty_profile.mobile,
            },
            timeout=10,
        )
        data = resp.json()
        if data.get('return') is True:
            logger.info('Registration SMS sent to %s', faculty_profile.mobile)
            return True
        logger.warning('Fast2SMS rejected request: %s', data)
        return False
    except Exception:
        logger.exception('Failed to send registration SMS to %s', faculty_profile.mobile)
        return False
