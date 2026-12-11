"""Publishing inputs use plain text; HTML is stripped and never rendered as markup."""
from html.parser import HTMLParser
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

ContentKind = Literal["homepage", "about", "features", "how-it-works", "download", "faq", "contact", "privacy", "terms", "announcement"]
ReleaseStatus = Literal["draft", "validated", "published", "archived"]


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "iframe", "object"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "iframe", "object"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain(value):
    parser = PlainText()
    parser.feed(value)
    # Also remove decoded markup delimiters. Consumers must use textContent.
    result = "".join(parser.parts).replace("<", "").replace(">", "").strip()
    if not result:
        raise ValueError("Text is required after HTML sanitization.")
    return result


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ReleaseInput(Input):
    version_name: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
    version_code: int = Field(ge=1, le=2100000000)
    package_name: str = Field(max_length=160, pattern=r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")
    release_notes: str = Field(min_length=1, max_length=20000)

    _notes = field_validator("release_notes")(plain)


class Expected(Input):
    expected_revision: int = Field(ge=1)


class ReleaseAction(Expected):
    action: Literal["validate", "publish", "archive", "recommend"]
    confirmation: bool = False


class ContentInput(Input):
    slug: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    kind: ContentKind
    locale: Literal["en", "kn", "hi"] = "en"
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=50000)

    _text = field_validator("title", "body")(plain)


class ContentEdit(Expected):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=50000)

    _text = field_validator("title", "body")(plain)


class ContentAction(Expected):
    action: Literal["publish", "unpublish", "rollback"]
    version: int | None = Field(None, ge=1)
    confirmation: bool = False
    review_reference: str | None = Field(None, min_length=10, max_length=500)

    @field_validator("review_reference")
    @classmethod
    def sanitize_reference(cls, value):
        return plain(value) if value else value
