from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import ALL_REVIEW_OPTIONS, EvaluationMetaForm, ScoreEntryFormSet
from .models import (
    CRITERIA, CRITERIA_TOTAL, Batch, CollegeSettings, Evaluation, FacultyProfile,
    ScoreEntry, Student, review_bucket_for,
)

ROLE_LABELS = {'guide': 'Guide', 'evaluator1': 'Evaluator 1', 'evaluator2': 'Evaluator 2'}


def _profile(request):
    """Returns the logged-in user's FacultyProfile, or None for admins without one."""
    return getattr(request.user, 'faculty_profile', None)


def home_redirect(request):
    return redirect('dashboard' if request.user.is_authenticated else 'login')


@login_required
def dashboard(request):
    profile = _profile(request)
    if request.user.is_staff:
        batches = Batch.objects.all().prefetch_related('students', 'review_assignments')
        context = {'is_admin': True, 'batches': batches}
    else:
        all_batches = Batch.objects.all().prefetch_related('students', 'review_assignments')
        assignments = []
        for b in all_batches:
            roles = b.faculty_roles_for(profile) if profile else []
            if roles:
                assignments.append({'batch': b, 'roles': roles})
        context = {'is_admin': False, 'assignments': assignments}
    return render(request, 'ledger/dashboard.html', context)


def _allowed_roles_for(request, batch):
    """Which evaluator_role values the current user may pick for this batch."""
    if request.user.is_staff:
        return ['evaluator1', 'evaluator2', 'guide']
    profile = _profile(request)
    if not profile:
        return []
    held = batch.faculty_roles_for(profile)
    roles = []
    if 'guide' in held:
        roles.append('guide')
    if any(r.startswith('evaluator1') for r in held):
        roles.append('evaluator1')
    if any(r.startswith('evaluator2') for r in held):
        roles.append('evaluator2')
    return roles


def _allowed_reviews_for(request, batch, role):
    """Which review stage names the current user may pick, for the given role."""
    if request.user.is_staff or role == 'guide':
        return ALL_REVIEW_OPTIONS
    profile = _profile(request)
    if not profile:
        return []
    allowed_buckets = [
        ra.review_bucket for ra in batch.review_assignments.all()
        if getattr(ra, f'{role}_id') == profile.id
    ]
    return [r for r in ALL_REVIEW_OPTIONS if review_bucket_for(r) in allowed_buckets]


@login_required
def evaluation_sheet(request, batch_id):
    batch = get_object_or_404(Batch.objects.prefetch_related('students', 'review_assignments'), pk=batch_id)
    profile = _profile(request)
    allowed_roles = _allowed_roles_for(request, batch)

    if not allowed_roles:
        messages.error(request, 'You are not assigned to this batch as Guide or Evaluator.')
        return redirect('dashboard')

    role = request.POST.get('role') or request.GET.get('role') or allowed_roles[0]
    if role not in allowed_roles:
        messages.error(request, 'You are not authorized for that role on this batch.')
        return redirect('dashboard')

    allowed_reviews = _allowed_reviews_for(request, batch, role)
    review_name = request.POST.get('review_name') or request.GET.get('review_name') or (allowed_reviews[0] if allowed_reviews else '')
    if allowed_reviews and review_name not in allowed_reviews:
        review_name = allowed_reviews[0]

    if not request.user.is_staff and profile and not batch.can_evaluate(profile, review_name, role):
        messages.error(request, 'You are not authorized to evaluate this batch for that review stage.')
        return redirect('dashboard')

    if not request.user.is_staff and profile and not batch.can_evaluate(profile, review_name, role):
        messages.error(request, 'You are not authorized to evaluate this batch for that review stage.')
        return redirect('dashboard')

    students = list(batch.students.all())

    # Always ensure the Evaluation + one ScoreEntry per student exist before rendering
    # the formset, so the GET page and the subsequent POST always agree on row count
    # (a mismatch here would silently drop scores on the very first save).
    evaluation, created = Evaluation.objects.get_or_create(
        batch=batch, review_name=review_name, evaluator_role=role,
        defaults={'evaluator': profile, 'date': timezone.now().date()},
    )
    for student in students:
        ScoreEntry.objects.get_or_create(evaluation=evaluation, student=student)
    queryset = ScoreEntry.objects.filter(evaluation=evaluation).order_by('student__usn')

    if request.method == 'POST':
        if batch.frozen:
            messages.error(request, 'This batch is frozen — an administrator must unfreeze it before evaluations can be modified.')
            return redirect('evaluation_sheet', batch_id=batch.id)

        meta_form = EvaluationMetaForm(request.POST)
        formset = ScoreEntryFormSet(request.POST, queryset=queryset, prefix='scores')
        if meta_form.is_valid() and formset.is_valid():
            evaluation.evaluator = profile
            evaluation.date = meta_form.cleaned_data['date']
            evaluation.remarks = meta_form.cleaned_data['remarks']
            evaluation.save()
            formset.save()
            messages.success(request, 'Evaluation saved.')
            redirect_url = f"{reverse('evaluation_sheet', args=[batch.id])}?role={role}&review_name={quote(review_name)}"
            return redirect(redirect_url)
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        meta_form = EvaluationMetaForm(initial={
            'review_name': review_name,
            'date': evaluation.date,
            'remarks': evaluation.remarks,
        })
        formset = ScoreEntryFormSet(queryset=queryset, prefix='scores')

    rows = list(zip(students, formset.forms))

    return render(request, 'ledger/evaluation_sheet.html', {
        'batch': batch,
        'role': role,
        'role_label': ROLE_LABELS.get(role, role),
        'allowed_roles': [(r, ROLE_LABELS.get(r, r)) for r in allowed_roles],
        'review_name': review_name,
        'allowed_reviews': allowed_reviews,
        'meta_form': meta_form,
        'formset': formset,
        'rows': rows,
        'criteria': CRITERIA,
        'criteria_total': CRITERIA_TOTAL,
    })


