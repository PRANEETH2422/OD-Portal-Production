from django.db import models
from django.contrib.auth.models import User

class Profile(models.Model):
    ROLE_CHOICES = (
        ('student', 'Student'),
        ('advisor', 'Advisor'),
        ('chairperson', 'Chairperson'),
        ('principal', 'Principal'),
        ('admin', 'Admin'),
    )
    DEPARTMENT_CHOICES = (
        ('CSE', 'Computer Science & Engineering'),
        ('ECE', 'Electronics & Communication Engineering'),
        ('AIDS', 'Artificial Intelligence & Data Science'),
        ('CCE', 'Computer & Communication Engineering'),
        ('EEE', 'Electrical & Electronics Engineering'),
        ('ME', 'Mechanical Engineering'),
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='student')
    roll_number = models.CharField(max_length=20, blank=True, null=True)
    department = models.CharField(max_length=50, choices=DEPARTMENT_CHOICES, blank=True, null=True)
    parent_email = models.EmailField(max_length=254, blank=True, null=True)
    advisor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_students')
    chairperson = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_chair_students')


    def __str__(self):
        return f"{self.user.username} - {self.role.capitalize()}"


class PasswordResetOTP(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='password_otps')
    otp = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    def is_valid(self):
        from django.utils import timezone
        import datetime
        if self.is_used:
            return False
        # Valid for 15 minutes
        return timezone.now() <= self.created_at + datetime.timedelta(minutes=15)

    def __str__(self):
        return f"OTP for {self.user.username} - {self.otp}"

