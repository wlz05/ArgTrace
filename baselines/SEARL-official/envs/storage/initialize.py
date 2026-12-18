# -*- coding: utf-8 -*-
# ArgTrace: What Must Agents Remember for Stable Argument Binding Across Tool Calls?

from .cache.base import CacheBase
from .persist.base import PersistBase

__all__ = ['CacheBase', 'PersistBase']

CACHE_REGISTRY = {
    'cache': CacheBase,
    'persist': PersistBase
}

# Author: Weiliang Zhu; Other main author: Yaming Lv
# Email: wlzchina05@gmail.com
