from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q, Sum
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from .models import AppraisalFile, VehicleValuation, Tag
from .forms import AppraisalForm, ValuationForm

# Longest search text accepted. Real claim numbers and vehicle names are far shorter;
# without a cap, a 50,000-character search crashed the database query with a 500 error.
MAX_SEARCH_LENGTH = 100

# Rows per page on the classic list, tag and search pages. With 50,000 files the
# unpaginated list built a 9.3 MB page in 1.4 seconds; paging keeps every page small.
PAGE_SIZE = 20

def paginate(request, queryset):
    """One page of a queryset; the database only fetches PAGE_SIZE rows (LIMIT/OFFSET).
    get_page() turns a missing or bad ?page= into page 1 and a too-big one into the last page."""
    return Paginator(queryset, PAGE_SIZE).get_page(request.GET.get('page'))

def home(request):
    # A short overview so a first-time visitor sees what is in the app
    return render(request, 'appraising/home.html', {
        'open_count': AppraisalFile.objects.filter(status='Open').count(),
        'active_count': AppraisalFile.objects.exclude(status='Closed').count(),
        'valuation_count': VehicleValuation.objects.count(),
        'newest': AppraisalFile.objects.order_by('-date_assigned', '-id')[:5],
    })

def list_appraisals(request):
    # REQUIRED QUERY: Not just .all(). This filters out closed files and orders by date.
    # Returns a QuerySet of active files, newest first.
    active_appraisals = AppraisalFile.objects.exclude(status='Closed').order_by('-date_assigned', '-id')
    page = paginate(request, active_appraisals)

    recently_viewed_ids = request.session.get('recently_viewed', [])
    recently_viewed = AppraisalFile.objects.filter(id__in=recently_viewed_ids)

    return render(request, 'appraising/list.html', {
        'appraisals': page,
        'page_obj': page,
        'recently_viewed': recently_viewed,
        'active_count': page.paginator.count,   # Paginator runs .count() on the queryset
    })

def detail(request, id):
    # REQUIRED 404 HANDLING: Will throw a 404 page if the ID doesn't exist in the DB
    appraisal = get_object_or_404(AppraisalFile, id=id)

    # Session state: Update recently viewed list with the database ID
    recently_viewed = request.session.get('recently_viewed', [])
    if id not in recently_viewed:
        recently_viewed.insert(0, id)
        request.session['recently_viewed'] = recently_viewed[:5]

    return render(request, 'appraising/detail.html', detail_context(appraisal))

def detail_context(appraisal, valuation_form=None):
    """Everything detail.html needs; shared by the detail page and the add-valuation form."""
    return {
        'appraisal': appraisal,
        'valuation_count': appraisal.valuations.count(),
        'valuation_form': valuation_form or ValuationForm(),
    }

@login_required
def edit_appraisal(request, id):
    """Edit an existing file with the same form (and validation) as Add."""
    appraisal = get_object_or_404(AppraisalFile, id=id)
    if request.method == 'POST':
        form = AppraisalForm(request.POST, instance=appraisal)
        if form.is_valid():
            form.save()
            messages.success(request, f"Saved changes to {appraisal.claim_number}.")
            return redirect(reverse('detail', args=[appraisal.id]))
    else:
        form = AppraisalForm(instance=appraisal)
    return render(request, 'appraising/edit.html', {'form': form, 'appraisal': appraisal})

@login_required
def delete_appraisal(request, id):
    """GET shows a confirmation page (with how many valuations go with it); only a POST deletes."""
    appraisal = get_object_or_404(AppraisalFile, id=id)
    if request.method == 'POST':
        claim = appraisal.claim_number
        appraisal.delete()   # its valuations are deleted too (on_delete=CASCADE)
        messages.success(request, f"Deleted {claim} and its valuations.")
        return redirect(reverse('list'))
    return render(request, 'appraising/confirm_delete.html', {
        'appraisal': appraisal,
        'valuation_count': appraisal.valuations.count(),
    })

@login_required
def add_valuation(request, id):
    """Add a valuation to a file from its detail page."""
    appraisal = get_object_or_404(AppraisalFile, id=id)
    if request.method != 'POST':
        return redirect(reverse('detail', args=[id]))
    form = ValuationForm(request.POST)
    if form.is_valid():
        valuation = form.save(commit=False)
        valuation.appraisal_file = appraisal
        valuation.save()
        messages.success(request, f"Added a ${valuation.market_value:,} valuation.")
        return redirect(reverse('detail', args=[id]) + '#valuations')
    # Show the detail page again with the errors next to the fields
    return render(request, 'appraising/detail.html', detail_context(appraisal, form), status=400)

