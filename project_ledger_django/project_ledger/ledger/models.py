"""
Project Ledger — data models.

Design notes:
- We use Django's built-in User model for authentication (both Administrator and
  Faculty sign in through the same Django auth system). Administrators are marked
  via `is_staff=True` (which also gives them access to the Django Admin at /admin/,
  used for most Faculty/Batch/Settings management instead of hand-built CRUD pages).
- FacultyProfile extends User with department-specific fields (Employee Code, Mobile,
  Designation, and which roles they're eligible for).
- A Batch has exactly one Guide (a FacultyProfile). Evaluators are assigned per
  review stage (Review 1 / Review 2) via ReviewAssignment, matching the "assign
  evaluators separately for Review 1 and Review 2" requirement.
- Evaluation stores one scoring session (a specific batch + review name + role +
  evaluator). ScoreEntry stores the per-student, per-criterion marks within it.
- Batch.frozen locks all Evaluations for that batch; only an admin (is_staff) can
  toggle it, enforced in the view layer.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


EMP_CODE_VALIDATOR = RegexValidator(
    regex=r'^[A-Za-z0-9]{1,10}$',
    message='Employee Code must be alphanumeric, up to 10 characters.'
)
MOBILE_VALIDATOR = RegexValidator(
    regex=r'^[0-9]{10}$',
    message='Mobile number must be exactly 10 digits.'
)

DESIGNATION_CHOICES = [
    ('Assistant Professor', 'Assistant Professor'),
    ('Associate Professor', 'Associate Professor'),
    ('Professor', 'Professor'),
    ('HOD', 'HOD'),
    ('Other', 'Other'),
]

REVIEW_BUCKET_CHOICES = [
    ('review1', 'Review 1'),
    ('review2', 'Review 2'),
]

EVALUATOR_ROLE_CHOICES = [
    ('guide', 'Guide'),
    ('evaluator1', 'Evaluator 1'),
    ('evaluator2', 'Evaluator 2'),
]

# Default marking scheme, matching the department's Phase-I Review evaluation form.
CRITERIA = [
    ('problem', 'Problem Statement & Literature Survey', 7),
    ('objectives', 'Objectives', 8),
    ('presentation', 'Presentation', 5),
    ('viva', 'Viva-Voce', 5),
]
CRITERIA_TOTAL = sum(c[2] for c in CRITERIA)  # 25


class FacultyProfile(models.Model):
    """Extends Django's User with department-specific faculty details."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='faculty_profile')
    emp_code = models.CharField(max_length=10, unique=True, validators=[EMP_CODE_VALIDATOR])
    designation = models.CharField(max_length=30, choices=DESIGNATION_CHOICES, default='Assistant Professor')
    mobile = models.CharField(max_length=10, validators=[MOBILE_VALIDATOR])
    can_be_guide = models.BooleanField(default=True, verbose_name='Eligible to be a Project Guide')
    can_be_evaluator = models.BooleanField(default=True, verbose_name='Eligible to be an Evaluator')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['user__first_name', 'user__last_name']
        verbose_name = 'Faculty'
        verbose_name_plural = 'Faculty'

    def __str__(self):
        return f'{self.user.get_full_name() or self.user.username} ({self.emp_code})'

    @property
    def name(self):
        return self.user.get_full_name() or self.user.username

    @property
    def email(self):
        return self.user.email


class Batch(models.Model):
    """A student project batch/team."""
    batch_code = models.CharField(max_length=30, unique=True)
    course_code = models.CharField(max_length=20, blank=True)
    project_title = models.CharField(max_length=255)
    domain = models.CharField(max_length=120, blank=True)
    academic_year = models.CharField(max_length=12, blank=True)
    guide = models.ForeignKey(
        FacultyProfile, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='guided_batches', limit_choices_to={'can_be_guide': True}
    )
    frozen = models.BooleanField(
        default=False,
        help_text='When frozen, no evaluation for this batch can be modified by anyone until an administrator unfreezes it.'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.batch_code} — {self.project_title}'

    def faculty_roles_for(self, faculty_profile):
        """
        Returns a list of role tokens this faculty member holds for this batch, e.g.
        ['guide', 'evaluator1@review1']. Used to scope what a logged-in faculty user
        can see/do.
        """
        roles = []
        if self.guide_id == faculty_profile.id:
            roles.append('guide')
        for ra in self.review_assignments.all():
            if ra.evaluator1_id == faculty_profile.id:
                roles.append(f'evaluator1@{ra.review_bucket}')
            if ra.evaluator2_id == faculty_profile.id:
                roles.append(f'evaluator2@{ra.review_bucket}')
        return roles

    def can_evaluate(self, faculty_profile, review_name, role):
        """True if faculty_profile is authorized to score (this batch, review_name, role)."""
        if role == 'guide':
            return self.guide_id == faculty_profile.id
        bucket = review_bucket_for(review_name)
        if not bucket:
            return False
        ra = self.review_assignments.filter(review_bucket=bucket).first()
        if not ra:
            return False
        return getattr(ra, f'{role}_id') == faculty_profile.id


