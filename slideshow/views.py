import hmac
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import identity, playback, retention
from .forms import RegisterForm, ReturningForm
from .images import ImageRejected, process_upload
from .models import Photo


# ---------------------------------------------------------------- helpers
def _client_ip(request):
    return request.META.get("REMOTE_ADDR", "unknown")


def _set_token_cookie(response, token):
    response.set_cookie(
        identity.COOKIE_NAME,
        token,
        max_age=identity.COOKIE_MAX_AGE,
        httponly=True,
        samesite="Lax",
        secure=settings.SECURE_COOKIES,
    )


def visitor_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        visitor = identity.identify(request.COOKIES.get(identity.COOKIE_NAME))
        if visitor is None:
            return redirect("home")
        request.visitor = visitor
        return view(request, *args, **kwargs)

    return wrapper


def _is_display(request) -> bool:
    return bool(request.session.get("is_display"))


# ---------------------------------------------------------------- visitor flow
def home(request):
    if identity.identify(request.COOKIES.get(identity.COOKIE_NAME)):
        return redirect("upload")
    return render(request, "slideshow/home.html")


def register(request):
    if identity.identify(request.COOKIES.get(identity.COOKIE_NAME)):
        return redirect("upload")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        visitor, token, code = identity.create_visitor(form.cleaned_data["name"])
        request.session["recovery_code"] = code  # shown once on the next page
        response = redirect("welcome")
        _set_token_cookie(response, token)
        return response
    return render(request, "slideshow/register.html", {"form": form}, status=400 if form.errors else 200)


@visitor_required
def welcome(request):
    code = request.session.pop("recovery_code", None)
    if not code:
        return redirect("upload")
    return render(request, "slideshow/welcome.html", {"code": code})


def returning(request):
    form = ReturningForm(request.POST or None)
    if request.method == "POST":
        if identity.rate_limited(
            f"recover:{_client_ip(request)}", settings.RECOVERY_ATTEMPTS_PER_15_MIN, 15 * 60
        ):
            form.add_error(None, "Too many attempts. Please wait a few minutes and try again.")
            return render(request, "slideshow/returning.html", {"form": form}, status=429)
        if form.is_valid():
            result = identity.recover(form.cleaned_data["name"], form.cleaned_data["code"])
            if result:
                _visitor, token = result
                response = redirect("upload")
                _set_token_cookie(response, token)
                return response
            form.add_error(None, "That name and code don't match. Check both and try again.")
    return render(request, "slideshow/returning.html", {"form": form}, status=400 if form.errors else 200)


@visitor_required
def upload(request):
    visitor = request.visitor
    ctx = {"visitor": visitor, "photo_count": visitor.photos.count()}
    if request.method != "POST":
        return render(request, "slideshow/upload.html", ctx)

    errors = []
    files = request.FILES.getlist("photos")
    if request.POST.get("confirm") != "on":
        errors.append("Please confirm that you have permission to share these photos.")
    elif not files:
        errors.append("Choose at least one photo.")
    elif len(files) > settings.MAX_FILES_PER_REQUEST:
        errors.append(f"Choose at most {settings.MAX_FILES_PER_REQUEST} photos at a time.")
    else:
        since = timezone.now() - timedelta(hours=1)
        recent = Photo.objects.filter(visitor=visitor, created_at__gt=since).count()
        if recent + len(files) > settings.UPLOADS_PER_HOUR:
            errors.append(f"Upload limit reached ({settings.UPLOADS_PER_HOUR} photos per hour). Try again later.")

    accepted = 0
    if not errors:
        for f in files:
            label = (f.name or "file")[:60]
            try:
                playback.add_photo(visitor, process_upload(f))
                accepted += 1
            except ImageRejected as exc:
                errors.append(f"“{label}” {exc}.")
            except playback.DuplicatePhoto:
                errors.append(f"“{label}” was already uploaded.")

    if accepted:
        if settings.MODERATION_REQUIRED:
            messages.success(request, f"{accepted} photo(s) received. They'll appear once approved.")
        else:
            messages.success(request, f"{accepted} photo(s) added. Look at the screen!")
    for e in errors:
        messages.error(request, e)
    if accepted:
        # Straight into the visitor's own slide show, newest uploads first.
        return redirect(f"{reverse('my_slideshow')}?new={accepted}")
    return render(request, "slideshow/upload.html", ctx, status=400)


