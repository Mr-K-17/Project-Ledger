from django import forms
from django.contrib import admin, messages
from django.contrib.auth.models import User
from django.utils.crypto import get_random_string

from .models import (
    Batch, CollegeSettings, Evaluation, FacultyProfile, ReviewAssignment,
    ScoreEntry, Student,
)
from .notifications import send_registration_notifications


class StudentInline(admin.TabularInline):
    model = Student
    extra = 3


class ReviewAssignmentInline(admin.TabularInline):
    model = ReviewAssignment
    extra = 0
    max_num = 2
    fields = ['review_bucket', 'evaluator1', 'evaluator2']


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ['batch_code', 'project_title', 'domain', 'guide', 'frozen', 'student_count', 'created_at']
    list_filter = ['frozen', 'academic_year', 'domain']
    search_fields = ['batch_code', 'project_title', 'domain']
    inlines = [StudentInline, ReviewAssignmentInline]
    actions = ['freeze_batches', 'unfreeze_batches']

    def student_count(self, obj):
        return obj.students.count()
    student_count.short_description = 'Students'

    @admin.action(description='Freeze selected batches (locks all evaluations)')
    def freeze_batches(self, request, queryset):
        updated = queryset.update(frozen=True)
        self.message_user(request, f'{updated} batch(es) frozen.', level=messages.SUCCESS)

    @admin.action(description='Unfreeze selected batches')
    def unfreeze_batches(self, request, queryset):
        updated = queryset.update(frozen=False)
        self.message_user(request, f'{updated} batch(es) unfrozen.', level=messages.SUCCESS)


class FacultyProfileForm(forms.ModelForm):
    """
    Adds first-time-registration convenience fields (name/email, auto password) on top
    of the FacultyProfile model fields, without storing them on the model itself.
    """
    full_name = forms.CharField(max_length=150, required=True, label='Full Name')
    email = forms.EmailField(required=True, label='Email Address')

    class Meta:
        model = FacultyProfile
        fields = ['emp_code', 'designation', 'mobile', 'can_be_guide', 'can_be_evaluator']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['full_name'].initial = self.instance.user.get_full_name()
            self.fields['email'].initial = self.instance.user.email
            self.fields['emp_code'].disabled = True  # username is derived from this; don't allow silent drift


@admin.register(FacultyProfile)
class FacultyProfileAdmin(admin.ModelAdmin):
    form = FacultyProfileForm
    list_display = ['name', 'emp_code', 'designation', 'email', 'mobile', 'can_be_guide', 'can_be_evaluator', 'has_login']
    list_filter = ['designation', 'can_be_guide', 'can_be_evaluator']
    search_fields = ['emp_code', 'user__first_name', 'user__last_name', 'user__email']
    actions = ['reset_password_and_notify']

    def has_login(self, obj):
        return obj.user.has_usable_password()
    has_login.boolean = True
    has_login.short_description = 'Login Active'

    def save_model(self, request, obj, form, change):
        full_name = form.cleaned_data['full_name']
        email = form.cleaned_data['email']
        emp_code = form.cleaned_data['emp_code'].upper()
        is_new = not change

        if is_new:
            plain_password = get_random_string(10)
            user = User.objects.create_user(
                username=emp_code, email=email, password=plain_password,
                first_name=full_name.split(' ')[0], last_name=' '.join(full_name.split(' ')[1:]),
            )
            obj.user = user
        else:
            user = obj.user
            user.email = email
            names = full_name.split(' ')
            user.first_name, user.last_name = names[0], ' '.join(names[1:])
            user.save()
            plain_password = None

        obj.emp_code = emp_code
        super().save_model(request, obj, form, change)

        if is_new:
            self.message_user(
                request,
                f'Faculty "{full_name}" registered. Temporary password: {plain_password} '
                f'(also being emailed/texted to them now).',
                level=messages.SUCCESS,
            )
            send_registration_notifications(obj, plain_password)

    @admin.action(description='Reset password and resend login credentials')
    def reset_password_and_notify(self, request, queryset):
        for profile in queryset:
            plain_password = get_random_string(10)
            profile.user.set_password(plain_password)
            profile.user.save()
            send_registration_notifications(profile, plain_password)
        self.message_user(request, f'Password reset and notification sent for {queryset.count()} faculty member(s).', level=messages.SUCCESS)


@admin.register(CollegeSettings)
class CollegeSettingsAdmin(admin.ModelAdmin):
    list_display = ['college_name', 'dept_name', 'academic_year']

    def has_add_permission(self, request):
        # Singleton: only allow adding if none exists yet.
        return not CollegeSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


class ScoreEntryInline(admin.TabularInline):
    model = ScoreEntry
    extra = 0
    readonly_fields = ['student']
    can_delete = False


@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display = ['batch', 'review_name', 'evaluator_role', 'evaluator', 'date']
    list_filter = ['review_name', 'evaluator_role']
    search_fields = ['batch__batch_code', 'batch__project_title']
    inlines = [ScoreEntryInline]

    def has_add_permission(self, request):
        # Evaluations are created through the faculty-facing Evaluation Sheet, not here.
        return False
