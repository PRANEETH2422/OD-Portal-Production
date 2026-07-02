from django.shortcuts import render, redirect
from django.contrib.auth import login, authenticate
from django.contrib import messages
from .forms import UserRegistrationForm
from .models import Profile
from django.contrib.auth.decorators import login_required
from od_app.models import ODApplication
from django.db.models import Q, Count
from django.contrib.auth.models import User

def register(request):
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Set password properly
            user.set_password(form.cleaned_data['password'])
            user.save()
            
            # Update profile
            user.profile.role = form.cleaned_data['role']
            user.profile.roll_number = form.cleaned_data['roll_number']
            user.profile.department = form.cleaned_data['department']
            user.profile.parent_email = form.cleaned_data['parent_email']
            user.profile.save()
            
            messages.success(request, f'Account created for {user.username}! You can now log in.')
            return redirect('login')
    else:
        form = UserRegistrationForm()
    return render(request, 'accounts/register.html', {'form': form})

@login_required
def dashboard_redirect(request):
    # This view redirects users to the main dashboard after login
    return redirect('dashboard')

@login_required
def dashboard(request):
    profile = request.user.profile
    role = profile.role
    
    context = {
        'role': role,
    }
    
    if role == 'student':
        # Check if student is using default password
        context['is_default_password'] = request.user.check_password("Amrita@123")
        
        applications = ODApplication.objects.filter(student=request.user)
        context['applications_count'] = applications.count()
        # Progress Calculation: 
        # Advisor -> Chairperson -> Principal
        # Pending if Principal has not approved and no one has rejected
        context['pending_count'] = applications.filter(final_status='pending').count()
        context['approved_count'] = applications.filter(final_status='approved').count()
        context['rejected_count'] = applications.filter(final_status='rejected').count()
        template_name = 'accounts/dashboard.html'
    else:
        # Staff stats
        from od_app.utils import get_staff_applications
        context['pending_count'] = get_staff_applications(request.user, 'pending').count()
        
        if role == 'advisor':
            context['assigned_students'] = User.objects.filter(profile__advisor=request.user).select_related('profile')
            context['student_count'] = context['assigned_students'].count()
            template_name = 'od/advisor_dashboard.html'
        elif role == 'chairperson':
            context['assigned_students'] = User.objects.filter(profile__chairperson=request.user).select_related('profile')
            context['student_count'] = context['assigned_students'].count()
            template_name = 'od/chairperson_dashboard.html'
        elif role == 'principal':
            template_name = 'od/principal_dashboard.html'
            
        # Total processed by this user (from history)
        context['total_processed'] = get_staff_applications(request.user, 'history').count()

    return render(request, template_name, context)


