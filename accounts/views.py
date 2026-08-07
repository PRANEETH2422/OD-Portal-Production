from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth import login, authenticate, logout
from django.contrib import messages
from .forms import UserRegistrationForm
from .models import Profile, SystemSetting, get_staff_signup_code
from django.contrib.auth.decorators import login_required
from od_app.models import ODApplication
from django.db.models import Q, Count
from django.contrib.auth.models import User
from django.conf import settings


def session_expired(request):
    """Called by JS when sessionStorage is empty — means browser was fully closed.
    Flushes the server session and redirects to login."""
    if request.user.is_authenticated:
        request.session.flush()
        logout(request)
    messages.info(request, 'Your session ended when the browser was closed. Please log in again.')
    return redirect('login')


def custom_login(request):

    """Custom login view. Session expires after inactivity (enforced by middleware)."""
    # Already logged in — go to dashboard
    if request.user.is_authenticated:
        return redirect('dashboard_redirect')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            # Always expire on browser close; inactivity timeout handled by middleware
            request.session.set_expiry(0)
            request.session['just_logged_in'] = True
            next_url = request.GET.get('next', 'dashboard_redirect')
            return redirect(next_url)
        else:
            messages.error(request, 'Invalid username or password. Please try again.')

    return render(request, 'accounts/login.html')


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

    if role == 'admin' or request.user.is_superuser:
        return redirect('admin_dashboard')
    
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


import random
from .models import PasswordResetOTP
from .forms import (
    ForgotPasswordRequestForm, VerifyOTPResetPasswordForm,
    StudentCRUDForm, UserProfileUpdateForm, AdminUserForm
)

def forgot_password_request(request):
    """Step 1 of Forgot Password: User inputs username or email to receive 6-digit OTP"""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = ForgotPasswordRequestForm(request.POST)
        if form.is_valid():
            identity = form.cleaned_data['identity'].strip()
            user = User.objects.filter(Q(username__iexact=identity) | Q(email__iexact=identity)).first()
            
            if not user:
                messages.error(request, "No account found with the provided username or email address.")
            elif not user.email:
                messages.error(request, "This account does not have a registered email address. Please contact your administrator.")
            else:
                # Generate 6-digit OTP
                otp_code = f"{random.randint(100000, 999999)}"
                # Invalidate existing unused OTPs
                PasswordResetOTP.objects.filter(user=user, is_used=False).update(is_used=True)
                # Save new OTP
                PasswordResetOTP.objects.create(user=user, otp=otp_code)
                
                # Send Email
                from django.core.mail import send_mail
                from django.conf import settings
                subject = "Password Reset OTP - Amrita OD Portal"
                message = (
                    f"Dear {user.get_full_name() or user.username},\n\n"
                    f"Your 6-digit verification code to reset your password is:\n\n"
                    f"  >>>  {otp_code}  <<<\n\n"
                    f"This code will expire in 15 minutes. If you did not request a password reset, please ignore this email.\n\n"
                    f"Regards,\nAmrita OD Portal Team"
                )
                try:
                    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).warning(f"Could not send email: {e}")

                request.session['reset_user_id'] = user.id
                messages.success(request, f"A 6-digit verification code has been sent to {user.email}. (OTP: {otp_code} for testing)")
                return redirect('forgot_password_verify')
    else:
        form = ForgotPasswordRequestForm()

    return render(request, 'accounts/forgot_password_request.html', {'form': form})


def forgot_password_verify(request):
    """Step 2 of Forgot Password: User inputs OTP and sets a new password"""
    user_id = request.session.get('reset_user_id')
    if not user_id:
        messages.error(request, "Session expired or invalid reset request. Please start again.")
        return redirect('forgot_password_request')

    user = get_object_or_404(User, pk=user_id)

    if request.method == 'POST':
        form = VerifyOTPResetPasswordForm(request.POST)
        if form.is_valid():
            input_otp = form.cleaned_data['otp'].strip()
            new_password = form.cleaned_data['new_password']
            
            # Retrieve latest valid OTP
            otp_obj = PasswordResetOTP.objects.filter(user=user, is_used=False).order_by('-created_at').first()
            
            if not otp_obj or otp_obj.otp != input_otp or not otp_obj.is_valid():
                messages.error(request, "Invalid or expired OTP code. Please try again.")
            else:
                # Update password
                user.set_password(new_password)
                user.save()
                otp_obj.is_used = True
                otp_obj.save()
                
                # Clear reset session
                if 'reset_user_id' in request.session:
                    del request.session['reset_user_id']
                    
                messages.success(request, "Your password has been reset successfully! You can now log in.")
                return redirect('login')
    else:
        form = VerifyOTPResetPasswordForm()

    return render(request, 'accounts/forgot_password_verify.html', {'form': form, 'user_email': user.email})


