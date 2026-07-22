from .models import CollegeSettings


def college_settings(request):
    """Makes the singleton CollegeSettings available as {{ college_settings }} in every template."""
    try:
        return {'college_settings': CollegeSettings.load()}
    except Exception:
        # During the very first migration/build step the table may not exist yet.
        return {'college_settings': None}
