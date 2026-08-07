from django import forms
from django.contrib.auth.models import User
from django.conf import settings
from .models import Profile, get_staff_signup_code

REGISTRATION_ROLE_CHOICES = (
    ('student', 'Student'),
    ('advisor', 'Advisor'),
    ('chairperson', 'Chairperson'),
    ('principal', 'Principal'),
)

class UserRegistrationForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput)
    password_confirm = forms.CharField(widget=forms.PasswordInput, label="Confirm Password")
    role = forms.ChoiceField(choices=REGISTRATION_ROLE_CHOICES)
    roll_number = forms.CharField(max_length=20, required=False)
    department = forms.ChoiceField(choices=Profile.DEPARTMENT_CHOICES, required=False)
    parent_email = forms.EmailField(max_length=254, required=False, label="Parent's Email")
    staff_code = forms.CharField(required=False, widget=forms.PasswordInput(attrs={'class': 'form-control'}), label="Staff Signup Code")

    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields:
            if field not in ['staff_code', 'role', 'department']:
                self.fields[field].widget.attrs.update({'class': 'form-control'})
        self.fields['role'].widget.attrs.update({'class': 'form-select'})
        self.fields['department'].widget.attrs.update({'class': 'form-select'})

    def clean_password_confirm(self):
        password = self.cleaned_data.get("password")
        password_confirm = self.cleaned_data.get("password_confirm")
        if password and password_confirm and password != password_confirm:
            raise forms.ValidationError("Passwords don't match")
        return password_confirm

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get("role")
        roll_number = cleaned_data.get("roll_number")
        department = cleaned_data.get("department")
        parent_email = cleaned_data.get("parent_email")
        staff_code = cleaned_data.get("staff_code")

        if role == 'admin':
            self.add_error('role', "Admin accounts cannot be created through self-registration.")
        elif role == 'student':
            if not roll_number:
                self.add_error('roll_number', "Roll Number is required for students.")
            if not department:
                self.add_error('department', "Department is required for students.")
            if not parent_email:
                self.add_error('parent_email', "Parent's Email is required for students.")
        elif role in ['advisor', 'chairperson']:
            current_key = get_staff_signup_code()
            if not department:
                self.add_error('department', "Department is required for advisors and chairpersons.")
            if not staff_code:
                self.add_error('staff_code', "Staff Signup Code is required for staff registration.")
            elif staff_code != current_key:
                self.add_error('staff_code', "Invalid staff signup code. Contact admin for the code.")
        elif role == 'principal':
            current_key = get_staff_signup_code()
            if not staff_code:
                self.add_error('staff_code', "Staff Signup Code is required for staff registration.")
            elif staff_code != current_key:
                self.add_error('staff_code', "Invalid staff signup code. Contact admin for the code.")
        
        return cleaned_data


class ForgotPasswordRequestForm(forms.Form):
    identity = forms.CharField(
        label="Username or Email",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter roll number, username, or email'})
    )


class VerifyOTPResetPasswordForm(forms.Form):
    otp = forms.CharField(
        max_length=6,
        min_length=6,
        label="6-Digit OTP",
        widget=forms.TextInput(attrs={'class': 'form-control text-center fs-4 fw-bold', 'placeholder': '123456', 'maxlength': '6'})
    )
    new_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Enter new password'})
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Confirm new password'})
    )

    def clean(self):
        cleaned_data = super().clean()
        pw = cleaned_data.get('new_password')
        cpw = cleaned_data.get('confirm_password')
        if pw and cpw and pw != cpw:
            self.add_error('confirm_password', "Passwords do not match.")
        if pw and len(pw) < 6:
            self.add_error('new_password', "Password must be at least 6 characters long.")
        return cleaned_data


class StudentCRUDForm(forms.Form):
    roll_number = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. CB.EN.U4CSE21001'})
    )
    first_name = forms.CharField(
        max_length=30,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name'})
    )
    last_name = forms.CharField(
        max_length=30, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last Name'})
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'student@amrita.edu'})
    )
    parent_email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'parent@example.com'})
    )
    department = forms.ChoiceField(
        choices=Profile.DEPARTMENT_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )


class UserProfileUpdateForm(forms.Form):
    first_name = forms.CharField(
        max_length=30,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    last_name = forms.CharField(
        max_length=30, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )
    department = forms.ChoiceField(
        choices=Profile.DEPARTMENT_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    roll_number = forms.CharField(
        max_length=20, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    parent_email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )


class AdminUserForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )
    first_name = forms.CharField(
        max_length=30, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    last_name = forms.CharField(
        max_length=30, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    role = forms.ChoiceField(
        choices=Profile.ROLE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    department = forms.ChoiceField(
        choices=[('', 'No Department / All')] + list(Profile.DEPARTMENT_CHOICES),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    roll_number = forms.CharField(
        max_length=20, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    parent_email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Leave blank to keep unchanged'})
    )


