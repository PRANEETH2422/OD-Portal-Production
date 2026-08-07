from django.db import models
from django.contrib.auth.models import User

class ODApplication(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    )
    EVENT_CATEGORY_CHOICES = (
        ('internal_hackathon', 'Internal Hackathon'),
        ('external_hackathon', 'External Hackathon'),
        ('academic', 'Academic / Seminar / Workshop'),
        ('placement', 'Placement / Interview'),
        ('sports_cultural', 'Sports / Cultural'),
        ('other', 'Other'),
    )

    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='od_applications')
    event_category = models.CharField(max_length=30, choices=EVENT_CATEGORY_CHOICES, default='internal_hackathon')
    from_date = models.DateField()
    to_date = models.DateField()
    from_time = models.TimeField(null=True, blank=True, default='09:00:00')
    to_time = models.TimeField(null=True, blank=True, default='17:00:00')
    reason = models.TextField()
    proof = models.FileField(upload_to='od_proofs/')
    
    advisor_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    advisor_remarks = models.TextField(blank=True, null=True)
    advisor_timestamp = models.DateTimeField(blank=True, null=True)
    
    chairperson_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    chairperson_remarks = models.TextField(blank=True, null=True)
    chairperson_timestamp = models.DateTimeField(blank=True, null=True)
    
    principal_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    principal_remarks = models.TextField(blank=True, null=True)
    principal_timestamp = models.DateTimeField(blank=True, null=True)
    
    final_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_pdf(self):
        if self.proof:
            try:
                return self.proof.name.lower().endswith('.pdf')
            except Exception:
                return False
        return False

    
    @property
    def total_days(self):
        """Calculate total days of OD"""
        if self.from_date and self.to_date:
            delta = self.to_date - self.from_date
            return delta.days + 1
        return 0
    
    @property
    def is_fully_approved(self):
        """Check if application is approved by all levels"""
        return (self.advisor_status == 'approved' and 
                self.chairperson_status == 'approved' and 
                self.principal_status == 'approved' and
                self.final_status == 'approved')

    @property
    def evidence_expiry_status(self):
        """Return a summary of the remaining time for this application's evidence"""
        evidences = self.event_evidence.all()
        if not evidences:
            return None
        remaining_times = [e.days_remaining for e in evidences]
        min_days = min(remaining_times)
        if min_days == 0:
            return "Expired"
        return f"{min_days}d left"

    def __str__(self):
        return f"OD Request by {self.student.username} ({self.from_date} to {self.to_date})"

    class Meta:
        ordering = ['-created_at']


class EventEvidence(models.Model):
    """Model for storing event evidence uploaded by students after OD approval"""
    application = models.ForeignKey(ODApplication, on_delete=models.CASCADE, related_name='event_evidence')
    file = models.FileField(upload_to='event_evidence/')
    description = models.TextField(blank=True, help_text="Optional description of the evidence")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    @property
    def days_remaining(self):
        """Calculate remaining days before automated deletion (14 days from upload)"""
        from django.utils import timezone
        import datetime
        import math
        expiry = self.uploaded_at + datetime.timedelta(days=14)
        now = timezone.now()
        if now >= expiry:
            return 0
        delta = expiry - now
        return math.ceil(delta.total_seconds() / 86400)

    @property
    def time_remaining_str(self):
        """Return a user-friendly string of time remaining before deletion"""
        from django.utils import timezone
        import datetime
        import math
        expiry = self.uploaded_at + datetime.timedelta(days=14)
        now = timezone.now()
        if now >= expiry:
            return "Expired"
        delta = expiry - now
        days = math.ceil(delta.total_seconds() / 86400)
        if days > 1:
            return f"{days} days left"
        hours = int(delta.total_seconds() // 3600)
        if hours > 0:
            return f"{hours} hour{'s' if hours > 1 else ''} left"
        minutes = int((delta.total_seconds() % 3600) // 60)
        return f"{minutes} minute{'s' if minutes > 1 else ''} left"

    @property
    def is_image(self):
        """Check if file is an image"""
        if self.file:
            ext = self.file.name.lower()
            return ext.endswith(('.jpg', '.jpeg', '.png', '.gif'))
        return False
    
    @property
    def is_pdf(self):
        """Check if file is a PDF"""
        if self.file:
            return self.file.name.lower().endswith('.pdf')
        return False
    
    def __str__(self):
        return f"Evidence for {self.application} - {self.uploaded_at.strftime('%Y-%m-%d')}"
    
    class Meta:
        ordering = ['-uploaded_at']
        verbose_name = "Event Evidence"
        verbose_name_plural = "Event Evidence"


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=255)
    message = models.TextField()
    application = models.ForeignKey(ODApplication, on_delete=models.CASCADE, null=True, blank=True, related_name='notifications')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Notification for {self.user.username}: {self.title}"

