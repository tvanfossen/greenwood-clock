"""Resolve every formation reference against Crossref; write refs_resolved.json for review.

Usage: cite_lookup.py OUT.json
Each ref is a Crossref bibliographic query; the top hit is kept with its title, authors, venue,
year and DOI so a person can check that it is the paper the script names.
"""
import json
import sys
import time
import urllib.parse
import urllib.request

REFS = {
    "kolmogorov1937": "Kolmogorov 1937 statistical theory of crystallization of metals",
    "johnson1939": "Johnson Mehl 1939 reaction kinetics in processes of nucleation and growth",
    "avrami1939": "Avrami 1939 kinetics of phase change I general theory",
    "vanderdrift1967": "van der Drift 1967 evolutionary selection a principle governing growth orientation in vapour-deposited layers",
    "jablczynski1923": "Jablczynski 1923 la formation rythmique des precipites anneaux de Liesegang",
    "witten1981": "Witten Sander 1981 diffusion-limited aggregation a kinetic critical phenomenon",
    "bollada2023": "Bollada Jimack Mullis 2023 phase field modelling of hopper crystal growth in alloys",
    "sanders1964": "Sanders 1964 colour of precious opal Nature",
    "goehring2009": "Goehring Mahadevan Morris 2009 nonequilibrium scale selection mechanism for columnar jointing",
    "chopard1991": "Chopard Herrmann Vicsek 1991 structure and growth mechanism of mineral dendrites",
    "kroy2002": "Kroy Sauermann Herrmann 2002 minimal model for sand dunes",
    "douady1992": "Douady Couder 1992 phyllotaxis as a physical self-organized growth process",
    "vogel1979": "Vogel 1979 a better way to construct the sunflower head",
    "cummins2018": "Cummins 2018 a separated vortex ring underlies the flight of the dandelion",
    "liang2011": "Liang Mahadevan 2011 growth geometry and mechanics of a blooming lily",
    "vignolini2015": "Vignolini 2015 the flower of Hibiscus trionum is both visibly and measurably iridescent",
    "ito2018": "Ito 2018 hydrangea blue complex aluminium delphinidin 3-glucoside acylquinic acid Molecules",
    "ito2019": "Ito Aoki Fukushima Yoshida 2019 hydrangea blue sepal cells aluminium Scientific Reports",
    "iben2006": "Iben O'Brien 2006 generating surface crack patterns",
    "runions2005": "Runions 2005 modeling and visualization of leaf venation patterns",
    "ding2020": "Ding Yuan 2020 genetic dissection of a pigment pattern in monkeyflowers Current Biology",
    "kondo2010": "Kondo Miura 2010 reaction-diffusion model as a framework for understanding biological pattern formation",
    "pearson1993": "Pearson 1993 complex patterns in a simple system",
    "granasy2005": "Granasy Pusztai Tegze Warren Douglas 2005 growth and form of spherulites",
    "gravner2009": "Gravner Griffeath 2009 modeling snow-crystal growth a three-dimensional mesoscopic approach",
    "short2005": "Short Baygents Beck Stone Toomey Goldstein 2005 stalactite growth as a free-boundary problem",
    "grotzinger1996": "Grotzinger Rothman 1996 an abiotic model for stromatolite morphogenesis",
    "wang1990": "Wang Merino 1990 self-organizational origin of agates banding fiber twisting composition",
    "goldenfeld2006": "Goldenfeld Chan Veysey 2006 dynamics of precipitation pattern formation at geothermal hot springs",
    "sharon2002": "Sharon Roman Marder Shin Swinney 2002 buckling cascades in free sheets",
}


def lookup(q):
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(
        {"query.bibliographic": q, "rows": 1,
         "select": "DOI,title,container-title,issued,author,volume,page"})
    with urllib.request.urlopen(url, timeout=20) as r:
        it = json.load(r)["message"]["items"]
    if not it:
        return None
    w = it[0]
    return {"doi": w.get("DOI"), "title": (w.get("title") or [""])[0],
            "venue": (w.get("container-title") or [""])[0], "volume": w.get("volume"),
            "page": w.get("page"), "year": w["issued"]["date-parts"][0][0],
            "authors": [a.get("family", "") for a in w.get("author", [])]}


def main():
    out = {}
    for k, q in REFS.items():
        out[k] = {"query": q, "hit": lookup(q)}
        h = out[k]["hit"] or {}
        print(f"{k:16} {h.get('year')} {', '.join(h.get('authors', [])[:3])} | {h.get('title')} | {h.get('venue')} {h.get('volume')} {h.get('page')} | {h.get('doi')}")
        time.sleep(0.3)
    json.dump(out, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