@login_required
def profile_view(request):
    """Allows Student, Advisor, Chairperson, etc. to view & update their profile (department, email, etc.)"""
    profile, _ = Profile.objects.get_or_create(user=request.user)
    
    if request.method == 'POST':
        form = UserProfileUpdateForm(request.POST)
        if form.is_valid():
            request.user.first_name = form.cleaned_data['first_name']
            request.user.last_name = form.cleaned_data['last_name']
            request.user.email = form.cleaned_data['email']
            request.user.save()
            
            profile.department = form.cleaned_data['department']
            if profile.role == 'student':
                profile.roll_number = form.cleaned_data['roll_number']
                profile.parent_email = form.cleaned_data['parent_email']
            profile.save()
            
            messages.success(request, "Profile updated successfully!")
            return redirect('profile_view')
    else:
        initial_data = {
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
            'email': request.user.email,
            'department': profile.department,
            'roll_number': profile.roll_number,
            'parent_email': profile.parent_email,
        }
        form = UserProfileUpdateForm(initial=initial_data)

    return render(request, 'accounts/profile.html', {'form': form, 'profile': profile})


@login_required
def advisor_add_student(request):
    """Allows Advisor or Chairperson to manually create/add a student"""
    if request.user.profile.role not in ['advisor', 'chairperson', 'admin'] and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    if request.method == 'POST':
        form = StudentCRUDForm(request.POST)
        if form.is_valid():
            roll_number = form.cleaned_data['roll_number'].strip()
            first_name = form.cleaned_data['first_name'].strip()
            last_name = form.cleaned_data['last_name'].strip()
            email = form.cleaned_data['email'].strip()
            parent_email = form.cleaned_data['parent_email'].strip()
            department = form.cleaned_data['department']
            
            if User.objects.filter(username=roll_number).exists():
                messages.error(request, f"A student with roll number / username '{roll_number}' already exists.")
            else:
                user = User.objects.create_user(
                    username=roll_number,
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    password="Amrita@123"
                )
                prof = user.profile
                prof.role = 'student'
                prof.roll_number = roll_number
                prof.parent_email = parent_email
                prof.department = department
                
                if request.user.profile.role == 'advisor':
                    prof.advisor = request.user
                    chair = User.objects.filter(profile__role='chairperson', profile__department=department).first()
                    if chair:
                        prof.chairperson = chair
                elif request.user.profile.role == 'chairperson':
                    prof.chairperson = request.user
                prof.save()

                messages.success(request, f"Student '{roll_number}' added successfully with default password 'Amrita@123'.")
                return redirect('dashboard')
    else:
        initial = {'department': request.user.profile.department}
        form = StudentCRUDForm(initial=initial)

    return render(request, 'accounts/student_form.html', {'form': form, 'action': 'Add'})


@login_required
def advisor_edit_student(request, student_id):
    """Allows Advisor or Chairperson to edit an assigned student's details"""
    if request.user.profile.role not in ['advisor', 'chairperson', 'admin'] and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    student_user = get_object_or_404(User, pk=student_id)
    student_prof = student_user.profile

    if request.method == 'POST':
        form = StudentCRUDForm(request.POST)
        if form.is_valid():
            student_user.first_name = form.cleaned_data['first_name'].strip()
            student_user.last_name = form.cleaned_data['last_name'].strip()
            student_user.email = form.cleaned_data['email'].strip()
            student_user.save()
            
            student_prof.roll_number = form.cleaned_data['roll_number'].strip()
            student_prof.parent_email = form.cleaned_data['parent_email'].strip()
            student_prof.department = form.cleaned_data['department']
            student_prof.save()

            messages.success(request, f"Student details for '{student_user.username}' updated successfully.")
            return redirect('dashboard')
    else:
        initial = {
            'roll_number': student_prof.roll_number or student_user.username,
            'first_name': student_user.first_name,
            'last_name': student_user.last_name,
            'email': student_user.email,
            'parent_email': student_prof.parent_email,
            'department': student_prof.department,
        }
        form = StudentCRUDForm(initial=initial)

    return render(request, 'accounts/student_form.html', {'form': form, 'action': 'Edit', 'student_user': student_user})


