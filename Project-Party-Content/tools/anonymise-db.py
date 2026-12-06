"""Scrubs real place names from the SCRATCH database used for the reels (the seed data names Delhi neighbourhoods).
Phase 1 and 2 of the series stay anonymous: no city beyond "India". Usage: python3 tools/anonymise-db.py path/to/content.db"""
import sqlite3, sys
SWAPS = [("South Delhi", "Metro"), ("North Delhi", "Metro"), ("Delhi", "Metro"), ("Gurugram", "Metro"), ("Gurgaon", "Metro"), ("Noida", "Metro"), ("Ghaziabad", "Metro"),
         ("Hauz Khas", "Neighbourhood"), ("Greater Kailash", "Neighbourhood"), ("Lajpat Nagar", "Neighbourhood"), ("Indirapuram", "Neighbourhood"), ("Vasant Kunj", "Neighbourhood"),
         ("North Campus", "Neighbourhood"), ("Defence Colony", "Neighbourhood"), ("Saket", "Neighbourhood"), ("Sector 29", "Neighbourhood"), ("Sector 18", "Neighbourhood")]
con = sqlite3.connect(sys.argv[1]); n = 0
for (t,) in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall():
    cols = [c[1] for c in con.execute(f'pragma table_info("{t}")') if "CHAR" in (c[2] or "").upper() or "TEXT" in (c[2] or "").upper() or "JSON" in (c[2] or "").upper()]
    for c in cols:
        expr = f'"{c}"'
        for a, b in SWAPS: expr = f"replace({expr},'{a}','{b}')"
        try: n += con.execute(f'update "{t}" set "{c}"={expr} where "{c}" is not null and ({" or ".join(f"""\"{c}\" like '%{a}%'""" for a, _ in SWAPS)})').rowcount
        except sqlite3.Error as e: print("skip", t, c, e)
con.commit(); print("anonymised", n, "cells")
