# tests/test_parser.py
import pytest

from scimesh.exceptions import ParseError
from scimesh.query.combinators import And, CitationRange, Field, Not, Or, YearRange
from scimesh.query.parser import parse


def test_parse_simple_title():
    q = parse("TITLE(transformer)")
    assert q == Field("title", "transformer")


def test_parse_title_abs_key():
    q = parse("TITLE-ABS-KEY(machine learning)")
    assert isinstance(q, Or)
    # Should expand to title OR abstract OR keyword


def test_parse_author():
    q = parse("AUTHOR(Bengio)")
    assert q == Field("author", "Bengio")


def test_parse_and():
    q = parse("TITLE(transformer) AND AUTHOR(Vaswani)")
    assert isinstance(q, And)
    assert q.left == Field("title", "transformer")
    assert q.right == Field("author", "Vaswani")


def test_parse_or():
    q = parse("TITLE(BERT) OR TITLE(GPT)")
    assert isinstance(q, Or)


def test_parse_and_not():
    q = parse("TITLE(neural) AND NOT AUTHOR(Smith)")
    assert isinstance(q, And)
    assert isinstance(q.right, Not)


def test_parse_pubyear_equals():
    q = parse("PUBYEAR = 2020")
    assert q == YearRange(start=2020, end=2020)


def test_parse_pubyear_greater():
    q = parse("PUBYEAR > 2020")
    assert q == YearRange(start=2021, end=None)


def test_parse_pubyear_less():
    q = parse("PUBYEAR < 2020")
    assert q == YearRange(start=None, end=2019)


def test_parse_pubyear_greater_equal():
    q = parse("PUBYEAR >= 2020")
    assert q == YearRange(start=2020, end=None)


def test_parse_pubyear_less_equal():
    q = parse("PUBYEAR <= 2020")
    assert q == YearRange(start=None, end=2020)


def test_parse_complex_query():
    q = parse("TITLE-ABS-KEY(deep learning) AND AUTHOR(Hinton) AND PUBYEAR > 2015")
    assert isinstance(q, And)


def test_parse_with_parentheses():
    q = parse("(TITLE(A) OR TITLE(B)) AND AUTHOR(C)")
    assert isinstance(q, And)
    assert isinstance(q.left, Or)


def test_parse_all_fulltext():
    q = parse("ALL(attention mechanism)")
    assert q == Field("fulltext", "attention mechanism")


def test_parse_plain_text():
    """Plain text without field specifier searches title and abstract."""
    q = parse("transformers")
    assert isinstance(q, Or)
    assert q.left == Field("title", "transformers")
    assert q.right == Field("abstract", "transformers")


def test_parse_plain_text_multi_word():
    """Multi-word plain text."""
    q = parse("attention mechanism")
    assert isinstance(q, Or)
    assert q.left == Field("title", "attention mechanism")
    assert q.right == Field("abstract", "attention mechanism")


def test_parse_plain_text_with_and():
    """Plain text combined with field specifier."""
    q = parse("transformers AND AUTHOR(Vaswani)")
    assert isinstance(q, And)
    assert isinstance(q.left, Or)  # title OR abstract
    assert q.right == Field("author", "Vaswani")


def test_parse_plain_text_with_year():
    """Plain text with year filter."""
    q = parse("deep learning AND PUBYEAR > 2020")
    assert isinstance(q, And)
    assert isinstance(q.left, Or)  # title OR abstract
    assert q.right == YearRange(start=2021, end=None)


def test_parse_title_with_or_inside():
    """TITLE with OR inside should expand to OR of Fields."""
    q = parse('TITLE("deep learning" OR "neural network")')
    assert isinstance(q, Or)
    assert q.left == Field("title", "deep learning", phrase=True)
    assert q.right == Field("title", "neural network", phrase=True)


