from datetime import date

from django import forms
from django.utils import timezone

from .models import AppraisalFile

# Earliest assignment date accepted; anything older is a typo (year 1200 used to be accepted)
EARLIEST_ASSIGNMENT = date(2000, 1, 1)


class AppraisalForm(forms.ModelForm):
    class Meta:
        model = AppraisalFile
        fields = ['claim_number', 'vehicle_desc', 'date_assigned', 'is_priority', 'status', 'tags']
        widgets = {
            'date_assigned': forms.DateInput(attrs={'type': 'date'}),
            'tags': forms.CheckboxSelectMultiple,
        }
        labels = {
            'vehicle_desc': 'Vehicle Year/Make/Model',
            'is_priority': 'Flag as Priority',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Let the browser's date picker grey out future days too (Django still checks below)
        self.fields['date_assigned'].widget.attrs['max'] = timezone.localdate().isoformat()
        self.fields['date_assigned'].widget.attrs['min'] = EARLIEST_ASSIGNMENT.isoformat()

    def clean_date_assigned(self):
        """A file can't be assigned in the future or before 2000; this catches typos like 2062 or 1200."""
        assigned = self.cleaned_data['date_assigned']
        if assigned > timezone.localdate():
            raise forms.ValidationError("The assignment date can't be in the future.")
        if assigned < EARLIEST_ASSIGNMENT:
            raise forms.ValidationError(f"The assignment date can't be before {EARLIEST_ASSIGNMENT:%B %d, %Y}.")
        return assigned
