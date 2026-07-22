from django import forms
from django.forms import BaseModelFormSet, modelformset_factory

from .models import CRITERIA, Evaluation, ScoreEntry

ALL_REVIEW_OPTIONS = [
    'Phase I - Review 1',
    'Phase I - Review 2',
    'Phase II - Review 1',
    'Phase II - Review 2',
    'Final Viva-Voce',
]


class ReviewStageChoiceField(forms.CharField):
    """A free-text field, but the view restricts/populates <select> options per role."""
    pass


class EvaluationMetaForm(forms.Form):
    review_name = forms.CharField(max_length=100)
    date = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}))
    remarks = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}), required=False)


class ScoreEntryForm(forms.ModelForm):
    class Meta:
        model = ScoreEntry
        fields = ['problem', 'objectives', 'presentation', 'viva']
        widgets = {
            key: forms.NumberInput(attrs={'min': 0, 'max': maxv, 'step': '0.5', 'class': 'crit-input'})
            for key, label, maxv in CRITERIA
        }

    def clean(self):
        cleaned = super().clean()
        for key, label, maxv in CRITERIA:
            val = cleaned.get(key)
            if val is not None and (val < 0 or val > maxv):
                self.add_error(key, f'{label} must be between 0 and {maxv}.')
        return cleaned


ScoreEntryFormSet = modelformset_factory(ScoreEntry, form=ScoreEntryForm, extra=0)
