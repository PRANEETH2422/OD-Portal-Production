import os
from django.shortcuts import render, redirect, get_object_or_404
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import ODApplication
from .forms import ODApplicationForm
from django.db.models import Q
import csv
from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from django.utils import timezone
from reportlab.platypus import Image
import requests
from io import BytesIO

@login_required
def apply_od(request):
    if request.user.profile.role != 'student':
        messages.error(request, "Only students can apply for OD.")
        return redirect('dashboard')
    
    if request.method == 'POST':
        form = ODApplicationForm(request.POST, request.FILES)
        if form.is_valid():
            od_app = form.save(commit=False)
            od_app.student = request.user
            od_app.save()
            
            # Send parent email notification
            from .utils import send_parent_od_notification, create_staff_od_notifications
            send_parent_od_notification(od_app, 'applied')
            
            # Create in-app notifications for staff (Advisor, Chairperson, Principal)
            create_staff_od_notifications(od_app)
            
            messages.success(request, "OD Application submitted successfully!")
            return redirect('od_history')
    else:
        form = ODApplicationForm()
    return render(request, 'od/apply_od.html', {'form': form})

@login_required
def od_history(request):
    if request.user.profile.role != 'student':
        return redirect('dashboard')
    
    # Auto-cleanup expired event evidence
    cleanup_expired_evidence()
    
    applications = ODApplication.objects.filter(student=request.user).order_by('-created_at')
    return render(request, 'od/od_history.html', {'applications': applications})

@login_required
def od_requests(request):
    role = request.user.profile.role
    if role == 'student':
        return redirect('dashboard')
    
    from .utils import get_staff_applications
    applications = get_staff_applications(request.user, 'pending')

    # Filtering
    month = request.GET.get('month')
    days_count = request.GET.get('days')

    if month:
        applications = applications.filter(from_date__month=month)
    
    if days_count:
        try:
            days_int = int(days_count)
            if days_int >= 5:
                applications = [app for app in applications if app.total_days >= 5]
            else:
                applications = [app for app in applications if app.total_days == days_int]
        except ValueError:
            pass

    # Attach student's history to each application
    for app in applications:
        app.student_history = ODApplication.objects.filter(
            student=app.student,
            final_status='approved'
        ).exclude(pk=app.pk).order_by('-from_date')
        app.total_approved_days = sum(h.total_days for h in app.student_history)
        app.previous_od_count = app.student_history.count()

    return render(request, 'od/od_requests.html', {
        'applications': applications,
        'current_month': month,
        'current_days': days_count
    })

@login_required
def approve_reject_od(request, pk, decision):
    role = request.user.profile.role
    if role == 'student':
        return redirect('dashboard')
    
    od_app = get_object_or_404(ODApplication, pk=pk)
    
    # Department and Advisor routing check
    if role == 'advisor':
        student_advisor = getattr(od_app.student.profile, 'advisor', None)
        if student_advisor and student_advisor != request.user:
            messages.error(request, "Access denied. Student is assigned to a different advisor.")
            return redirect('od_requests')
        elif request.user.assigned_students.exists() and student_advisor != request.user:
            messages.error(request, "Access denied. You can only process OD applications for your assigned students.")
            return redirect('od_requests')

    if role in ['advisor', 'chairperson']:
        user_dept = request.user.profile.department
        if user_dept and od_app.student.profile.department != user_dept:
            messages.error(request, "Access denied. Student is in a different department.")
            return redirect('od_requests')
            
    remarks = request.POST.get('remarks', '')
    status = 'approved' if decision == 'approve' else 'rejected'
    
    if role == 'advisor':
        od_app.advisor_status = status
        od_app.advisor_remarks = remarks
        od_app.advisor_timestamp = timezone.now()
        if status == 'rejected':
            od_app.final_status = 'rejected'
            
    elif role == 'chairperson' and od_app.advisor_status == 'approved':
        od_app.chairperson_status = status
        od_app.chairperson_remarks = remarks
        od_app.chairperson_timestamp = timezone.now()
        if status == 'rejected':
            od_app.final_status = 'rejected'
            
    elif role == 'principal' and od_app.chairperson_status == 'approved':
        od_app.principal_status = status
        od_app.principal_remarks = remarks
        od_app.principal_timestamp = timezone.now()
        if status == 'approved':
            od_app.final_status = 'approved'
            # Send parent email notification for Principal approval
            from .utils import send_parent_od_notification
            send_parent_od_notification(od_app, 'approved')
        else:
            od_app.final_status = 'rejected'
    else:
        messages.error(request, "Permission denied or invalid workflow step.")
        return redirect('od_requests')
    
    od_app.save()
    messages.success(request, f"OD Application {status} successfully!")
    return redirect('od_requests')


