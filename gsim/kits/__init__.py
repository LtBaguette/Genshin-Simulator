"""Character kits. To add one: write a file here and list it below."""
from .durin import Durin
from .nicole import Nicole
from .prune import Prune
from .varka import Varka

KITS = {kit.name: kit for kit in (Varka, Durin, Prune, Nicole)}
