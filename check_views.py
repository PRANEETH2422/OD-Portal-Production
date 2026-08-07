import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'amrita_od_portal.settings')
django.setup()

print('=== VIEWS IMPORT CHECK ===')
try:
    import accounts.views as av
    print('[OK]   accounts.views imported')
except Exception as e:
    print('[FAIL] accounts.views: ' + str(e))

try:
    import od_app.views as ov
    print('[OK]   od_app.views imported')
except Exception as e:
    print('[FAIL] od_app.views: ' + str(e))

try:
    import od_app.utils as utils
    print('[OK]   od_app.utils imported')
except Exception as e:
    print('[FAIL] od_app.utils: ' + str(e))

print()
print('=== PENDING MIGRATIONS CHECK ===')
from django.db.migrations.executor import MigrationExecutor
from django.db import connection
executor = MigrationExecutor(connection)
plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
if plan:
    print('[WARN] ' + str(len(plan)) + ' unapplied migration(s):')
    for migration, backward in plan:
        print('       - ' + str(migration))
else:
    print('[OK]   All migrations are up to date.')

print()
print('=== KEY SETTINGS ===')
from django.conf import settings
print('[OK]   DEBUG = ' + str(settings.DEBUG))
print('[OK]   MEDIA_ROOT = ' + str(settings.MEDIA_ROOT))
print('[OK]   STATIC_URL = ' + str(settings.STATIC_URL))
print('[OK]   accounts in INSTALLED_APPS: ' + str('accounts' in settings.INSTALLED_APPS))
print('[OK]   od_app in INSTALLED_APPS: ' + str('od_app' in settings.INSTALLED_APPS))
