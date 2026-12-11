# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Universität Osnabrück (virtUOS)

"""The one HTML allowlist for rich content.

The server is the security boundary: whatever a rich-text editor (or any
client) produces is filtered through this allowlist before it is stored or
rendered server-side. The allowlist mirrors the formatting a basic editor
offers: bold, italic, lists, links, headings (h2/h3) and images. Links may
point anywhere (rel="noopener" is forced); images must come from the app's
own /media/ storage.

``clean_html`` accepts extra tags and attributes per call: that is the
extension point for tools whose editor offers more formats than this shared
subset. Extras can only be picked from a positive list (``SAFE_EXTRA_TAGS``,
``SAFE_EXTRA_ATTRIBUTES``, ``data-*``); that list and the URL rules stay with
this package.
"""
import posixpath
import re
from collections.abc import Mapping
from urllib.parse import unquote

import nh3

ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "ul", "ol", "li", "a", "h2", "h3", "img",
}
ALLOWED_ATTRIBUTES = {"a": {"href"}, "img": {"src", "alt"}}
# External links are allowed; images are pinned to /media/ by _attribute_filter.
ALLOWED_URL_SCHEMES = {"http", "https", "mailto"}


_CONTROL_CHARS = frozenset(chr(c) for c in range(0x20)) | {"\x7f"}  # C0 + DEL


def _has_control_chars(value):
    return any(c in _CONTROL_CHARS for c in value)


def clean_media_url(url):
    """Accept only the app's own media storage: a relative ``/media/…`` path
    whose decoded, normalised form stays inside ``/media/`` — anything else
    becomes "". Percent-encoded dot segments (``%2e%2e``), double encoding
    and backslashes are rejected (basicbar#6), as are C0/DEL control
    characters (e.g. a raw or ``%09``-encoded tab — browsers strip these
    anywhere in a URL before resolving it, so ``normpath`` must never see
    them), a ``?``/``#`` query or fragment (raw or encoded — a trailing
    ``..`` hidden after one is still resolved by the browser; query strings
    on media URLs aren't supported), and anything over 300 characters
    (truncating *after* validation could cut a long, validated path back
    down to a traversal)."""
    url = url or ""
    if len(url) > 300:
        return ""
    if (
        not url.startswith("/media/")
        or url.startswith("//")
        or "\\" in url
        or "?" in url
        or "#" in url
        or _has_control_chars(url)
    ):
        return ""
    decoded = unquote(url)
    if (
        "\\" in decoded
        or "%" in decoded
        or "?" in decoded
        or "#" in decoded
        or _has_control_chars(decoded)
    ):
        return ""
    normalised = posixpath.normpath(decoded)
    if normalised != "/media" and not normalised.startswith("/media/"):
        return ""
    return url


def _attribute_filter(tag, attr, value):
    # Images must be local /media/ URLs; drop any other src (leaves a bare
    # <img>, which the editor never produces). All other attributes pass
    # through the tag/attribute allowlist unchanged.
    if tag == "img" and attr == "src":
        return clean_media_url(value) or None
    return value


# Positive list of what a tool may enable on top of the shared subset: inert
# formatting tags and a few inert attributes. Everything else (active content,
# raw-text tags, event handlers, ``style``, ``class``, ``id``, URL-carrying or
# nh3-reserved attributes such as ``rel``) is rejected by name.
SAFE_EXTRA_TAGS = frozenset({
    "u", "s", "del", "ins", "sub", "sup", "mark", "small", "abbr", "code", "pre",
    "blockquote", "hr", "h4", "h5", "h6", "span", "div", "table", "thead",
    "tbody", "tfoot", "tr", "th", "td", "caption", "colgroup", "col", "dl",
    "dt", "dd", "figure", "figcaption",
})
SAFE_EXTRA_ATTRIBUTES = frozenset({
    "colspan", "rowspan", "scope", "start", "reversed", "lang", "dir", "title",
})
_DATA_ATTRIBUTE = re.compile(r"data-[a-z0-9-]+")


def _names(value, what):
    """Return lower-cased names from a collection; ``str``/``bytes`` are a
    ``TypeError`` (they would be iterated character by character)."""
    if isinstance(value, (str, bytes)):
        raise TypeError(f"{what} must be a collection of names, not {type(value).__name__}")
    return {str(v).lower() for v in value}


def _normalise_extras(extra_tags, extra_attributes):
    """Lower-case and validate the extras against the positive lists; raise
    ``ValueError`` on a name outside them, ``TypeError`` on a wrong type.
    Returns ``(tags, attributes)`` as a set / dict of sets."""
    tags = _names(extra_tags or (), "extra_tags")
    for tag in sorted(tags - SAFE_EXTRA_TAGS):
        raise ValueError(f"Tag not allowed as an extra: {tag!r}")
    if extra_attributes is None:
        extra_attributes = {}
    elif not isinstance(extra_attributes, Mapping):
        raise TypeError("extra_attributes must be a mapping of tag to attribute names")
    attributes = {}
    for tag, attrs in extra_attributes.items():
        tag = str(tag).lower()
        names = _names(attrs, "extra_attributes values")
        for name in sorted(names):
            if name not in SAFE_EXTRA_ATTRIBUTES and not _DATA_ATTRIBUTE.fullmatch(name):
                raise ValueError(f"Attribute not allowed as an extra: {name!r}")
        if tag not in ALLOWED_TAGS and tag not in SAFE_EXTRA_TAGS:
            raise ValueError(f"Tag not allowed as an extra: {tag!r}")
        attributes.setdefault(tag, set()).update(names)
    return tags, attributes


def clean_html(html, *, extra_tags=(), extra_attributes=None):
    """Sanitize rich HTML down to the supported formatting subset.

    ``extra_tags`` (iterable of tag names) and ``extra_attributes``
    (``{tag: iterable of attribute names}``) extend the allowlist for this
    call, but only from the positive lists ``SAFE_EXTRA_TAGS`` /
    ``SAFE_EXTRA_ATTRIBUTES`` plus ``data-*`` attributes. Names are
    lower-cased; any other name raises ``ValueError``, a ``str``/``bytes``
    instead of a collection or a non-mapping raises ``TypeError``. Validated
    first, even for empty ``html``. Attribute values of ``data-*`` (and the
    other extra attributes) are not validated; they are inert only as long as
    the tool's own frontend does not interpret them unsafely.
    """
    tags, attributes = _normalise_extras(extra_tags, extra_attributes)
    if not html:
        return ""
    allowed_tags = ALLOWED_TAGS
    allowed_attributes = ALLOWED_ATTRIBUTES
    if tags or attributes:
        allowed_tags = ALLOWED_TAGS | tags
        allowed_attributes = {t: set(a) for t, a in ALLOWED_ATTRIBUTES.items()}
        for tag, names in attributes.items():
            allowed_attributes.setdefault(tag, set()).update(names)
    return nh3.clean(
        html,
        tags=allowed_tags,
        attributes=allowed_attributes,
        url_schemes=ALLOWED_URL_SCHEMES,
        link_rel="noopener",
        attribute_filter=_attribute_filter,
    )
