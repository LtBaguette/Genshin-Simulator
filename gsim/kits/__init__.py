"""Character kits. To add one: write a file here and list it below."""
from .durin import Durin
from .nicole import Nicole
from .odette import Odette
from .prune import Prune
from .varka import Varka

KITS = {kit.name: kit for kit in (Varka, Durin, Prune, Nicole, Odette)}