@login_required
def upload_students(request):
    """Allows Advisors and Chairpersons to upload CSV or Excel lists to register students"""
    uploader_profile = request.user.profile
    if uploader_profile.role not in ['advisor', 'chairperson']:
        messages.error(request, "Permission denied. Only advisors and chairpersons can upload student lists.")
        return redirect('dashboard')
    
    results = []
    errors = []
    has_run = False
    
    if request.method == 'POST':
        has_run = True
        file = request.FILES.get('student_file')
        if not file:
            messages.error(request, "Please select a file to upload.")
            return redirect('upload_students')
            
        filename = file.name.lower()
        rows = []
        headers = []
        
        # Check if Excel file (.xlsx)
        if filename.endswith('.xlsx'):
            try:
                import openpyxl
                wb = openpyxl.load_workbook(file, read_only=True)
                sheet = wb.active
                
                # Extract headers from the first row
                for cell in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True)):
                    if cell is not None:
                        headers.append(str(cell).strip().lower())
                    else:
                        headers.append('')
                
                # Parse all subsequent rows
                for row_cells in sheet.iter_rows(min_row=2, values_only=True):
                    if not any(cell is not None for cell in row_cells):
                        continue
                    row_dict = {}
                    for col_idx, header in enumerate(headers):
                        if header and col_idx < len(row_cells):
                            cell_val = row_cells[col_idx]
                            row_dict[header] = str(cell_val).strip() if cell_val is not None else ''
                    if any(row_dict.values()):
                        rows.append(row_dict)
            except ImportError:
                messages.error(request, "Excel parsing library (openpyxl) is not installed. Please install it with 'pip install openpyxl' or upload a CSV file instead.")
                return render(request, 'accounts/upload_students.html')
            except Exception as e:
                messages.error(request, f"Error reading Excel file: {str(e)}")
                return render(request, 'accounts/upload_students.html')
                
        elif filename.endswith('.csv'):
            try:
                import csv
                import io
                data = file.read().decode('utf-8')
                io_string = io.StringIO(data)
                reader = csv.reader(io_string)
                
                headers = [h.strip().lower() for h in next(reader)]
                
                for row in reader:
                    if not row:
                        continue
                    row_dict = {}
                    for idx, header in enumerate(headers):
                        if idx < len(row) and header:
                            row_dict[header] = row[idx].strip()
                    if any(row_dict.values()):
                        rows.append(row_dict)
            except Exception as e:
                messages.error(request, f"Error reading CSV file: {str(e)}")
                return render(request, 'accounts/upload_students.html')
        else:
            messages.error(request, "Invalid file format. Only CSV (.csv) and Excel (.xlsx) files are supported.")
            return redirect('upload_students')
            
        # Expected column headers mappings
        header_map = {
            'roll_number': ['roll_number', 'roll number', 'rollno', 'roll_no', 'username', 'student_id'],
            'email': ['email', 'email_address', 'email address'],
            'first_name': ['first_name', 'first name', 'firstname', 'name'],
            'last_name': ['last_name', 'last name', 'lastname'],
            'parent_email': ['parent_email', 'parent email', 'parent_email_address', 'parent email address'],
            'department': ['department', 'dept', 'branch']
        }
        
        mapped_headers = {}
        for std_h, aliases in header_map.items():
            for header in headers:
                if header in aliases:
                    mapped_headers[std_h] = header
                    break
        
        if 'roll_number' not in mapped_headers or 'email' not in mapped_headers:
            messages.error(request, f"Invalid headers. The file must contain 'roll_number' (or 'username') and 'email' columns. Found columns: {', '.join(headers)}")
            return render(request, 'accounts/upload_students.html')
            
        processed_count = 0
        updated_count = 0
        
        for row_idx, row in enumerate(rows, start=2):
            roll_no = row.get(mapped_headers['roll_number'], '').strip()
            email = row.get(mapped_headers['email'], '').strip()
            
            if not roll_no or not email:
                errors.append(f"Row {row_idx}: Missing roll number or email.")
                continue
                
            first_name = row.get(mapped_headers.get('first_name', ''), '').strip()
            last_name = row.get(mapped_headers.get('last_name', ''), '').strip()
            parent_email = row.get(mapped_headers.get('parent_email', ''), '').strip()
            department_val = row.get(mapped_headers.get('department', ''), '').strip()
            
            if first_name and not last_name and ' ' in first_name:
                parts = first_name.split(' ', 1)
                first_name, last_name = parts[0], parts[1]
                
            try:
                junk_password = "Amrita@123"
                user_exists = User.objects.filter(username=roll_no).first() or User.objects.filter(email=email).first()
                
                # Determine department value to use
                dept_to_use = department_val if department_val else uploader_profile.department
                
                if user_exists:
                    user = user_exists
                    if first_name:
                        user.first_name = first_name
                    if last_name:
                        user.last_name = last_name
                    user.save()
                    
                    profile, _ = Profile.objects.get_or_create(user=user)
                    profile.roll_number = roll_no
                    if parent_email:
                        profile.parent_email = parent_email
                    if dept_to_use:
                        profile.department = dept_to_use
                        
                    if uploader_profile.role == 'advisor':
                        profile.advisor = request.user
                    elif uploader_profile.role == 'chairperson':
                        profile.chairperson = request.user
                    profile.save()
                    
                    updated_count += 1
                    status = "Updated Relationship"
                else:
                    user = User.objects.create_user(
                        username=roll_no,
                        email=email,
                        first_name=first_name,
                        last_name=last_name,
                        password=junk_password
                    )
                    
                    profile, _ = Profile.objects.get_or_create(user=user)
                    profile.role = 'student'
                    profile.roll_number = roll_no
                    profile.parent_email = parent_email
                    if dept_to_use:
                        profile.department = dept_to_use
                        
                    if uploader_profile.role == 'advisor':
                        profile.advisor = request.user
                        chair = User.objects.filter(profile__role='chairperson', profile__department=dept_to_use).first()
                        if chair:
                            profile.chairperson = chair
                    elif uploader_profile.role == 'chairperson':
                        profile.chairperson = request.user
                    profile.save()
                    
                    processed_count += 1
                    status = "Registered Successfully"
                    
                results.append({
                    'roll_number': roll_no,
                    'name': f"{first_name} {last_name}".strip() or roll_no,
                    'email': email,
                    'status': status,
                    'password': junk_password if not user_exists else '(Unchanged)'
                })
            except Exception as e:
                errors.append(f"Row {row_idx} ({roll_no}): {str(e)}")
                
        if processed_count > 0 or updated_count > 0:
            messages.success(request, f"Upload complete! Registered {processed_count} new student(s) and updated {updated_count} student relationship(s).")
        if errors:
            messages.warning(request, f"Encountered {len(errors)} error(s) during upload. See details below.")
            
    return render(request, 'accounts/upload_students.html', {
        'results': results,
        'errors_list': errors,
        'has_run': has_run
    })


@login_required
def change_password(request):
    """Allows students (and other users) to change their password securely"""
    from django.contrib.auth.forms import PasswordChangeForm
    from django.contrib.auth import update_session_auth_hash
    
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            # Update session hash to keep user logged in
            update_session_auth_hash(request, user)
            
            # Send confirmation email
            try:
                send_password_change_confirmation_email(user)
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Failed to send password change email: {str(e)}")
                
            messages.success(request, 'Your password was successfully updated!')
            return redirect('dashboard')
        else:
            messages.error(request, 'Please correct the error(s) below.')
    else:
        form = PasswordChangeForm(request.user)
    return render(request, 'accounts/change_password.html', {'form': form})


def send_password_change_confirmation_email(user):
    """Sends confirmation email to student when their password changes"""
    from django.core.mail import send_mail
    from django.conf import settings
    from django.utils import timezone
    
    subject = "Password Changed Successfully - Amrita OD Portal"
    message = (
        f"Dear {user.get_full_name() or user.username},\n\n"
        f"This is a confirmation that the password for your Amrita OD Portal account ({user.username}) "
        f"has been changed successfully on {timezone.now().strftime('%B %d, %Y at %I:%M %p')}.\n\n"
        f"If you did not make this change, please contact your department advisor or administrator immediately.\n\n"
        f"Regards,\n"
        f"Amrita OD Portal Team"
    )
    
    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL or 'noreply@amrita.edu',
        recipient_list=[user.email],
        fail_silently=False,
    )
