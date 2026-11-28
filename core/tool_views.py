import logging

from django.core.cache import cache
from django.core.exceptions import RequestDataTooBig, TooManyFilesSent
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_GET, require_http_methods

from core.network import client_ip
from core.tool_forms import DocumentToolForm, MAX_UPLOAD_BYTES
from core.tool_processing import ToolError, process_document
from core.tools import TOOLS, TOOLS_BY_SLUG, TOOL_CATEGORIES

logger = logging.getLogger(__name__)


@require_GET
def tool_list(request):
    return render(request, "core/tools/list.html", {"tools": TOOLS, "categories": TOOL_CATEGORIES})


@require_http_methods(["GET", "POST"])
def tool_detail(request, slug):
    tool = TOOLS_BY_SLUG.get(slug)
    if not tool:
        raise Http404("Tool not found.")
    form = None
    status = 200
    ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if tool["kind"] == "server":
        if request.method == "POST":
            key = f"public-tools:{client_ip(request) or 'unknown'}"
            cache.add(key, 0, 600)
            try:
                limited = cache.incr(key) > 30
            except ValueError:
                cache.set(key, 1, 600)
                limited = False
            try:
                oversized = int(request.META.get("CONTENT_LENGTH") or 0) > MAX_UPLOAD_BYTES + 1024 * 1024
            except ValueError:
                oversized = True
            if limited or oversized:
                error = "You have processed several files. Please try again in 10 minutes." if limited else "Your files must total 20 MB or less."
                return JsonResponse({"error": error}, status=429 if limited else 413)
            try:
                form = DocumentToolForm(request.POST, request.FILES, tool=tool)
                if form.is_valid():
                    try:
                        content, filename, mime = process_document(slug, form.cleaned_data)
                    except ToolError as error:
                        form.add_error(None, str(error))
                    except Exception:
                        # Malformed binary files can fail in several parser-specific ways.
                        # Never log file contents or expose parser internals to visitors.
                        logger.warning("Public document tool could not process input (%s).", slug)
                        form.add_error(None, "This file could not be processed. It may be damaged or unsupported. Try another file.")
                    else:
                        response = HttpResponse(content, content_type=mime)
                        response["Content-Disposition"] = content_disposition_header(True, filename)
                        response["Cache-Control"] = "private, no-store"
                        return response
            except (RequestDataTooBig, TooManyFilesSent):
                return JsonResponse({"error": "Choose up to 10 files totaling 20 MB or less."}, status=413)
            status = 400
            if ajax:
                return JsonResponse({"errors": form.errors.get_json_data()}, status=status)
        else:
            form = DocumentToolForm(tool=tool)
    elif request.method == "POST":
        return JsonResponse({"error": "This tool runs in your browser. Enable JavaScript to use it."}, status=405)
    response = render(request, "core/tools/detail.html", {
        "tool": tool, "form": form, "tool_count": len(TOOLS),
        "related_tools": [item for item in TOOLS if item["slug"] != slug and item["category"] == tool["category"]][:3],
    }, status=status)
    response["Cache-Control"] = "private, no-store"
    return response
