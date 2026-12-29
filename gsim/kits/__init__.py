"""Character kits. To add one: write a file here and list it below."""
from .durin import Durin
from .furina import Furina
from .hutao import HuTao
from .lanyan import LanYan
from .mona import Mona
from .nicole import Nicole
from .odette import Odette
from .pingmo import Pingmo
from .prune import Prune
from .varka import Varka
from .xilonen import Xilonen
from .yelan import Yelan
from .zhongli import Zhongli

KITS = {kit.name: kit for kit in (Varka, Durin, Prune, Nicole, Odette, HuTao, Yelan, Mona, Zhongli,
                                  Pingmo, Furina, Xilonen, LanYan)}