def _accessible_batches(request):
    if request.user.is_staff:
        return Batch.objects.all()
    profile = _profile(request)
    if not profile:
        return Batch.objects.none()
    ids = [b.id for b in Batch.objects.all() if b.faculty_roles_for(profile)]
    return Batch.objects.filter(id__in=ids)


@login_required
def reports_home(request):
    batches = _accessible_batches(request).prefetch_related('students')
    return render(request, 'ledger/reports_home.html', {'batches': batches})


@login_required
def report_consolidated(request, batch_id):
    batch = get_object_or_404(_accessible_batches(request), pk=batch_id)
    review_name = request.GET.get('review_name', '')
    reviews_available = list(
        Evaluation.objects.filter(batch=batch).values_list('review_name', flat=True).distinct()
    )
    if not review_name and reviews_available:
        review_name = reviews_available[0]

    rows = []
    eval1 = Evaluation.objects.filter(batch=batch, review_name=review_name, evaluator_role='evaluator1').first()
    eval2 = Evaluation.objects.filter(batch=batch, review_name=review_name, evaluator_role='evaluator2').first()
    eval_guide = Evaluation.objects.filter(batch=batch, review_name=review_name, evaluator_role='guide').first()

    def total_for(evaluation, student):
        if not evaluation:
            return None
        entry = evaluation.scores.filter(student=student).first()
        return entry.total if entry else None

    for student in batch.students.all():
        t1, t2, tg = total_for(eval1, student), total_for(eval2, student), total_for(eval_guide, student)
        values = [v for v in (t1, t2, tg) if v is not None]
        avg = round(sum(values) / len(values), 2) if values else None
        rows.append({'student': student, 't1': t1, 't2': t2, 'tg': tg, 'avg': avg})

    settings_obj = CollegeSettings.load()
    return render(request, 'ledger/report_consolidated.html', {
        'batch': batch, 'review_name': review_name, 'reviews_available': reviews_available,
        'rows': rows, 'criteria_total': CRITERIA_TOTAL, 'settings': settings_obj,
        'eval1_name': eval1.evaluator.name if eval1 and eval1.evaluator else '—',
        'eval2_name': eval2.evaluator.name if eval2 and eval2.evaluator else '—',
    })


@login_required
def report_individual(request, batch_id, student_id):
    batch = get_object_or_404(_accessible_batches(request), pk=batch_id)
    student = get_object_or_404(Student, pk=student_id, batch=batch)
    review_names = list(
        Evaluation.objects.filter(batch=batch).values_list('review_name', flat=True).distinct()
    )
    review_blocks = []
    review_averages = []
    for review_name in review_names:
        role_rows = []
        totals = []
        for role in ['evaluator1', 'evaluator2', 'guide']:
            evaluation = Evaluation.objects.filter(batch=batch, review_name=review_name, evaluator_role=role).first()
            entry = evaluation.scores.filter(student=student).first() if evaluation else None
            if entry:
                totals.append(entry.total)
            role_rows.append({
                'role_label': ROLE_LABELS[role],
                'evaluator_name': evaluation.evaluator.name if evaluation and evaluation.evaluator else None,
                'entry': entry,
                'remarks': evaluation.remarks if evaluation else '',
            })
        if not totals:
            continue
        avg = round(sum(totals) / len(totals), 2)
        review_averages.append(avg)
        review_blocks.append({'review_name': review_name, 'role_rows': role_rows, 'avg': avg})

    overall_avg = round(sum(review_averages) / len(review_averages), 2) if review_averages else None
    settings_obj = CollegeSettings.load()
    return render(request, 'ledger/report_individual.html', {
        'batch': batch, 'student': student, 'review_blocks': review_blocks,
        'criteria': CRITERIA, 'criteria_total': CRITERIA_TOTAL,
        'overall_avg': overall_avg, 'settings': settings_obj,
    })