@visitor_required
def me(request):
    photos = request.visitor.photos.order_by("-created_at")
    return render(request, "slideshow/me.html", {"visitor": request.visitor, "photos": photos})


MAX_SLIDES = 60  # keeps the page light even for a visitor with a long history


@visitor_required
def my_slideshow(request):
    """The visitor's own slide show: their photos, one by one, with animated transitions.

    ``?new=N`` marks the N most recent photos as "just added": they play first, in the
    order they were uploaded, followed by the older photos (newest first).
    """
    photos = list(request.visitor.photos.order_by("created_at", "id"))
    try:
        fresh_count = int(request.GET.get("new", "0"))
    except ValueError:
        fresh_count = 0
    fresh_count = max(0, min(fresh_count, len(photos)))
    split = len(photos) - fresh_count
    fresh, older = photos[split:], photos[:split][::-1]
    for p in fresh:
        p.is_new = True
    slides = (fresh + older)[:MAX_SLIDES]
    return render(
        request,
        "slideshow/myshow.html",
        {"visitor": request.visitor, "photos": slides, "total": len(slides), "seconds": settings.MY_SLIDE_SECONDS},
    )


@require_POST
@visitor_required
def delete_photo(request, pk):
    photo = get_object_or_404(Photo, pk=pk, visitor=request.visitor)
    photo.delete()
    messages.success(request, "Photo deleted. It will not be shown again.")
    return redirect("me")


@require_POST
@visitor_required
def delete_me(request):
    retention.delete_visitor(request.visitor)
    response = redirect("home")
    response.delete_cookie(identity.COOKIE_NAME)
    messages.success(request, "Your name and all your photos have been deleted.")
    return response


@require_POST
def signout(request):
    response = redirect("home")
    response.delete_cookie(identity.COOKIE_NAME)
    return response


@require_POST
@visitor_required
def new_code(request):
    request.session["recovery_code"] = identity.new_recovery_code(request.visitor)
    return redirect("welcome")


def privacy(request):
    return render(request, "slideshow/privacy.html")


# ---------------------------------------------------------------- photos
def _is_owner(request, photo):
    token = request.COOKIES.get(identity.COOKIE_NAME)
    return bool(token) and photo.visitor.token_hash == identity.hash_secret(token)


@require_GET
def photo_image(request, pk):
    """Access-checked image delivery: the TV (display session) or the photo's owner."""
    photo = Photo.objects.filter(pk=pk).select_related("visitor").first()
    if photo is None:
        raise Http404
    owner = _is_owner(request, photo)
    if not (_is_display(request) or owner):
        raise Http404  # 404, not 403: don't reveal that the id exists
    if photo.status != Photo.Status.APPROVED and not owner:
        raise Http404
    response = FileResponse(photo.image.open("rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# ---------------------------------------------------------------- display (TV)
def display(request):
    key = request.GET.get("key")
    if key is not None:
        if settings.DISPLAY_KEY and hmac.compare_digest(key.encode(), settings.DISPLAY_KEY.encode()):
            request.session["is_display"] = True
            request.session.set_expiry(60 * 60 * 24 * 30)
            return redirect("display")  # drop the key from the address bar
        return HttpResponseForbidden("Wrong display key.")
    if not _is_display(request):
        return HttpResponseForbidden("Open this page once with ?key=<DISPLAY_KEY>.")
    join_url = (settings.PUBLIC_BASE_URL + reverse("home")) if settings.PUBLIC_BASE_URL else request.build_absolute_uri(reverse("home"))
    return render(request, "slideshow/display.html", {"join_url": join_url})


@require_GET
def display_next(request):
    if not _is_display(request):
        return JsonResponse({"error": "forbidden"}, status=403)
    claimed = playback.claim_next()
    if claimed is None:
        data = {"empty": True, "retry_after": 3}
    else:
        photo, kind = claimed
        caption = {
            "new": f"{photo.visitor.name} just added this",
            "replay": f"{photo.visitor.name}, from an earlier visit",
            "gallery": f"Added by {photo.visitor.name}",
        }[kind]
        data = {
            "empty": False,
            "kind": kind,
            "url": reverse("photo_image", args=[photo.pk]),
            "caption": caption,
            "duration": settings.SLIDE_SECONDS,
        }
    response = JsonResponse(data)
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def display_status(request):
    if not _is_display(request):
        return JsonResponse({"error": "forbidden"}, status=403)
    response = JsonResponse({"pending": playback.pending_count()})
    response["Cache-Control"] = "no-store"
    return response