@login_required
def delete_od(request, pk):
    """Allows student to delete their OD application BEFORE the Advisor approves/rejects it"""
    application = get_object_or_404(ODApplication, pk=pk)
    
    if request.user != application.student:
        messages.error(request, "You can only delete your own OD applications.")
        return redirect('od_history')
        
    if application.advisor_status != 'pending':
        messages.error(request, "Cannot delete application because the Advisor has already reviewed it.")
        return redirect('od_history')
        
    if request.method == 'POST':
        if application.proof:
            try:
                application.proof.delete(save=False)
            except Exception:
                pass
        application.delete()
        messages.success(request, "OD Application deleted successfully.")
        
    return redirect('od_history')


@login_required
def edit_advisor_remark(request, pk):
    """Allows Advisor to edit their approval/rejection comment in the future"""
    role = request.user.profile.role
    if role not in ['advisor', 'admin'] and not request.user.is_superuser:
        messages.error(request, "Permission denied. Only advisors can edit advisor comments.")
        return redirect('od_requests')
        
    od_app = get_object_or_404(ODApplication, pk=pk)
    
    if request.method == 'POST':
        new_remarks = request.POST.get('advisor_remarks', '').strip()
        od_app.advisor_remarks = new_remarks
        od_app.save()
        messages.success(request, "Advisor comment updated successfully!")
        
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or 'od_requests'
    return redirect(next_url)

def cleanup_expired_evidence():
    """Finds and deletes all EventEvidence records and files older than 14 days"""
    from django.utils import timezone
    import datetime
    from .models import EventEvidence
    import logging
    
    logger = logging.getLogger(__name__)
    cutoff = timezone.now() - datetime.timedelta(days=14)
    expired = EventEvidence.objects.filter(uploaded_at__lt=cutoff)
    if expired.exists():
        for evidence in expired:
            try:
                if evidence.file:
                    evidence.file.delete(save=False)
                evidence.delete()
                logger.info(f"Successfully cleaned up expired evidence ID {evidence.pk}")
            except Exception as e:
                logger.error(f"Error during expired evidence cleanup: {str(e)}")

@login_required
def staff_history(request):
    role = request.user.profile.role
    if role == 'student':
        return redirect('dashboard')
    
    # Auto-cleanup expired event evidence
    cleanup_expired_evidence()
    
    from .utils import get_staff_applications
    applications = get_staff_applications(request.user, 'history')

    # Filtering
    month = request.GET.get('month')
    days_count = request.GET.get('days')

    if month:
        applications = applications.filter(from_date__month=month)
    
    if days_count:
        try:
            days_int = int(days_count)
            if days_int >= 5:
                applications = [app for app in applications if app.total_days >= 5]
            else:
                applications = [app for app in applications if app.total_days == days_int]
        except ValueError:
            pass
        
    for app in applications:
        app.previous_od_count = ODApplication.objects.filter(
            student=app.student, 
            final_status='approved'
        ).exclude(pk=app.pk).count()

    return render(request, 'od/od_staff_history.html', {
        'applications': applications,
        'current_month': month,
        'current_days': days_count
    })

@login_required
def export_od_csv(request, scope):
    role = request.user.profile.role
    if role == 'student':
        return redirect('dashboard')
    
    from .utils import get_staff_applications
    applications = get_staff_applications(request.user, scope)

    # Apply same filters as the dashboard
    month = request.GET.get('month')
    days_count = request.GET.get('days')

    if month:
        applications = applications.filter(from_date__month=month)
    
    if days_count:
        try:
            days_int = int(days_count)
            if days_int >= 5:
                applications = [app for app in applications if app.total_days >= 5]
            else:
                applications = [app for app in applications if app.total_days == days_int]
        except ValueError:
            pass

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="od_applications_{scope}_{timezone.now().strftime("%Y%m%d")}.csv"'
    
    writer = csv.writer(response)
    writer.writerow(['Student Name', 'Username', 'Roll Number', 'Dept', 'Category', 'From Date', 'To Date', 'Timing', 'Total Days', 'Prev OD Count', 'Reason', 'Advisor Status', 'Chairperson Status', 'Principal Status', 'Final Status'])
    
    for app in applications:
        prev_count = ODApplication.objects.filter(student=app.student, final_status='approved').exclude(pk=app.pk).count()
        timing_str = f"{app.from_time.strftime('%I:%M %p') if app.from_time else '09:00 AM'} - {app.to_time.strftime('%I:%M %p') if app.to_time else '05:00 PM'}"
        writer.writerow([
            app.student.get_full_name() or app.student.username,
            app.student.username,
            app.student.profile.roll_number,
            app.student.profile.department,
            app.get_event_category_display(),
            str(app.from_date),
            str(app.to_date),
            timing_str,
            app.total_days,
            prev_count,
            app.reason,
            app.advisor_status,
            app.chairperson_status,
            app.principal_status,
            app.final_status
        ])
    
    return response

