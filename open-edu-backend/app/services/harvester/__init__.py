from typing import Callable, Dict

from app.services.harvester.arxiv import ArxivHarvester
from app.services.harvester.base import Harvester
from app.services.harvester.mediawiki import MediaWikiHarvester
from app.services.harvester.mit_ocw import MitOcwHarvester
from app.services.harvester.openstax import OpenStaxHarvester

HARVESTERS: Dict[str, Callable[[], Harvester]] = {
    "wikipedia": lambda: MediaWikiHarvester(
        "wikipedia", "Wikipedia", "en.wikipedia.org", "article"
    ),
    "wikibooks": lambda: MediaWikiHarvester(
        "wikibooks", "Wikibooks", "en.wikibooks.org", "document"
    ),
    "wikiversity": lambda: MediaWikiHarvester(
        "wikiversity", "Wikiversity", "en.wikiversity.org", "course"
    ),
    "openstax": OpenStaxHarvester,
    "arxiv": ArxivHarvester,
    "mit_ocw": MitOcwHarvester,
}