def test_parse_title_abs_with_or_inside():
    """TITLE-ABS with OR inside should expand properly.

    TITLE-ABS("a" OR "b") should become:
    Or(
        Or(Field(title, "a"), Field(abstract, "a")),
        Or(Field(title, "b"), Field(abstract, "b"))
    )
    """
    q = parse('TITLE-ABS("deep learning" OR imputation)')
    assert isinstance(q, Or)
    # Left side: TITLE-ABS("deep learning")
    assert isinstance(q.left, Or)
    assert q.left.left == Field("title", "deep learning", phrase=True)
    assert q.left.right == Field("abstract", "deep learning", phrase=True)
    # Right side: TITLE-ABS(imputation)
    assert isinstance(q.right, Or)
    assert q.right.left == Field("title", "imputation")
    assert q.right.right == Field("abstract", "imputation")


def test_parse_title_abs_with_multiple_or_inside():
    """TITLE-ABS with multiple OR terms."""
    q = parse("TITLE-ABS(a OR b OR c)")
    # Should be: Or(Or(TITLE-ABS(a), TITLE-ABS(b)), TITLE-ABS(c))
    assert isinstance(q, Or)
    # The structure is left-associative: ((a OR b) OR c)


def test_parse_complex_query_with_or_inside_title_abs():
    """Complex query with OR inside TITLE-ABS and AND between clauses."""
    query = (
        'TITLE-ABS("deep learning" OR "neural network") '
        "AND TITLE-ABS(imputation) AND PUBYEAR > 2019"
    )
    q = parse(query)
    assert isinstance(q, And)
    # Should have year range on the right
    assert q.right == YearRange(start=2020, end=None)


# Tests for CITEDBY/CITATIONS


def test_parse_citedby_equals():
    q = parse("CITEDBY = 100")
    assert q == CitationRange(min=100, max=100)


def test_parse_citedby_greater():
    q = parse("CITEDBY > 50")
    assert q == CitationRange(min=51, max=None)


def test_parse_citedby_greater_equal():
    q = parse("CITEDBY >= 100")
    assert q == CitationRange(min=100, max=None)


def test_parse_citedby_less():
    q = parse("CITEDBY < 100")
    assert q == CitationRange(min=None, max=99)


def test_parse_citedby_less_equal():
    q = parse("CITEDBY <= 100")
    assert q == CitationRange(min=None, max=100)


def test_parse_citations_alias():
    """CITATIONS should work as alias for CITEDBY."""
    q = parse("CITATIONS >= 50")
    assert q == CitationRange(min=50, max=None)


def test_parse_citedby_with_title():
    q = parse("TITLE(deep learning) AND CITEDBY >= 100")
    assert isinstance(q, And)
    assert q.left == Field("title", "deep learning")
    assert q.right == CitationRange(min=100, max=None)


def test_parse_citedby_with_pubyear():
    q = parse("TITLE(ml) AND PUBYEAR > 2020 AND CITEDBY >= 50")
    assert isinstance(q, And)


# Tests for AND inside field operators


def test_parse_title_with_and_inside():
    """TITLE with AND inside should expand to AND of Fields."""
    q = parse('TITLE("imputation" AND "tabular")')
    assert isinstance(q, And)
    assert q.left == Field("title", "imputation", phrase=True)
    assert q.right == Field("title", "tabular", phrase=True)


def test_parse_title_with_multiple_and_inside():
    """TITLE with multiple AND terms."""
    q = parse("TITLE(a AND b AND c)")
    # Should be: And(And(Field(title, a), Field(title, b)), Field(title, c))
    assert isinstance(q, And)
    assert isinstance(q.left, And)
    assert q.left.left == Field("title", "a")
    assert q.left.right == Field("title", "b")
    assert q.right == Field("title", "c")


def test_parse_title_abs_with_and_inside():
    """TITLE-ABS with AND inside should expand properly.

    TITLE-ABS("a" AND "b") should become:
    And(
        Or(Field(title, "a"), Field(abstract, "a")),
        Or(Field(title, "b"), Field(abstract, "b"))
    )
    """
    q = parse('TITLE-ABS("imputation" AND "tabular")')
    assert isinstance(q, And)
    # Left side: TITLE-ABS("imputation")
    assert isinstance(q.left, Or)
    assert q.left.left == Field("title", "imputation", phrase=True)
    assert q.left.right == Field("abstract", "imputation", phrase=True)
    # Right side: TITLE-ABS("tabular")
    assert isinstance(q.right, Or)
    assert q.right.left == Field("title", "tabular", phrase=True)
    assert q.right.right == Field("abstract", "tabular", phrase=True)


