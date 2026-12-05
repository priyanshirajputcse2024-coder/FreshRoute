import json
import logging

from django.http import JsonResponse
from django.views.decorators.http import require_POST
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    NotFoundError,
    OpenAIError,
    PermissionDeniedError,
    RateLimitError,
)

from .services.chatbot import ChatbotNotConfigured, ask_freshroute_ai


logger = logging.getLogger(__name__)


@require_POST
def chatbot(request):
    if request.content_type != "application/json":
        return JsonResponse({"error": "Send your question as JSON."}, status=415)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "The request body must be valid JSON."}, status=400)

    question = payload.get("question") if isinstance(payload, dict) else None
    if not isinstance(question, str) or not question.strip():
        return JsonResponse({"error": "Enter a question to continue."}, status=400)
    if len(question) > 1000:
        return JsonResponse({"error": "Please keep your question under 1,000 characters."}, status=400)

    try:
        answer = ask_freshroute_ai(question.strip())
    except ChatbotNotConfigured:
        return JsonResponse(
            {"error": "Chatbot setup is incomplete. Set a valid OPENAI_API_KEY on the server."},
            status=503,
        )
    except AuthenticationError as error:
        logger.error(
            "FreshRoute chatbot authentication failed (status=%s, request_id=%s).",
            error.status_code,
            error.request_id,
        )
        return JsonResponse(
            {"error": "The OpenAI API key was rejected. Check OPENAI_API_KEY in the server environment."},
            status=503,
        )
    except (PermissionDeniedError, NotFoundError) as error:
        logger.error(
            "FreshRoute chatbot model access failed (status=%s, request_id=%s).",
            error.status_code,
            error.request_id,
        )
        return JsonResponse(
            {"error": "The configured OpenAI model is unavailable to this API key. Check OPENAI_MODEL and model access."},
            status=503,
        )
    except RateLimitError as error:
        logger.error(
            "FreshRoute chatbot API quota or rate limit reached (status=%s, request_id=%s).",
            error.status_code,
            error.request_id,
        )
        return JsonResponse(
            {"error": "The OpenAI account has reached a request or usage limit. Check its billing and rate limits."},
            status=503,
        )
    except (APIConnectionError, APITimeoutError) as error:
        logger.error(
            "FreshRoute chatbot could not connect to OpenAI (%s).",
            type(error).__name__,
        )
        return JsonResponse(
            {"error": "Could not connect to OpenAI. Check server internet access and try again."},
            status=502,
        )
    except OpenAIError as error:
        logger.error(
            "FreshRoute chatbot provider error (%s, status=%s, request_id=%s).",
            type(error).__name__,
            getattr(error, "status_code", None),
            getattr(error, "request_id", None),
        )
        return JsonResponse(
            {"error": "OpenAI could not answer this request. Check server logs for the provider error and retry."},
            status=502,
        )

    return JsonResponse({"answer": answer})