@login_required
def export_od_pdf(request, scope):
    role = request.user.profile.role
    if role == 'student':
        return redirect('dashboard')
    
    from .utils import get_staff_applications
    applications = get_staff_applications(request.user, scope)

    # Filtering
    month = request.GET.get('month')
    days_count = request.GET.get('days')

    if month:
        applications = applications.filter(from_date__month=month)
    
    if days_count:
        try:
            days_int = int(days_count)
            if days_int >= 5:
                applications = [app for app in applications if app.total_days >= 5]
            else:
                applications = [app for app in applications if app.total_days == days_int]
        except ValueError:
            pass

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="od_applications_{scope}_{timezone.now().strftime("%Y%m%d")}.pdf"'
    
    doc = SimpleDocTemplate(response, pagesize=landscape(letter))
    elements = []
    
    # Add Logo
    logo_path = os.path.join(settings.BASE_DIR, 'static', 'images', 'logo.png')
    if os.path.exists(logo_path):
        try:
            logo_img = Image(logo_path, width=150, height=50)
            logo_img.hAlign = 'LEFT'
            elements.append(logo_img)
        except Exception as e:
            print(f"Error loading logo for PDF: {e}")

    styles = getSampleStyleSheet()
    title_style = styles['Heading1']
    title_text = f"OD Applications Report - {scope.capitalize()} ({role.capitalize()})"
    elements.append(Paragraph(title_text, title_style))
    elements.append(Spacer(1, 12))
    
    data = [['Student', 'Roll No', 'Category', 'Dates & Time', 'Days', 'Reason', 'Advisor', 'Chair', 'Principal', 'Final']]
    for app in applications:
        reason_text = app.reason[:80] + '...' if len(app.reason) > 80 else app.reason
        timing_str = f"{app.from_time.strftime('%I:%M %p') if app.from_time else ''} to {app.to_time.strftime('%I:%M %p') if app.to_time else ''}"
        date_time_text = f"{app.from_date} to {app.to_date}\n({timing_str})"
        data.append([
            app.student.get_full_name() or app.student.username,
            app.student.profile.roll_number,
            app.get_event_category_display(),
            Paragraph(date_time_text, styles['Normal']),
            str(app.total_days),
            Paragraph(reason_text, styles['Normal']),
            app.advisor_status,
            app.chairperson_status,
            app.principal_status,
            app.final_status
        ])
    
    table = Table(data, colWidths=[85, 60, 85, 110, 25, 130, 40, 40, 40, 40])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    elements.append(table)
    doc.build(elements)
    
    return response


@login_required
def upload_evidence(request, pk):
    """Allow students to upload event evidence after full approval"""
    from .models import EventEvidence
    from .forms import EventEvidenceForm
    
    application = get_object_or_404(ODApplication, pk=pk)
    
    # Only the student who created the application can upload evidence
    if request.user != application.student:
        messages.error(request, "You can only upload evidence for your own applications.")
        return redirect('od_history')
    
    # Only allow uploads for fully approved applications
    if not application.is_fully_approved:
        messages.error(request, "You can only upload evidence after your application is fully approved.")
        return redirect('od_history')
    
    if request.method == 'POST':
        form = EventEvidenceForm(request.POST, request.FILES)
        if form.is_valid():
            evidence = form.save(commit=False)
            evidence.application = application
            evidence.save()
            
            # Send certificate to advisor email
            from .utils import send_advisor_certificate_notification
            send_advisor_certificate_notification(evidence)
            
            messages.success(request, "Certificate uploaded and sent to your advisor successfully!")
            return redirect('od_history')
    else:
        form = EventEvidenceForm()
    
    return render(request, 'od/upload_evidence.html', {
        'form': form,
        'application': application
    })


@login_required
def delete_evidence(request, pk):
    """Allow students to delete their uploaded evidence"""
    from .models import EventEvidence
    
    evidence = get_object_or_404(EventEvidence, pk=pk)
    application = evidence.application
    
    # Only the student who owns the application can delete evidence
    if request.user != application.student:
        messages.error(request, "You can only delete evidence from your own applications.")
        return redirect('od_history')
    
    if request.method == 'POST':
        # Delete the file from storage
        if evidence.file:
            evidence.file.delete()
        evidence.delete()
        messages.success(request, "Evidence deleted successfully!")
    
    return redirect('od_history')


@login_required
def mark_all_notifications_read(request):
    """Marks all notifications as read for the logged in user"""
    from .models import Notification
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        from django.http import JsonResponse
        return JsonResponse({'status': 'ok'})
    return redirect(request.META.get('HTTP_REFERER', 'dashboard'))

