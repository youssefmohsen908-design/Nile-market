import json
import re
import uuid
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import override

from .formatting import format_money, format_usd
from .models import AIMessage, Order, Page
from .services import catalog

ARABIC = re.compile(r"[\u0600-\u06ff]")
WORD = re.compile(r"[\w\u0600-\u06ff-]+")
PRODUCT_TERMS = {
    "سماعة": "headphones",
    "سماعات": "headphones",
    "اذن": "earbuds",
    "الأذن": "earbuds",
    "ساعة": "smartwatch",
    "مكبر": "speaker",
    "سبيكر": "speaker",
    "دريفت": "drift",
    "ويف": "wave",
    "بيبل": "pebble",
    "بالس": "pulse",
    "headphone": "headphones",
    "earbud": "earbuds",
    "watch": "smartwatch",
    "speakers": "speaker",
}
STOP = set(
    "show me please look for find a an some the i want do you have recommendations recommend need buy looking "
    "ممكن انا أنا ابحث اريد أريد عايز اشتري وريني عايزة في عندكم هل يمكن سعر عن من ايه اللاسلكية wireless".split()
)
INTENTS = ("greet", "search", "shop", "track", "returns", "support", "unknown")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def hosted_intent(text):
    # A provider is only a bounded intent classifier. It has no product, order, ticket or policy access.
    # Skip any input that resembles private identifiers, links or contact details.
    if re.search(r"[@0-9]|https?://", text):
        return None
    payload = json.dumps(
        {
            "model": settings.AI_MODEL,
            "max_completion_tokens": 32,
            "messages": [
                {
                    "role": "system",
                    "content": "Classify a retail question. Return exactly one of: " + ", ".join(INTENTS),
                },
                {"role": "user", "content": text[:240]},
            ],
        }
    ).encode()
    req = Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        method="POST",
        headers={"Authorization": f"Bearer {settings.AI_API_KEY}", "Content-Type": "application/json"},
    )
    for _attempt in range(2):
        try:
            with build_opener(NoRedirect()).open(req, timeout=2) as response:
                data = json.loads(response.read(16385))
            answer = data["choices"][0]["message"]["content"].strip().lower()
            return answer if answer in INTENTS else None
        except (URLError, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            continue
    return None


def local_intent(text):
    intents = (
        ("track", r"\b(track|tracking|order|orders)\b|طلبي|طلبات|تتبع|الشحنة"),
        ("returns", r"\b(return|refund|exchange|policy|returns)\b|استرجاع|استرداد|ارجاع|إرجاع|استبدال|سياسة"),
        ("support", r"\b(support|ticket|contact|help center)\b|دعم|تذكرة|تواصل|خدمة العملاء"),
        ("greet", r"^(hello|hi|hey|السلام عليكم|اهلا|أهلا|مرحبا|مرحباً|صباح الخير)[! .،]*$"),
        ("shop", r"^(shop|browse|categories|departments|تسوق|الأقسام|الاقسام|المنتجات)[! .،]*$"),
    )
    return next((intent for intent, pattern in intents if re.search(pattern, text)), "search")


def product_matches(text):
    words = [word.lower()[:40] for word in WORD.findall(text)]
    tokens = [PRODUCT_TERMS.get(word, word) for word in words if word not in STOP][:8]
    if not tokens:
        return []
    results = list(catalog({"q": " ".join(tokens), "stock": "1"})[:4])
    if not results:
        for token in tokens:
            results = list(catalog({"q": token, "stock": "1"})[:4])
            if results:
                break
    return results


def answer(request, text, language=None):
    text = text.strip()[:400]
    language = language or ("ar" if ARABIC.search(text) else "en")
    intent = local_intent(text.lower())
    if settings.AI_PROVIDER == "openai" and intent == "search":
        intent = hosted_intent(text) or intent
    conversation = request.session.get("ai_conversation") or str(uuid.uuid4())
    request.session["ai_conversation"] = conversation
    links = []
    with override(language):
        if (
            settings.VIDEO_DEMO
            and language == "en"
            and re.search(r"who (are you|created|made|built)", text, re.I)
        ):
            reply = "I’m the AI assistant for Nile Market. I was created by Eng. Yousef Mohsen."
            intent = "identity"
        elif (
            settings.VIDEO_DEMO
            and language == "en"
            and re.search(r"(your services|what do you sell)", text, re.I)
        ):
            reply = "We sell electronics, clothing, shoes, accessories, and food. I can help you open a department and find a product."
            intent = "services"
        elif settings.VIDEO_DEMO and language == "en" and "iphone 18 pro max" in text.lower():
            reply = "Open the Electronics department from here to see the demo iPhone 18 Pro Max and its three color options."
            links.append({"title": "Open Electronics", "url": reverse("department", args=["electronics"])})
        elif intent == "greet":
            reply = _(
                "Welcome to Nile Market! I’m your intelligent shopping assistant. I can help you find products, track orders, understand store policies, and contact our support team."
            )
        elif intent == "track":
            if not request.user.is_authenticated or not request.user.email_verified:
                reply = _("Sign in to see your order history. I can’t show private order information here.")
                links.append({"title": _("Sign in"), "url": reverse("login")})
            else:
                order_id = re.search(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", text, re.I)
                order = (
                    Order.objects.filter(user=request.user, public_id=order_id.group()).first()
                    if order_id
                    else None
                )
                reply = (
                    _("Order status: %(status)s.") % {"status": order.get_status_display()}
                    if order
                    else _("Open your order history to check the status of your orders.")
                )
                links.append({"title": _("Your orders"), "url": reverse("orders")})
        elif intent == "returns":
            page = Page.objects.filter(slug="returns", published=True).first()
            reply = (
                _("Read the store’s current returns policy to check eligibility.")
                if page
                else _(
                    "I don’t have a published returns policy to quote. Contact support before returning an item."
                )
            )
            links.append(
                {
                    "title": page.name if page else _("Help center"),
                    "url": reverse("policy", args=["returns"]) if page else reverse("help"),
                }
            )
        elif intent == "support":
            reply = _("Open the support form to start a ticket. I haven’t created one yet.")
            links.append({"title": _("Open support form"), "url": reverse("tickets")})
        elif intent == "shop":
            reply = _("Open the catalog to browse the current products.")
            links.append({"title": _("Shop"), "url": reverse("listing")})
        elif intent == "search" and (products := product_matches(text)):
            reply = _("These in-stock products match your search:")
            for product in products:
                links.append(
                    {
                        "title": f"{product.name} · {format_usd(product.price) if product.currency == 'USD' else format_money(product.price, two_decimal=True)}",
                        "url": reverse("product", args=[product.slug]),
                    }
                )
        else:
            reply = _("I couldn’t find an answer in the catalog. Try a product name or contact support.")
            links.append({"title": _("Help center"), "url": reverse("help")})
    AIMessage.objects.create(conversation=conversation, language=language, intent=intent)
    return {"reply": reply, "language": language, "links": links}
