from django import forms
from django.contrib.auth.models import User
from django.conf import settings
from .models import Profile

class UserRegistrationForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput)
    password_confirm = forms.CharField(widget=forms.PasswordInput, label="Confirm Password")
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)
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

        if role == 'student':
            if not roll_number:
                self.add_error('roll_number', "Roll Number is required for students.")
            if not department:
                self.add_error('department', "Department is required for students.")
            if not parent_email:
                self.add_error('parent_email', "Parent's Email is required for students.")
        elif role in ['advisor', 'chairperson']:
            if not department:
                self.add_error('department', "Department is required for advisors and chairpersons.")
            if not staff_code:
                self.add_error('staff_code', "Staff Signup Code is required for staff registration.")
            elif staff_code != settings.STAFF_REGISTRATION_KEY:
                self.add_error('staff_code', "Invalid staff signup code. Contact admin for the code.")
        elif role == 'principal':
            if not staff_code:
                self.add_error('staff_code', "Staff Signup Code is required for staff registration.")
            elif staff_code != settings.STAFF_REGISTRATION_KEY:
                self.add_error('staff_code', "Invalid staff signup code. Contact admin for the code.")
        
        return cleaned_data

