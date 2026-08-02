from django import forms
from .models import ODApplication, EventEvidence

class ODApplicationForm(forms.ModelForm):
    class Meta:
        model = ODApplication
        fields = ['event_category', 'from_date', 'to_date', 'from_time', 'to_time', 'reason', 'proof']
        widgets = {
            'event_category': forms.Select(attrs={'class': 'form-select'}),
            'from_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'to_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'from_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'to_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'reason': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'proof': forms.FileInput(attrs={'class': 'form-control'}),
        }

    def clean_proof(self):
        proof = self.cleaned_data.get('proof')
        if proof:
            ext = proof.name.split('.')[-1].lower()
            if ext not in ['pdf', 'jpg', 'jpeg', 'png']:
                raise forms.ValidationError("Only PDF, JPG, and PNG files are allowed.")
            if proof.size > 1 * 1024 * 1024:
                raise forms.ValidationError("File size must be under 1MB.")
        return proof


class EventEvidenceForm(forms.ModelForm):
    class Meta:
        model = EventEvidence
        fields = ['file', 'description']
        widgets = {
            'file': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*,.pdf'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional: Describe this evidence (e.g., "Hackathon participation certificate")'}),
        }
    
    def clean_file(self):
        file = self.cleaned_data.get('file')
        if file:
            ext = file.name.split('.')[-1].lower()
            if ext not in ['pdf', 'jpg', 'jpeg', 'png', 'gif']:
                raise forms.ValidationError("Only PDF and image files (JPG, PNG, GIF) are allowed.")
            # 1MB limit for evidence files
            if file.size > 1 * 1024 * 1024:
                raise forms.ValidationError("File size must be under 1MB.")
        return file