@login_required
def advisor_delete_student(request, student_id):
    """Allows Advisor or Chairperson to unassign/remove a student"""
    if request.user.profile.role not in ['advisor', 'chairperson', 'admin'] and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    student_user = get_object_or_404(User, pk=student_id)
    student_prof = student_user.profile

    if request.method == 'POST':
        if request.user.profile.role == 'advisor':
            student_prof.advisor = None
            student_prof.save()
            messages.success(request, f"Removed '{student_user.username}' from your assigned students list.")
        elif request.user.profile.role == 'chairperson':
            student_prof.chairperson = None
            student_prof.save()
            messages.success(request, f"Removed '{student_user.username}' from your department chairperson list.")
        elif request.user.profile.role == 'admin' or request.user.is_superuser:
            student_user.delete()
            messages.success(request, f"Deleted user '{student_user.username}' successfully.")

    return redirect('dashboard')


@login_required
def admin_dashboard(request):
    """Comprehensive Admin Dashboard with Global OD Management, Analytics, & Bulk Actions"""
    if request.user.profile.role != 'admin' and not request.user.is_superuser:
        messages.error(request, "Access denied. Admin privileges required.")
        return redirect('dashboard')

    active_tab = request.GET.get('tab', 'users')

    # 1. User Management Query & Filters
    search_query = request.GET.get('q', '').strip()
    role_filter = request.GET.get('role', '')
    dept_filter = request.GET.get('dept', '')

    users_qs = User.objects.select_related('profile').all().order_by('-date_joined')

    if search_query:
        users_qs = users_qs.filter(
            Q(username__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(profile__roll_number__icontains=search_query)
        )
    if role_filter:
        users_qs = users_qs.filter(profile__role=role_filter)
    if dept_filter:
        users_qs = users_qs.filter(profile__department=dept_filter)

    # 2. Global OD Applications Query & Filters
    od_search = request.GET.get('od_q', '').strip()
    od_status_filter = request.GET.get('od_status', '')
    od_dept_filter = request.GET.get('od_dept', '')

    od_applications_qs = ODApplication.objects.select_related('student', 'student__profile').all().order_by('-created_at')

    if od_search:
        od_applications_qs = od_applications_qs.filter(
            Q(student__username__icontains=od_search) |
            Q(student__first_name__icontains=od_search) |
            Q(student__last_name__icontains=od_search) |
            Q(student__profile__roll_number__icontains=od_search) |
            Q(reason__icontains=od_search)
        )
    if od_status_filter:
        od_applications_qs = od_applications_qs.filter(final_status=od_status_filter)
    if od_dept_filter:
        od_applications_qs = od_applications_qs.filter(student__profile__department=od_dept_filter)

    # 3. Overall Statistics & Metrics
    total_users = User.objects.count()
    total_students = Profile.objects.filter(role='student').count()
    total_advisors = Profile.objects.filter(role='advisor').count()
    total_chairpersons = Profile.objects.filter(role='chairperson').count()
    total_principals = Profile.objects.filter(role='principal').count()

    total_od_applications = ODApplication.objects.count()
    approved_od = ODApplication.objects.filter(final_status='approved').count()
    pending_od = ODApplication.objects.filter(final_status='pending').count()
    rejected_od = ODApplication.objects.filter(final_status='rejected').count()

    # 4. Department Metrics Breakdown
    dept_metrics = []
    for code, name in Profile.DEPARTMENT_CHOICES:
        stud_cnt = Profile.objects.filter(department=code, role='student').count()
        adv_cnt = Profile.objects.filter(department=code, role='advisor').count()
        chair_cnt = Profile.objects.filter(department=code, role='chairperson').count()
        od_cnt = ODApplication.objects.filter(student__profile__department=code).count()
        od_approved_cnt = ODApplication.objects.filter(student__profile__department=code, final_status='approved').count()
        dept_metrics.append({
            'code': code,
            'name': name,
            'students': stud_cnt,
            'advisors': adv_cnt,
            'chairpersons': chair_cnt,
            'total_ods': od_cnt,
            'approved_ods': od_approved_cnt,
        })

    # 5. Category Breakdown
    category_metrics = []
    for code, name in ODApplication.EVENT_CATEGORY_CHOICES:
        cnt = ODApplication.objects.filter(event_category=code).count()
        category_metrics.append({
            'code': code,
            'name': name,
            'count': cnt
        })

    # 6. Evidence & System Audit
    from od_app.models import EventEvidence
    from django.utils import timezone
    import datetime
    cutoff = timezone.now() - datetime.timedelta(days=14)
    expired_evidence_count = EventEvidence.objects.filter(uploaded_at__lt=cutoff).count()

    all_advisors = User.objects.filter(profile__role='advisor').select_related('profile')
    all_chairpersons = User.objects.filter(profile__role='chairperson').select_related('profile')

    context = {
        'active_tab': active_tab,
        'users': users_qs,
        'search_query': search_query,
        'role_filter': role_filter,
        'dept_filter': dept_filter,
        
        'od_applications': od_applications_qs,
        'od_search': od_search,
        'od_status_filter': od_status_filter,
        'od_dept_filter': od_dept_filter,

        'total_users': total_users,
        'total_students': total_students,
        'total_advisors': total_advisors,
        'total_chairpersons': total_chairpersons,
        'total_principals': total_principals,

        'total_od_applications': total_od_applications,
        'approved_od': approved_od,
        'pending_od': pending_od,
        'rejected_od': rejected_od,

        'dept_metrics': dept_metrics,
        'category_metrics': category_metrics,
        'expired_evidence_count': expired_evidence_count,

        'all_advisors': all_advisors,
        'all_chairpersons': all_chairpersons,

        'department_choices': Profile.DEPARTMENT_CHOICES,
        'role_choices': Profile.ROLE_CHOICES,
        'staff_registration_key': get_staff_signup_code(),
    }

    return render(request, 'accounts/admin_dashboard.html', context)



@login_required
def admin_create_user(request):
    """Allows Admin to create any user account"""
    if request.user.profile.role != 'admin' and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    if request.method == 'POST':
        form = AdminUserForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username'].strip()
            email = form.cleaned_data['email'].strip()
            first_name = form.cleaned_data['first_name'].strip()
            last_name = form.cleaned_data['last_name'].strip()
            role = form.cleaned_data['role']
            department = form.cleaned_data['department']
            roll_number = form.cleaned_data['roll_number'].strip()
            parent_email = form.cleaned_data['parent_email'].strip()
            raw_password = form.cleaned_data['password'] or "Amrita@123"

            if User.objects.filter(username=username).exists():
                messages.error(request, f"User '{username}' already exists.")
            else:
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    password=raw_password
                )
                if role == 'admin':
                    user.is_staff = True
                    user.save()
                    
                prof, _ = Profile.objects.get_or_create(user=user)
                prof.role = role
                prof.department = department
                prof.roll_number = roll_number
                prof.parent_email = parent_email
                prof.save()

                messages.success(request, f"User '{username}' ({role}) created successfully.")
                return redirect('admin_dashboard')
    else:
        form = AdminUserForm()

    return render(request, 'accounts/admin_user_form.html', {'form': form, 'action': 'Create'})


