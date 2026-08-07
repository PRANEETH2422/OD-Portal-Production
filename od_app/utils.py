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


def create_staff_od_notifications(application):
    """
    Creates in-app notifications for Advisor, Chairperson, and Principal
    when a student submits an OD application.

    Priority: If the student has a specifically linked advisor/chairperson,
    ONLY that person is notified. Falls back to all department-level
    advisors/chairpersons only when no specific link exists.
    """
    from django.contrib.auth.models import User
    from .models import Notification

    student = application.student
    try:
        profile = student.profile
    except Exception:
        profile = None

    student_name = student.get_full_name() or student.username
    roll_number = getattr(profile, 'roll_number', 'N/A') if profile else 'N/A'
    dept = getattr(profile, 'department', None) if profile else None

    title = f"New OD Application - {student_name}"
    message = f"Student {student_name} ({roll_number}) submitted an OD request from {application.from_date} to {application.to_date}."

    notified_users = set()

    # 1. Advisor notification
    # Prefer directly linked advisor; fall back to all dept advisors only if none linked
    advisor = getattr(profile, 'advisor', None) if profile else None
    if advisor:
        notified_users.add(advisor)
    elif dept:
        dept_advisors = User.objects.filter(profile__role='advisor', profile__department=dept)
        for u in dept_advisors:
            notified_users.add(u)

    # 2. Chairperson notification
    # Prefer directly linked chairperson; fall back to all dept chairpersons only if none linked
    chairperson = getattr(profile, 'chairperson', None) if profile else None
    if chairperson:
        notified_users.add(chairperson)
    elif dept:
        dept_chairs = User.objects.filter(profile__role='chairperson', profile__department=dept)
        for u in dept_chairs:
            notified_users.add(u)

    # 3. Principal notification — always notified
    principals = User.objects.filter(profile__role='principal')
    for u in principals:
        notified_users.add(u)

    # Create notifications
    for target_user in notified_users:
        Notification.objects.create(
            user=target_user,
            title=title,
            message=message,
            application=application
        )
    logger.info(f"Created in-app notifications for {len(notified_users)} staff members for OD Application #{application.id}.")


def send_advisor_certificate_notification(evidence):
    """
    Sends an email with the uploaded event certificate attached to the student's assigned Advisor.
    """
    from django.core.mail import EmailMessage
    from django.contrib.auth.models import User

    application = evidence.application
    student = application.student
    try:
        student.profile.refresh_from_db()
    except Exception:
        pass
    advisor = getattr(student.profile, 'advisor', None)

    recipient_emails = []
    if advisor:
        try:
            advisor.refresh_from_db()
        except Exception:
            pass
        if advisor.email:
            recipient_emails.append(advisor.email)
    
    if not recipient_emails and student.profile.department:
        from accounts.models import Profile
        dept_advisors = Profile.objects.filter(role='advisor', department=student.profile.department, user__email__isnull=False).exclude(user__email='')
        recipient_emails = list(dept_advisors.values_list('user__email', flat=True))

    if not recipient_emails:
        logger.warning(f"No advisor email found for student {student.username}. Certificate email skipped.")
        return False

    student_name = student.get_full_name() or student.username
    roll_number = getattr(student.profile, 'roll_number', 'N/A')

    subject = f"Event Certificate Uploaded - {student_name} ({roll_number})"
    body = (
        f"Dear Advisor,\n\n"
        f"This is to inform you that your student {student_name} (Roll No: {roll_number}) "
        f"has uploaded their event certificate for the fully approved OD application (ID: #{application.id}).\n\n"
        f"OD Period: {application.from_date} to {application.to_date}\n"
        f"Reason: {application.reason}\n\n"
        f"The uploaded certificate file is attached to this email.\n\n"
        f"Regards,\n"
        f"Amrita OD Portal Admin"
    )

    try:
        email = EmailMessage(
            subject=subject,
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL or 'noreply@amrita.edu',
            to=recipient_emails
        )
        if evidence.file and hasattr(evidence.file, 'path'):
            email.attach_file(evidence.file.path)
        email.send(fail_silently=False)
        logger.info(f"Certificate email notification sent successfully to advisor(s) ({', '.join(recipient_emails)}) for student {student.username}.")
        return True
    except Exception as e:
        logger.exception(f"Failed to send certificate email to advisor(s) for student {student.username}: {str(e)}")
        return False


def get_staff_applications(user, scope='pending'):
    """
    Returns filtered OD applications based on the staff member's role, assigned students, and department.
    Combines assigned student relationship and department filtering so no valid applications are omitted.
    """
    from django.db.models import Q
    from .models import ODApplication
    
    role = user.profile.role
    dept = user.profile.department
    
    if scope == 'pending':
        if role == 'advisor':
            query = Q(advisor_status='pending')
            if user.assigned_students.exists() and dept:
                query &= (Q(student__profile__advisor=user) | Q(student__profile__department=dept))
            elif user.assigned_students.exists():
                query &= Q(student__profile__advisor=user)
            elif dept:
                query &= Q(student__profile__department=dept)
            return ODApplication.objects.filter(query).order_by('-created_at')

        elif role == 'chairperson':
            query = Q(advisor_status='approved', chairperson_status='pending')
            if user.assigned_chair_students.exists() and dept:
                query &= (Q(student__profile__chairperson=user) | Q(student__profile__department=dept))
            elif user.assigned_chair_students.exists():
                query &= Q(student__profile__chairperson=user)
            elif dept:
                query &= Q(student__profile__department=dept)
            return ODApplication.objects.filter(query).order_by('-created_at')

        elif role == 'principal':
            return ODApplication.objects.filter(advisor_status='approved', chairperson_status='approved', principal_status='pending').order_by('-created_at')

    else:  # history
        if role == 'advisor':
            query = ~Q(advisor_status='pending')
            if user.assigned_students.exists() and dept:
                query &= (Q(student__profile__advisor=user) | Q(student__profile__department=dept))
            elif user.assigned_students.exists():
                query &= Q(student__profile__advisor=user)
            elif dept:
                query &= Q(student__profile__department=dept)
            return ODApplication.objects.filter(query).order_by('-updated_at', '-created_at')

        elif role == 'chairperson':
            query = ~Q(chairperson_status='pending')
            if user.assigned_chair_students.exists() and dept:
                query &= (Q(student__profile__chairperson=user) | Q(student__profile__department=dept))
            elif user.assigned_chair_students.exists():
                query &= Q(student__profile__chairperson=user)
            elif dept:
                query &= Q(student__profile__department=dept)
            return ODApplication.objects.filter(query).order_by('-updated_at', '-created_at')

        elif role == 'principal':
            return ODApplication.objects.filter(~Q(principal_status='pending')).order_by('-updated_at', '-created_at')
            
    return ODApplication.objects.none()

