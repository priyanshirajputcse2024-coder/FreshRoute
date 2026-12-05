import json
from unittest.mock import Mock, patch

from django.test import TestCase
from django.urls import reverse


class ChatbotEndpointTests(TestCase):
    def test_chatbot_returns_answer(self):
        with patch("ai_engine.views.ask_freshroute_ai", return_value="Go to Inventory.") as ask:
            response = self.client.post(
                reverse("chatbot"),
                data=json.dumps({"question": "How do I view products?"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"answer": "Go to Inventory."})
        ask.assert_called_once_with("How do I view products?")

    def test_chatbot_rejects_empty_or_oversized_questions(self):
        for question in (" ", "x" * 1001):
            with self.subTest(question_length=len(question)):
                response = self.client.post(
                    reverse("chatbot"),
                    data=json.dumps({"question": question}),
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 400)

    def test_chatbot_reports_missing_configuration(self):
        from ai_engine.services.chatbot import ChatbotNotConfigured

        with patch("ai_engine.views.ask_freshroute_ai", side_effect=ChatbotNotConfigured):
            response = self.client.post(
                reverse("chatbot"),
                data=json.dumps({"question": "How does FreshRoute work?"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 503)

    def test_chatbot_reports_rejected_api_key(self):
        from openai import AuthenticationError

        provider_request = Mock(headers={}, next_request=None)
        provider_response = Mock(
            history=[],
            request=provider_request,
            status_code=401,
            headers={},
        )
        with patch(
            "ai_engine.views.ask_freshroute_ai",
            side_effect=AuthenticationError(
                message="Invalid API key",
                response=provider_response,
                body=None,
            ),
        ):
            response = self.client.post(
                reverse("chatbot"),
                data=json.dumps({"question": "Hi"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("OPENAI_API_KEY", response.json()["error"])