@login_required
def admin_edit_user(request, user_id):
    """Allows Admin to edit any user account"""
    if request.user.profile.role != 'admin' and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    target_user = get_object_or_404(User, pk=user_id)
    target_prof, _ = Profile.objects.get_or_create(user=target_user)

    if request.method == 'POST':
        form = AdminUserForm(request.POST)
        if form.is_valid():
            target_user.username = form.cleaned_data['username'].strip()
            target_user.email = form.cleaned_data['email'].strip()
            target_user.first_name = form.cleaned_data['first_name'].strip()
            target_user.last_name = form.cleaned_data['last_name'].strip()
            
            raw_pw = form.cleaned_data['password']
            if raw_pw:
                target_user.set_password(raw_pw)
                
            role = form.cleaned_data['role']
            if role == 'admin':
                target_user.is_staff = True
            target_user.save()

            target_prof.role = role
            target_prof.department = form.cleaned_data['department']
            target_prof.roll_number = form.cleaned_data['roll_number'].strip()
            target_prof.parent_email = form.cleaned_data['parent_email'].strip()
            target_prof.save()

            messages.success(request, f"User '{target_user.username}' updated successfully.")
            return redirect('admin_dashboard')
    else:
        initial = {
            'username': target_user.username,
            'email': target_user.email,
            'first_name': target_user.first_name,
            'last_name': target_user.last_name,
            'role': target_prof.role,
            'department': target_prof.department,
            'roll_number': target_prof.roll_number,
            'parent_email': target_prof.parent_email,
        }
        form = AdminUserForm(initial=initial)

    return render(request, 'accounts/admin_user_form.html', {'form': form, 'action': 'Edit', 'target_user': target_user})


@login_required
def admin_delete_user(request, user_id):
    """Allows Admin to delete any user account"""
    if request.user.profile.role != 'admin' and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    target_user = get_object_or_404(User, pk=user_id)
    if request.method == 'POST':
        if target_user == request.user:
            messages.error(request, "You cannot delete your own account while logged in.")
        else:
            username = target_user.username
            target_user.delete()
            messages.success(request, f"User account '{username}' deleted successfully.")
    return redirect(f"{reverse('admin_dashboard')}?tab=users")


