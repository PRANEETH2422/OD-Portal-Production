from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from accounts.models import Profile

User = get_user_model()

class SessionFlowTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='teststudent',
            password='Password123!',
            email='test@amrita.edu'
        )
        profile = self.user.profile
        profile.role = 'student'
        profile.roll_number = 'CB.EN.U4CSE21001'
        profile.save()

    def test_login_page_renders(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)

    def test_login_and_session_expiry_flags(self):
        response = self.client.post(reverse('login'), {
            'username': 'teststudent',
            'password': 'Password123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn('dashboard', response.url)

        # Check session attributes set in custom_login
        self.assertTrue(self.client.session.get('just_logged_in'))
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_session_expired_view_flushes_session(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('session_expired'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('login'))

        # Verify user is logged out after session_expired view
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('login', response.url)

    def test_admin_delete_user_redirect(self):
        admin_user = User.objects.create_superuser(
            username='adminuser',
            password='AdminPassword123!',
            email='admin@amrita.edu'
        )
        admin_user.profile.role = 'admin'
        admin_user.profile.save()

        target_user = User.objects.create_user(
            username='user_to_delete',
            password='Password123!'
        )

        self.client.force_login(admin_user)
        response = self.client.post(reverse('admin_delete_user', kwargs={'user_id': target_user.id}))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, f"{reverse('admin_dashboard')}?tab=users")
        self.assertFalse(User.objects.filter(id=target_user.id).exists())

