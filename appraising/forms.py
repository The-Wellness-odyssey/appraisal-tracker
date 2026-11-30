from datetime import date

from django import forms
from django.utils import timezone

from .models import AppraisalFile, VehicleValuation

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


class ValuationForm(forms.ModelForm):
    """A new valuation on a file's detail page. Limits (0 to $10,000,000, notes up to
    2,000 characters) come from the model's validators."""
    class Meta:
        model = VehicleValuation
        fields = ['market_value', 'diminished_value', 'negotiation_notes']
        labels = {'market_value': 'Market value ($)', 'diminished_value': 'Diminished value ($)', 'negotiation_notes': 'Notes'}
        widgets = {
            'market_value': forms.NumberInput(attrs={'min': 0, 'max': 10_000_000, 'step': 1}),
            'diminished_value': forms.NumberInput(attrs={'min': 0, 'max': 10_000_000, 'step': 1}),
            'negotiation_notes': forms.Textarea(attrs={'rows': 3, 'maxlength': 2000}),
        }

    def clean(self):
        cleaned = super().clean()
        market, diminished = cleaned.get('market_value'), cleaned.get('diminished_value')
        # A car can't lose more value than it is worth
        if market is not None and diminished is not None and diminished > market:
            self.add_error('diminished_value', "Diminished value can't be more than the market value.")
        return cleaned