@login_required
def add_appraisal(request):
    if request.method == 'POST':
        form = AppraisalForm(request.POST)
        if form.is_valid():
            # Writes the new row, and its tag links, to the database
            new_file = form.save()
            messages.success(request, f"Added {new_file.claim_number}.")
            return redirect(reverse('list'))
    else:
        form = AppraisalForm()

    return render(request, 'appraising/add.html', {'form': form})

# REQUIRED CUSTOM ACTION: Mark an appraisal as closed
@login_required
def close_appraisal(request, id):
    # Only a logged-in user can close a file, and only with a POST
    if request.method == 'POST':
        appraisal = get_object_or_404(AppraisalFile, id=id)
        appraisal.status = 'Closed'
        appraisal.save()
        messages.success(request, f"Closed {appraisal.claim_number}.")
    return redirect(reverse('detail', args=[id]))

def stats(request):
    total_open = AppraisalFile.objects.filter(status='Open').count()
    total_dv = VehicleValuation.objects.aggregate(total=Sum('diminished_value'))['total'] or 0
    return render(request, 'appraising/stats.html', {'total_open': total_open, 'total': total_dv})

def search(request):
    """Search box (__icontains) plus a "top five by market value" list."""
    q = request.GET.get('q', '').strip()
    results = AppraisalFile.objects.none()
    error = ''
    if len(q) > MAX_SEARCH_LENGTH:
        error = f"Search text can be at most {MAX_SEARCH_LENGTH} characters."
        q = q[:MAX_SEARCH_LENGTH]
    elif q:
        # Case-insensitive match on the vehicle description OR the claim number
        results = (AppraisalFile.objects.filter(vehicle_desc__icontains=q)
                   | AppraisalFile.objects.filter(claim_number__icontains=q)).distinct().order_by('claim_number')

    # Top five valuations, highest market value first
    top_five = VehicleValuation.objects.select_related('appraisal_file').order_by('-market_value')[:5]

    page = paginate(request, results)
    return render(request, 'appraising/search.html', {
        'q': q,
        'error': error,
        'results': page,
        'page_obj': page,
        'result_count': page.paginator.count,
        'top_five': top_five,
    })

def tag_list(request):
    # Each tag with how many files use it, most used first
    tags = Tag.objects.annotate(file_count=Count('appraisal_files')).order_by('-file_count', 'name')
    return render(request, 'appraising/tag_list.html', {'tags': tags})

def tag_detail(request, id):
    tag = get_object_or_404(Tag, id=id)
    # Files reached through the related_name 'appraisal_files', one page at a time
    page = paginate(request, tag.appraisal_files.order_by('-date_assigned', '-id'))
    return render(request, 'appraising/tag_detail.html', {
        'tag': tag,
        'files': page,
        'page_obj': page,
        'file_count': page.paginator.count,
    })


def lookup(request):
    """Live Lookup page. The results are filled in by lookup.js calling api_appraisals."""
    return render(request, 'appraising/lookup.html', {
        'status_choices': AppraisalFile._meta.get_field('status').choices,
    })

def serialize_file(f):
    """Turn one AppraisalFile into a plain dictionary JsonResponse can send.
    Expects valuation_count and top_market_value to be annotated on the row."""
    return {
        'id': f.id,
        'claim_number': f.claim_number,
        'vehicle': f.vehicle_desc,
        'status': f.status,
        'is_priority': f.is_priority,
        'date_assigned': f.date_assigned.isoformat(),
        'tags': [tag.name for tag in f.tags.all()],
        'valuation_count': f.valuation_count,
        'top_market_value': f.top_market_value,
        'detail_url': reverse('detail', args=[f.id]),
        'spa_url': reverse('spa_detail', args=[f.id]),
    }

def annotated_files():
    """All appraisal files with their valuation count and top market value attached."""
    return (AppraisalFile.objects
            .annotate(valuation_count=Count('valuations'), top_market_value=Max('valuations__market_value'))
            .prefetch_related('tags'))