def test_parse_title_with_and_and_or_inside():
    """TITLE with mixed AND and OR inside - AND has higher precedence."""
    q = parse('TITLE("a" OR "b" AND "c")')
    # Should be: Or(Field(title, a), And(Field(title, b), Field(title, c)))
    assert isinstance(q, Or)
    assert q.left == Field("title", "a", phrase=True)
    assert isinstance(q.right, And)
    assert q.right.left == Field("title", "b", phrase=True)
    assert q.right.right == Field("title", "c", phrase=True)


def test_parse_title_with_parentheses_inside():
    """TITLE with parentheses inside for grouping."""
    q = parse('TITLE(("a" OR "b") AND "c")')
    # Should be: And(Or(Field(title, a), Field(title, b)), Field(title, c))
    assert isinstance(q, And)
    assert isinstance(q.left, Or)
    assert q.left.left == Field("title", "a", phrase=True)
    assert q.left.right == Field("title", "b", phrase=True)
    assert q.right == Field("title", "c", phrase=True)


def test_quoted_text_is_a_phrase():
    assert parse('TITLE("data distribution")') == Field("title", "data distribution", phrase=True)


def test_unquoted_words_are_not_a_phrase():
    assert parse("TITLE(data distribution)") == Field("title", "data distribution")


def test_words_and_phrases_in_one_field_are_anded():
    q = parse('TITLE(imputation "missing data" benchmark comparison)')

    assert q == And(
        And(Field("title", "imputation"), Field("title", "missing data", phrase=True)),
        Field("title", "benchmark comparison"),
    )


def test_quoted_plain_text_is_a_phrase():
    q = parse('"attention mechanism"')

    assert q == Or(
        Field("title", "attention mechanism", phrase=True),
        Field("abstract", "attention mechanism", phrase=True),
    )


def test_a_quoted_operator_is_a_term():
    assert parse('TITLE("AND")') == Field("title", "AND", phrase=True)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("DOI(10.3389/fdata.2021.693674)", Field("doi", "10.3389/fdata.2021.693674")),
        ("TITLE(3D imputation)", Field("title", "3D imputation")),
        ("TITLE(ANDROID)", Field("title", "ANDROID")),
        ("TITLE(ORCA)", Field("title", "ORCA")),
        ("TITLE(KEYNOTE)", Field("title", "KEYNOTE")),
        ("PUBYEAR>=2020", YearRange(start=2020, end=None)),
    ],
)
def test_a_term_is_one_token(query, expected):
    assert parse(query) == expected


@pytest.mark.parametrize("query", ["", "TITLE(unclosed", "TITLE(", "TITLE(a) AND", "PUBYEAR >"])
def test_unterminated_query_is_a_parse_error(query):
    with pytest.raises(ParseError, match="Unexpected end of query"):
        parse(query)


@pytest.mark.parametrize(
    ("query", "message", "position"),
    [
        ("TITLE(a) TITLE(b)", "Expected AND, OR or end of query, got 'TITLE'", 9),
        ("TITLE(a) )", "Expected AND, OR or end of query, got ')'", 9),
        ("transformers (survey)", "Expected AND, OR or end of query, got '('", 13),
        ("TITLE a", "Expected '(', got 'a'", 6),
        ("TITLE()", "Expected a term, got ')'", 6),
        ("TITLE(a) AND )", "Expected a term, got ')'", 13),
        ("PUBYEAR > abc", "Expected a year, got 'abc'", 10),
        ("CITEDBY >= many", "Expected a citation count, got 'many'", 11),
        ("PUBYEAR AND 2020", "Unknown PUBYEAR operator 'AND'", 8),
        ('TITLE("missing data)', "Unterminated quote", 6),
        ('TITLE("")', "Empty phrase", 6),
    ],
)
def test_malformed_query_names_the_offending_token(query, message, position):
    with pytest.raises(ParseError) as error:
        parse(query)

    assert str(error.value) == f"{message} at position {position}"
    assert error.value.position == position
