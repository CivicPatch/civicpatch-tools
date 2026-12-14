from pydantic import BaseModel, ConfigDict


class PageLink(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    href: str


class RailEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    link: PageLink
    current: bool


class RenderedText(BaseModel):
    model_config = ConfigDict(frozen=True)

    body_html: str
    toc_html: str


class LawPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    breadcrumb: list[PageLink]
    meta: str
    source: PageLink | None
    contents: list[PageLink]
    parts: list[RailEntry]
    text: RenderedText | None
    previous: PageLink | None
    next: PageLink | None
