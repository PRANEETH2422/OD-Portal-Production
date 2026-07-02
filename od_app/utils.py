import logging
from django.core.mail import send_mail
from django.conf import settings

logger = logging.getLogger(__name__)

def send_parent_od_notification(application, event_type):
    """
    Sends email notification to the student's parent.
    event_type can be:
    - 'applied': when a student submits an OD application.
    - 'approved': when the Principal approves the OD application.
    """
    student = application.student
    
    # Safely get parent_email from student's profile
    try:
        parent_email = student.profile.parent_email
    except Exception as e:
        logger.error(f"Error accessing profile for user {student.username}: {str(e)}")
        parent_email = None
        
    if not parent_email:
        logger.warning(f"No parent email registered for student {student.username}. Email notification skipped.")
        return False
        
    student_name = student.get_full_name() or student.username
    roll_number = getattr(student.profile, 'roll_number', 'N/A')
    department = getattr(student.profile, 'department', 'N/A')
    
    if event_type == 'applied':
        subject = f"OD Application Submitted - {student_name}"
        message = (
            f"Dear Parent,\n\n"
            f"This is to inform you that your ward, {student_name} (Roll No: {roll_number}, Dept: {department}), "
            f"has applied for On Duty (OD) from {application.from_date} to {application.to_date} for the following reason:\n\n"
            f"\"{application.reason}\"\n\n"
            f"The application is currently pending approval.\n\n"
            f"Regards,\n"
            f"Amrita OD Portal Admin"
        )
    elif event_type == 'approved':
        subject = f"OD Application Approved - {student_name}"
        message = (
            f"Dear Parent,\n\n"
            f"This is to inform you that the On Duty (OD) application for your ward, {student_name} (Roll No: {roll_number}, Dept: {department}), "
            f"from {application.from_date} to {application.to_date} has been approved by the Principal.\n\n"
            f"Please note that the responsibility for your ward during this OD period is taken by the parent.\n\n"
            f"Regards,\n"
            f"Amrita OD Portal Admin"
        )
    else:
        logger.error(f"Invalid event_type '{event_type}' passed to send_parent_od_notification.")
        return False

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL or 'noreply@amrita.edu',
            recipient_list=[parent_email],
            fail_silently=False,
        )
        logger.info(f"Email notification ('{event_type}') sent successfully to parent ({parent_email}) of student {student.username}.")
        return True
    except Exception as e:
        logger.exception(f"Failed to send email notification to parent ({parent_email}) of student {student.username}: {str(e)}")
        return False


def get_staff_applications(user, scope='pending'):
    """
    Returns filtered OD applications based on the staff member's role and department.
    If the staff member has no department set, falls back to showing all departments.
    """
    from django.db.models import Q
    from .models import ODApplication
    
    role = user.profile.role
    dept = user.profile.department
    
    if scope == 'pending':
        if role == 'advisor':
            if user.assigned_students.exists():
                return ODApplication.objects.filter(advisor_status='pending', student__profile__advisor=user)
            if not dept:
                return ODApplication.objects.filter(advisor_status='pending')
            return ODApplication.objects.filter(advisor_status='pending', student__profile__department=dept)
        elif role == 'chairperson':
            if user.assigned_chair_students.exists():
                return ODApplication.objects.filter(advisor_status='approved', chairperson_status='pending', student__profile__chairperson=user)
            if not dept:
                return ODApplication.objects.filter(advisor_status='approved', chairperson_status='pending')
            return ODApplication.objects.filter(advisor_status='approved', chairperson_status='pending', student__profile__department=dept)
        elif role == 'principal':
            return ODApplication.objects.filter(advisor_status='approved', chairperson_status='approved', principal_status='pending')
    else:  # history
        if role == 'advisor':
            if user.assigned_students.exists():
                return ODApplication.objects.filter(~Q(advisor_status='pending'), student__profile__advisor=user).order_by('-advisor_timestamp')
            if not dept:
                return ODApplication.objects.filter(~Q(advisor_status='pending')).order_by('-advisor_timestamp')
            return ODApplication.objects.filter(~Q(advisor_status='pending'), student__profile__department=dept).order_by('-advisor_timestamp')
        elif role == 'chairperson':
            if user.assigned_chair_students.exists():
                return ODApplication.objects.filter(~Q(chairperson_status='pending'), student__profile__chairperson=user).order_by('-chairperson_timestamp')
            if not dept:
                return ODApplication.objects.filter(~Q(chairperson_status='pending')).order_by('-chairperson_timestamp')
            return ODApplication.objects.filter(~Q(chairperson_status='pending'), student__profile__department=dept).order_by('-chairperson_timestamp')
        elif role == 'principal':
            return ODApplication.objects.filter(~Q(principal_status='pending')).order_by('-principal_timestamp')
            
    return ODApplication.objects.none()
