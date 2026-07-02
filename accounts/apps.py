from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    def ready(self):
        import accounts.signals
        from django.db.models.signals import post_migrate
        post_migrate.connect(create_groups, sender=self)

def create_groups(sender, **kwargs):
    from django.contrib.auth.models import Group
    groups = ['student', 'advisor', 'chairperson', 'principal']
    for group_name in groups:
        Group.objects.get_or_create(name=group_name)
