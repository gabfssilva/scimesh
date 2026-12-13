"""
Scopus query syntax parser.

Supports:
- TITLE(x), ABS(x), KEY(x), TITLE-ABS(x), TITLE-ABS-KEY(x)
- AUTHOR(x), AUTH(x)
- DOI(x)
- ALL(x), FULL(x) - fulltext
- PUBYEAR = 2020, PUBYEAR > 2020, PUBYEAR < 2020
- AND, OR, AND NOT
- "quoted text" for a phrase
- Parentheses for grouping
"""

import re
from collections.abc import Container
from functools import reduce

from scimesh.exceptions import ParseError

from .combinators import And, CitationRange, Field, Not, Or, Query, YearRange

FIELD_MAP: dict[str, list[str]] = {
    "TITLE": ["title"],
    "ABS": ["abstract"],
    "KEY": ["keyword"],
    "TITLE-ABS": ["title", "abstract"],
    "TITLE-ABS-KEY": ["title", "abstract", "keyword"],
    "AUTHOR": ["author"],
    "AUTH": ["author"],
    "DOI": ["doi"],
    "ALL": ["fulltext"],
    "FULL": ["fulltext"],
}

PLAIN_TEXT_STOPS = frozenset({"AND", "AND NOT", "OR", "(", ")", "PUBYEAR", *FIELD_MAP})

# Field names and operators are whole words, so none is listed here: an
# alternative for one would also match the start of a term such as ANDROID.
TOKEN_PATTERN = re.compile(r'AND NOT(?![^\s()><=])|>=|<=|[()><=]|"[^"]*"|[^\s()><=]+')


def _is_phrase(token: str) -> bool:
    return len(token) >= 2 and token[0] == token[-1] == '"'


def tokenize(query: str) -> list[tuple[str, int]]:
    """Tokens of a Scopus query string, each with its offset in the query.

    A phrase keeps its double quotes, which tell it from a word or an operator.

    Raises:
        ParseError: If a quote is never closed.
    """
    tokens = [(match.group(), match.start()) for match in TOKEN_PATTERN.finditer(query)]
    for token, offset in tokens:
        if token.startswith('"') and not _is_phrase(token):
            raise ParseError("Unterminated quote", offset)
    return tokens


