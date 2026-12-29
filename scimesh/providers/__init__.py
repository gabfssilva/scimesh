from .arxiv import Arxiv
from .base import Provider
from .core import Core
from .crossref import Crossref
from .dblp import Dblp
from .europepmc import EuropePMC
from .openalex import OpenAlex
from .opencitations import OpenCitations
from .scopus import Scopus
from .semantic_scholar import SemanticScholar

REGISTRY: dict[str, type[Provider]] = {
    "arxiv": Arxiv,
    "core": Core,
    "crossref": Crossref,
    "dblp": Dblp,
    "europepmc": EuropePMC,
    "openalex": OpenAlex,
    "opencitations": OpenCitations,
    "scopus": Scopus,
    "semantic_scholar": SemanticScholar,
}


def create(name: str) -> Provider:
    """Instantiate a provider by name.

    Raises:
        ValueError: If the name is not a known provider.
    """
    if name not in REGISTRY:
        raise ValueError(f"Unknown provider: {name}. Available: {', '.join(REGISTRY)}")
    return REGISTRY[name]()


__all__ = [
    "Arxiv",
    "Core",
    "Crossref",
    "Dblp",
    "EuropePMC",
    "OpenAlex",
    "OpenCitations",
    "Provider",
    "REGISTRY",
    "Scopus",
    "SemanticScholar",
    "create",
]