@login_required
def admin_update_secret_key(request):
    """Allows Admin to update the Staff Signup Secret Key dynamically"""
    if request.user.profile.role != 'admin' and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    if request.method == 'POST':
        new_key = request.POST.get('staff_registration_key', '').strip()
        if new_key:
            SystemSetting.set_setting('STAFF_REGISTRATION_KEY', new_key)
            messages.success(request, f"Staff Signup Secret Key updated successfully to '{new_key}'.")
        else:
            messages.error(request, "Secret Key cannot be empty.")

    return redirect(f"{reverse('admin_dashboard')}?tab=audit")



@login_required
def admin_batch_user_action(request):
    """Batch actions on user accounts (Reset password, assign staff, delete)"""
    if request.user.profile.role != 'admin' and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    if request.method == 'POST':
        action = request.POST.get('action')
        user_ids = request.POST.getlist('user_ids')

        if not user_ids:
            messages.error(request, "No users were selected for batch operation.")
            return redirect('admin_dashboard')

        selected_users = User.objects.filter(id__in=user_ids)
        count = selected_users.count()

        if action == 'reset_password':
            for u in selected_users:
                u.set_password("Amrita@123")
                u.save()
            messages.success(request, f"Successfully reset passwords for {count} user(s) to 'Amrita@123'.")

        elif action == 'assign_advisor':
            advisor_id = request.POST.get('target_advisor_id')
            if not advisor_id:
                messages.error(request, "Please select an Advisor to assign.")
                return redirect('admin_dashboard')
            advisor = get_object_or_404(User, id=advisor_id)
            updated_count = 0
            for u in selected_users:
                if hasattr(u, 'profile') and u.profile.role == 'student':
                    u.profile.advisor = advisor
                    u.profile.save()
                    updated_count += 1
            messages.success(request, f"Successfully assigned Advisor '{advisor.username}' to {updated_count} student(s).")

        elif action == 'assign_chairperson':
            chairperson_id = request.POST.get('target_chairperson_id')
            if not chairperson_id:
                messages.error(request, "Please select a Chairperson to assign.")
                return redirect('admin_dashboard')
            chairperson = get_object_or_404(User, id=chairperson_id)
            updated_count = 0
            for u in selected_users:
                if hasattr(u, 'profile') and u.profile.role == 'student':
                    u.profile.chairperson = chairperson
                    u.profile.save()
                    updated_count += 1
            messages.success(request, f"Successfully assigned Chairperson '{chairperson.username}' to {updated_count} student(s).")

        elif action == 'delete':
            deleted_count = 0
            for u in selected_users:
                if u != request.user and not u.is_superuser:
                    u.delete()
                    deleted_count += 1
            messages.success(request, f"Deleted {deleted_count} user account(s).")

    return redirect('admin_dashboard')


@login_required
def admin_override_od(request, od_id):
    """Admin Override of OD Application status"""
    from django.utils import timezone
    if request.user.profile.role != 'admin' and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    od_app = get_object_or_404(ODApplication, id=od_id)

    if request.method == 'POST':
        override_status = request.POST.get('override_status')
        remark = request.POST.get('admin_remark', '').strip() or f"Overridden by Admin ({request.user.username})"
        now = timezone.now()

        if override_status in ['approved', 'rejected', 'pending']:
            od_app.advisor_status = override_status
            od_app.advisor_remarks = remark
            od_app.advisor_timestamp = now

            od_app.chairperson_status = override_status
            od_app.chairperson_remarks = remark
            od_app.chairperson_timestamp = now

            od_app.principal_status = override_status
            od_app.principal_remarks = remark
            od_app.principal_timestamp = now

            od_app.final_status = override_status
            od_app.save()

            messages.success(request, f"OD Application #{od_id} status overridden to '{override_status.upper()}' by Admin.")

    return redirect(f"{reverse('admin_dashboard')}?tab=ods")


@login_required
def admin_purge_expired_evidence(request):
    """Purge evidence files older than 14 days"""
    if request.user.profile.role != 'admin' and not request.user.is_superuser:
        messages.error(request, "Permission denied.")
        return redirect('dashboard')

    if request.method == 'POST':
        from od_app.views import cleanup_expired_evidence
        cleanup_expired_evidence()
        messages.success(request, f"Purged expired evidence files. Cleanup process completed.")

    return redirect(f"{reverse('admin_dashboard')}?tab=audit")