class Parser:
    """Recursive descent parser for Scopus syntax."""

    def __init__(self, tokens: list[tuple[str, int]]):
        self.tokens = [token for token, _ in tokens]
        self.offsets = [offset for _, offset in tokens]
        self.pos = 0

    def peek(self) -> str | None:
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def consume(self) -> str:
        if self.pos >= len(self.tokens):
            raise ParseError("Unexpected end of query")
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def expect(self, expected: str) -> None:
        token = self.consume()
        if token != expected:
            raise self.error(f"Expected '{expected}', got '{token}'", self.pos - 1)

    def error(self, message: str, index: int) -> ParseError:
        """A parse error pointing at the token at ``index``."""
        return ParseError(message, self.offsets[index])

    def consume_int(self, what: str) -> int:
        token = self.consume()
        if not token.isdigit():
            raise self.error(f"Expected {what}, got '{token}'", self.pos - 1)
        return int(token)

    def parse(self) -> Query:
        query = self.parse_or()
        # A term that follows without an operator would otherwise be dropped,
        # and the search would silently run on part of the query.
        if self.pos < len(self.tokens):
            raise self.error(f"Expected AND, OR or end of query, got '{self.peek()}'", self.pos)
        return query

    def parse_or(self) -> Query:
        left = self.parse_and()
        while self.peek() == "OR":
            self.consume()
            right = self.parse_and()
            left = Or(left, right)
        return left

    def parse_and(self) -> Query:
        left = self.parse_unary()
        while self.peek() in ("AND", "AND NOT"):
            op = self.consume()
            right = self.parse_unary()
            if op == "AND NOT":
                left = And(left, Not(right))
            else:
                left = And(left, right)
        return left

    def parse_unary(self) -> Query:
        return self.parse_primary()

    def parse_primary(self) -> Query:
        token = self.peek()

        if token is None:
            raise ParseError("Unexpected end of query")

        if token == "(":
            self.consume()
            expr = self.parse_or()
            self.expect(")")
            return expr

        if token == "PUBYEAR":
            return self.parse_pubyear()

        if token in ("CITEDBY", "CITATIONS"):
            return self.parse_citedby()

        if token in FIELD_MAP:
            return self.parse_field()

        return self.parse_plain_text()

    def parse_field(self) -> Query:
        field_name = self.consume()
        self.expect("(")

        content = self._parse_field_content()
        self.expect(")")

        fields = FIELD_MAP[field_name]
        return self._apply_fields_to_content(content, fields)

    def _parse_field_content(self) -> Query:
        """Parse content inside a field specifier (may contain OR/AND)."""
        return self._parse_field_content_or()

    def _parse_field_content_or(self) -> Query:
        """Parse OR expressions inside field content (lowest precedence)."""
        left = self._parse_field_content_and()
        while self.peek() == "OR":
            self.consume()
            right = self._parse_field_content_and()
            left = Or(left, right)
        return left

    def _parse_field_content_and(self) -> Query:
        """Parse AND expressions inside field content (higher precedence than OR)."""
        left = self._parse_field_content_primary()
        while self.peek() == "AND":
            self.consume()
            right = self._parse_field_content_primary()
            left = And(left, right)
        return left

    def _parse_field_content_primary(self) -> Query:
        """Parse a primary term or grouped expression inside field content."""
        token = self.peek()

        if token == "(":
            self.consume()
            expr = self._parse_field_content_or()
            self.expect(")")
            return expr

        content = self._parse_terms(("AND", "OR", ")"))
        if content is None:
            if token is None:
                raise ParseError("Unexpected end of query")
            raise self.error(f"Expected a term, got '{token}'", self.pos)

        return content

    def _parse_terms(self, stops: Container[str]) -> Query | None:
        """Parse the terms up to a stop token into ``_raw`` placeholders, ANDed.

        Consecutive words are one term and each phrase is its own.
        """
        terms: list[Field] = []
        words: list[str] = []

        def flush_words() -> None:
            if words:
                terms.append(Field("_raw", " ".join(words)))
                words.clear()

        while (token := self.peek()) is not None and token not in stops:
            self.consume()
            if not _is_phrase(token):
                words.append(token)
                continue

            phrase = token[1:-1].strip()
            if not phrase:
                raise self.error("Empty phrase", self.pos - 1)
            flush_words()
            terms.append(Field("_raw", phrase, phrase=True))
        flush_words()

        return reduce(And, terms) if terms else None

    def _apply_fields_to_content(self, content: Query, fields: list[str]) -> Query:
        """Apply field names to a content query with _raw placeholders."""
        match content:
            case Field(field="_raw", value=v, phrase=p):
                return reduce(Or, [Field(f, v, p) for f in fields])
            case Or(left=l, right=r):
                return Or(
                    self._apply_fields_to_content(l, fields),
                    self._apply_fields_to_content(r, fields),
                )
            case And(left=l, right=r):
                return And(
                    self._apply_fields_to_content(l, fields),
                    self._apply_fields_to_content(r, fields),
                )
            case _:
                return content

    def parse_pubyear(self) -> Query:
        self.consume()
        op = self.consume()
        op_index = self.pos - 1
        year_val = self.consume_int("a year")

        if op == "=":
            return YearRange(start=year_val, end=year_val)
        elif op == ">":
            return YearRange(start=year_val + 1, end=None)
        elif op == "<":
            return YearRange(start=None, end=year_val - 1)
        elif op == ">=":
            return YearRange(start=year_val, end=None)
        elif op == "<=":
            return YearRange(start=None, end=year_val)
        else:
            raise self.error(f"Unknown PUBYEAR operator '{op}'", op_index)

    def parse_citedby(self) -> Query:
        self.consume()
        op = self.consume()
        op_index = self.pos - 1
        count_val = self.consume_int("a citation count")

        if op == "=":
            return CitationRange(min=count_val, max=count_val)
        elif op == ">":
            return CitationRange(min=count_val + 1, max=None)
        elif op == "<":
            return CitationRange(min=None, max=count_val - 1)
        elif op == ">=":
            return CitationRange(min=count_val, max=None)
        elif op == "<=":
            return CitationRange(min=None, max=count_val)
        else:
            raise self.error(f"Unknown CITEDBY operator '{op}'", op_index)

    def parse_plain_text(self) -> Query:
        """Parse plain text without field specifier as title + abstract search."""

        content = self._parse_terms(PLAIN_TEXT_STOPS)
        if content is None:
            raise self.error(f"Expected a term, got '{self.peek()}'", self.pos)

        return self._apply_fields_to_content(content, ["title", "abstract"])


def parse(query: str) -> Query:
    """Parse a Scopus query string into a Query AST.

    Raises:
        ParseError: If the query is malformed, with the offset of the offending token.
    """
    return Parser(tokenize(query)).parse()