def api_appraisals(request):
    """
    JSON endpoint: /api/appraisals/

    GET returns one page of appraisal files. Query parameters (all optional):
      q       - text matched against claim number or vehicle description (__icontains)
      status  - one of Open, Pending, Settled, Closed (exact match)
      limit   - rows per page, 1 to 50 (default 20)
      page    - which page, starting at 1 (default 1)

    POST creates a new file from form data (used by the Files section's create view).

    Always answers with JSON, including when nothing matches (count 0, results []).
    """
    if request.method == 'POST':
        return api_create_appraisal(request)

    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    if len(q) > MAX_SEARCH_LENGTH:
        return JsonResponse({'error': f'q can be at most {MAX_SEARCH_LENGTH} characters'}, status=400)
    valid_statuses = [value for value, _ in AppraisalFile._meta.get_field('status').choices]

    # Bad parameters get a JSON error with status 400, not an HTML error page
    if status and status not in valid_statuses:
        return JsonResponse({'error': f"status must be one of: {', '.join(valid_statuses)}"}, status=400)
    try:
        limit = int(request.GET.get('limit', 20))
        page = int(request.GET.get('page', 1))
    except ValueError:
        return JsonResponse({'error': 'limit and page must be whole numbers'}, status=400)
    limit = max(1, min(limit, 50))
    page = max(1, page)

    files = annotated_files()
    if q:
        files = files.filter(Q(claim_number__icontains=q) | Q(vehicle_desc__icontains=q))
    if status:
        files = files.filter(status=status)

    # Pagination happens here in the database query, not in the browser:
    # count the matches, then slice out only this page's rows (LIMIT/OFFSET in SQL).
    total = files.count()
    num_pages = max(1, (total + limit - 1) // limit)
    if page > num_pages:
        return JsonResponse({'error': f'page {page} does not exist; there are {num_pages}'}, status=404)
    start = (page - 1) * limit
    rows = files.order_by('-date_assigned', '-id')[start:start + limit]

    results = [serialize_file(f) for f in rows]

    return JsonResponse({
        'query': {'q': q, 'status': status, 'limit': limit, 'page': page},
        'count': len(results),
        'total': total,
        'page': page,
        'num_pages': num_pages,
        'has_previous': page > 1,
        'has_next': page < num_pages,
        'results': results,
    })

def api_create_appraisal(request):
    """POST /api/appraisals/ - validate with the same AppraisalForm as the classic Add page.
    201 with the new file on success, 400 with field errors otherwise,
    401 if nobody is logged in (creating files is not open to strangers)."""
    if not request.user.is_authenticated:
        return JsonResponse({'errors': {'__all__': ['Log in to add appraisal files.']}}, status=401)
    form = AppraisalForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'errors': {field: [e['message'] for e in errs]
                                        for field, errs in form.errors.get_json_data().items()}}, status=400)
    new_file = form.save()
    return JsonResponse(serialize_file(annotated_files().get(id=new_file.id)), status=201)

def api_appraisal_detail(request, id):
    """GET /api/appraisals/<id>/ - one file with its valuations. Missing ids get a 404."""
    appraisal = get_object_or_404(annotated_files(), id=id)
    data = serialize_file(appraisal)
    data['valuations'] = [
        {
            'market_value': v.market_value,
            'diminished_value': v.diminished_value,
            'notes': v.negotiation_notes,
        }
        for v in appraisal.valuations.order_by('id')
    ]
    return JsonResponse(data)

def files_app(request, id=None):
    """
    The single-page Files section. /files/, /files/new/ and /files/<id>/ all return
    this same shell; spa.js reads the URL and shows the matching view.
    A missing id still gets a real 404 here, so a bad link is not a 200 page.
    """
    if id is not None:
        get_object_or_404(AppraisalFile, id=id)
    return render(request, 'appraising/files_app.html', {'form': AppraisalForm()})

def api_close_appraisal(request, id):
    """POST /api/appraisals/<id>/close/ - used by the Files section's "Mark File Closed" button.
    401 if not logged in, 405 for anything but POST; returns the updated file."""
    if request.method != 'POST':
        return JsonResponse({'error': 'POST only'}, status=405)
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Log in to close files.'}, status=401)
    appraisal = get_object_or_404(AppraisalFile, id=id)
    appraisal.status = 'Closed'
    appraisal.save()
    return JsonResponse(serialize_file(annotated_files().get(id=id)))