def review_bucket_for(review_name):
    """Maps a free-text review stage name to 'review1' / 'review2' / None."""
    if not review_name:
        return None
    if 'Review 1' in review_name:
        return 'review1'
    if 'Review 2' in review_name:
        return 'review2'
    return None


class Student(models.Model):
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name='students')
    usn = models.CharField(max_length=30)
    name = models.CharField(max_length=150)

    class Meta:
        ordering = ['usn']
        unique_together = [('batch', 'usn')]

    def __str__(self):
        return f'{self.usn} — {self.name}'


class ReviewAssignment(models.Model):
    """Evaluator 1 / Evaluator 2 assignment for one review bucket (Review 1 or Review 2) of a batch."""
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name='review_assignments')
    review_bucket = models.CharField(max_length=10, choices=REVIEW_BUCKET_CHOICES)
    evaluator1 = models.ForeignKey(
        FacultyProfile, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+', limit_choices_to={'can_be_evaluator': True}
    )
    evaluator2 = models.ForeignKey(
        FacultyProfile, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+', limit_choices_to={'can_be_evaluator': True}
    )

    class Meta:
        unique_together = [('batch', 'review_bucket')]
        ordering = ['review_bucket']

    def __str__(self):
        return f'{self.batch.batch_code} — {self.get_review_bucket_display()}'

    def clean(self):
        if self.evaluator1_id and self.evaluator1_id == self.evaluator2_id:
            raise ValidationError('Evaluator 1 and Evaluator 2 must be different.')


class Evaluation(models.Model):
    """One scoring session: a specific batch, review stage, role, and the faculty who scored it."""
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name='evaluations')
    review_name = models.CharField(max_length=100)
    evaluator_role = models.CharField(max_length=12, choices=EVALUATOR_ROLE_CHOICES)
    evaluator = models.ForeignKey(FacultyProfile, on_delete=models.SET_NULL, null=True, related_name='evaluations_done')
    date = models.DateField(default=timezone.now)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('batch', 'review_name', 'evaluator_role')]
        ordering = ['review_name', 'evaluator_role']

    def __str__(self):
        return f'{self.batch.batch_code} · {self.review_name} · {self.get_evaluator_role_display()}'


class ScoreEntry(models.Model):
    """Per-student, per-criterion marks within one Evaluation."""
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name='scores')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='score_entries')
    problem = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    objectives = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    presentation = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    viva = models.DecimalField(max_digits=4, decimal_places=1, default=0)

    class Meta:
        unique_together = [('evaluation', 'student')]

    @property
    def total(self):
        return self.problem + self.objectives + self.presentation + self.viva

    def __str__(self):
        return f'{self.student.usn} — {self.total}/{CRITERIA_TOTAL}'


class CollegeSettings(models.Model):
    """Singleton-style record (always pk=1) holding letterhead/branding details."""
    college_name = models.CharField(max_length=200, default='ATME College of Engineering')
    dept_name = models.CharField(max_length=200, default='Department of Computer Science & Engineering')
    academic_year = models.CharField(max_length=12, default='2025-26')
    coordinator1 = models.CharField(max_length=150, blank=True)
    coordinator2 = models.CharField(max_length=150, blank=True)
    hod = models.CharField(max_length=150, blank=True)
    use_atme_logo = models.BooleanField(default=True)
    logo_url = models.URLField(
        blank=True,
        default='https://atme.edu.in/__l5e/assets-v1/ae1f959a-c0e6-46b5-9744-72955ac557f9/atme-logo.png'
    )

    class Meta:
        verbose_name = 'College Settings'
        verbose_name_plural = 'College Settings'

    def __str__(self):
        return self.college_name

    def save(self, *args, **kwargs):
        self.pk = 1  # enforce singleton
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass  # prevent deletion of the singleton row

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
