import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'amrita_od_portal.settings')
django.setup()

errors = []
passes = []

def ok(msg):
    passes.append(msg)
    print(f"[OK]   {msg}")

def fail(msg):
    errors.append(msg)
    print(f"[FAIL] {msg}")

# ── 1. Models ─────────────────────────────────────────────────────────────────
print("\n=== MODELS ===")

try:
    from od_app.models import ODApplication
    app = ODApplication()
    result = app.is_pdf
    assert result is False
    ok("is_pdf on empty ODApplication = False (no crash)")
except Exception as e:
    fail(f"is_pdf: {e}")

try:
    from accounts.models import SystemSetting
    key = SystemSetting.objects.filter(key='staff_signup_code').first()
    val = key.value if key else "(not set — default will be used)"
    ok(f"SystemSetting accessible. staff_signup_code = '{val}'")
except Exception as e:
    fail(f"SystemSetting: {e}")

try:
    from accounts.models import get_staff_signup_code
    code = get_staff_signup_code()
    ok(f"get_staff_signup_code() = '{code}'")
except Exception as e:
    fail(f"get_staff_signup_code: {e}")

# ── 2. URL Routes ──────────────────────────────────────────────────────────────
print("\n=== URL ROUTES ===")
from django.urls import reverse, NoReverseMatch

routes = [
    ('accounts:login', None),
    ('accounts:register', None),
    ('accounts:admin_dashboard', None),
    ('accounts:admin_update_secret_key', None),
    ('accounts:admin_delete_user', [1]),
    ('od:submit', None),
    ('od:staff_requests', None),
    ('od:staff_history', None),
    ('od:od_history', None),
]

for name, args in routes:
    try:
        url = reverse(name, args=args) if args else reverse(name)
        ok(f"{name}  ->  {url}")
    except NoReverseMatch as e:
        fail(f"{name}: {e}")

# ── 3. Utils ───────────────────────────────────────────────────────────────────
print("\n=== UTILS ===")
try:
    from od_app.utils import get_staff_applications, create_staff_od_notifications
    ok("get_staff_applications imported successfully")
    ok("create_staff_od_notifications imported successfully")
except Exception as e:
    fail(f"utils import: {e}")

# ── 4. Template existence ──────────────────────────────────────────────────────
print("\n=== TEMPLATES ===")
import os
template_files = [
    r"templates\accounts\register.html",
    r"templates\accounts\admin_dashboard.html",
    r"templates\od\od_staff_history.html",
    r"templates\od\od_requests.html",
    r"templates\od\od_history.html",
    r"templates\base.html",
]
base = r"e:\AMRITA_OD_PORTAL"
for tpl in template_files:
    full = os.path.join(base, tpl)
    if os.path.exists(full):
        size = os.path.getsize(full)
        ok(f"{tpl}  ({size} bytes)")
    else:
        fail(f"Missing: {tpl}")

# ── 5. Migrations ──────────────────────────────────────────────────────────────
print("\n=== MIGRATIONS ===")
try:
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("SELECT app, name FROM django_migrations ORDER BY app, id;")
        rows = cursor.fetchall()
    apps_seen = {}
    for app_name, migration in rows:
        apps_seen.setdefault(app_name, []).append(migration)
    for app_name, migrations in apps_seen.items():
        ok(f"{app_name}: {len(migrations)} migration(s) applied (latest: {migrations[-1]})")
except Exception as e:
    fail(f"Migrations check: {e}")

# ── Summary ────────────────────────────────────────────────────────────────────
print("\n" + "="*50)
print(f"  PASSED : {len(passes)}")
print(f"  FAILED : {len(errors)}")
print("="*50)
if errors:
    print("\nFAILURES:")
    for e in errors:
        print(f"  - {e}")
else:
    print("\nAll checks passed!")
