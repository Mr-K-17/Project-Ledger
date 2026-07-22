#!/usr/bin/env bash
# Render build script — runs automatically on every deploy.

# *Default Script*
set -o errexit
pip install -r requirements.txt
python manage.py makemigrations ledger --no-input
python manage.py collectstatic --no-input
python manage.py migrate

# Try-1 : Automatically create the admin during deployment
#!/usr/bin/env bash

# set -o errexit
# pip install -r requirements.txt
# python manage.py makemigrations ledger --no-input
# python manage.py collectstatic --noinput
# python manage.py migrate
# python manage.py shell <<EOF
# from django.contrib.auth import get_user_model

# User = get_user_model()

# username = "admin"
# email = "4ad23cs053@gmail.com"
# password = "admin@123"

# if not User.objects.filter(username=username).exists():
#     User.objects.create_superuser(
#         username=username,
#         email=email,
#         password=password
#     )
#     print("Superuser created.")
# else:
#     print("Superuser already exists.")
# EOF