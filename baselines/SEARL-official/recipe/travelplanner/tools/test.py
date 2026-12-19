# -*- coding: utf-8 -*-
# ArgTrace: When Ambiguous Tool Calls Reveal a Unique Argument Source

from flight import query_flights

from attraction import query_attractions

from accommodation import query_accommodations

print(query_flights("Houston", "Wichita", "2022-04-04"))

print(query_attractions("Houston"))

print(query_accommodations("Houston"))

# Author: Weiliang Zhu; Other main author: Yaming Lv
# Email: wlzchina05@gmail.com
