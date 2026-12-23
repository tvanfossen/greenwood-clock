# Formation algorithms (Python look-dev kit)

Procedural mineral and flower formations, as rendered for the Greenwood clock's "formations"
animation. Each formation is grown by a published physical, chemical or biological growth model
rather than drawn: every pixel gets an **arrival time** from the model, so the same render
both pictures the finished formation and drives its growth animation. Every render is seeded;
a different seed gives a different formation.

These are the reference ("look-dev") implementations. They favour clarity over speed (NumPy
and Pillow, seconds to minutes per render). The clock itself is getting an on-device C port
(amethyst and sunflower so far).

## Running

```
pip install -r requirements.txt
cd formations
python run.py geode:7 sunflower:3     # name[:seed] ...  -> out/
```

`run.py` writes, per render (`<tag>` = `name_seed`):

| File | Contents |
|---|---|
| `<tag>.png`, `<tag>_rgb.jpg` | the finished formation |
| `<tag>_base.jpg` | the background (shown from the start) |
| `<tag>_u0.jpg` .. `_u4.jpg` | the layers under each pixel, top first, before later layers cover them |
| `<tag>_ta.png` | R: final arrival time, G: background time, B: u0 time |
| `<tag>_tu.png` | u1..u3 times |
| `<tag>_tm.png` | R: colour-shift (burst) weight, G: u4 time |

Times are 255 (first) .. 1 (last), 0 = never. Replaying a render: at growth progress p each
pixel shows the first layer, top-down, whose time has arrived (`reveal.py` does exactly this).

Each module's `render(seed)` returns `(rgba, t, m, base_rgb, t_base, unders, t_unders)` as
NumPy arrays (1024 x 600). The shared kits:

| Module | What it provides |
|---|---|
| `art.py` | Canvas with per-pixel reveal time and burst weight; lighting (Lambert + specular, light `art.L` re-drawn per render); hulls, silhouettes, organ time functions; value noise |
| `geology.py` | JMAK nucleation (Poisson in space and time), impingement, van der Drift competitive growth, Liesegang banding, opal play-of-colour |
| `dla_fast.py` | diffusion-limited aggregation (dendrites) and precipitation maps |
| `frostkit.py` | noise-reduced DLA on a hexagonal lattice (frost, snow) |
| `cracknet.py`, `fieldkit.py` | crack networks (basalt, septarian), cellular fields, blurs, orientation fields |
| `cubes.py` | cubic crystal growth (pyrite, halite, fluorite) |
| `bloom.py` | Douady & Couder phyllotaxis, buds, petal outlines, shaders and shadows |
| `flora.py`, `hibkit.py` | petals and laminae with timed unfolding, leaves, veins, tubes, closed buds |

## Packing for a player

`pack/formation_pack.py SRC_DIR OUT_DIR [--seed N] [--only key,key]` replays a render at 255
time levels and keeps only the pixels that change, sorted by time, plus the finished frame in
each colour variant (YIQ hue turns a "burst" sweeps in). That is the clock's streamed `.fms`
format: a 64-byte header, a bucket table, then 5-byte events (24-bit pixel index + RGB565).
SRC_DIR holds the render files and a `formations.json` (`[{"key", "label", "turns"}]`).

## Formations

| Key | Name | Scientific name | Status | Growth model (refs) |
|---|---|---|---|---|
| `agate` | Agate | Chalcedony, SiO₂ (fortification agate) | kept | jablczynski1923, wang1990 |
| `azurite` | Azurite | Azurite, Cu₃(CO₃)₂(OH)₂ | archived (not shipping) | kolmogorov1937, johnson1939, avrami1939 |
| `basalt` | Columnar basalt | Basalt, columnar jointing | kept | goehring2009 |
| `bismuth` | Bismuth | Bismuth, Bi (hopper crystals) | archived (not shipping) | bollada2023, avrami1939 |
| `celestite` | Celestite geode | Celestine, SrSO₄ | kept | vanderdrift1967, avrami1939 |
| `chrysanthemum` | Chrysanthemum | Chrysanthemum × morifolium | kept | douady1992, vogel1979 |
| `dahlia` | Dahlia | Dahlia pinnata hybrids | kept | douady1992, vogel1979 |
| `dandelion` | Dandelion | Taraxacum officinale | kept | douady1992, vogel1979, cummins2018 |
| `dendagate` | Dendritic agate | Chalcedony, SiO₂, with manganese oxide dendrites | kept | chopard1991, witten1981 |
| `dendrite` | Manganese dendrites | Manganese oxide dendrites on limestone | kept | chopard1991, witten1981 |
| `dunes` | Sand dunes | Aeolian barchan and transverse dunes | archived (not shipping) | kroy2002 |
| `fluorite` | Fluorite | Fluorite, CaF₂ | kept | kolmogorov1937, johnson1939, avrami1939 |
| `garnet` | Garnet | Almandine, Fe₃Al₂(SiO₄)₃ | kept | kolmogorov1937, johnson1939, avrami1939 |
| `geode` | Amethyst geode | Amethyst, SiO₂ (quartz) | kept | avrami1939 |
| `halite` | Halite | Halite, NaCl (hopper cubes) | kept | avrami1939, bollada2023 |
| `hibiscus` | Hibiscus | Hibiscus rosa-sinensis | kept | liang2011, vignolini2015 |
| `hydrangea` | Hydrangea | Hydrangea macrophylla | kept | douady1992, ito2018, ito2019 |
| `labradorite` | Labradorite | Labradorite, (Ca,Na)(Al,Si)₄O₈ | kept | sanders1964, avrami1939 |
| `lapis` | Lapis lazuli | Lazurite, (Na,Ca)₈(AlSiO₄)₆(SO₄,S,Cl)₂ | kept | avrami1939, iben2006 |
| `leaf` | Leaf veins | Leaf venation (open, space colonization) | archived (not shipping) | runions2005 |
| `lily` | Lily | Lilium (Asiatic and tiger lilies) | kept | liang2011 |
| `malachite` | Malachite | Malachite, Cu₂CO₃(OH)₂ | kept | avrami1939, granasy2005, jablczynski1923 |
| `monkeyflower` | Monkeyflower | Erythranthe (Mimulus) guttata and lewisii | kept | ding2020, kondo2010, pearson1993 |
| `obsidian` | Snowflake obsidian | Obsidian with cristobalite spherulites, SiO₂ | archived (not shipping) | avrami1939, granasy2005 |
| `opal` | Opal | Precious opal, SiO₂·nH₂O | kept | sanders1964, avrami1939 |
| `pyrite` | Pyrite | Pyrite, FeS₂ | kept | kolmogorov1937, johnson1939, avrami1939 |
| `quartz` | Quartz | Quartz, SiO₂ (rock crystal) | kept | vanderdrift1967 |
| `rhodochrosite` | Rhodochrosite | Rhodochrosite, MnCO₃ | kept | avrami1939, jablczynski1923 |
| `rose` | Rose | Rosa × hybrida | kept | sharon2002 |
| `roseofsharon` | Rose of Sharon | Hibiscus syriacus | kept | douady1992, liang2011 |
| `sandstone` | Banded sandstone | Sandstone with Liesegang iron-oxide bands | kept | jablczynski1923 |
| `septarian` | Septarian nodule | Septarian concretion, calcite CaCO₃ septa | kept | goehring2009, iben2006 |
| `snowflake` | Snowflakes | Ice Ih, H₂O (snow crystals) | kept | gravner2009 |
| `stalactite` | Stalactites | Calcite stalactites, CaCO₃ | archived (not shipping) | short2005 |
| `stromatolite` | Stromatolite | Stromatolite, laminated carbonate | archived (not shipping) | grotzinger1996 |
| `sunflower` | Sunflower | Helianthus annuus | kept | douady1992, vogel1979 |
| `thunderegg` | Thunder egg | Thunder egg, rhyolite nodule with chalcedony SiO₂ | archived (not shipping) | wang1990, jablczynski1923 |
| `travertine` | Travertine terraces | Travertine, CaCO₃ (rimstone terraces) | archived (not shipping) | goldenfeld2006 |
| `turquoise` | Turquoise | Turquoise, CuAl₆(PO₄)₄(OH)₈·4H₂O | kept | avrami1939 |

"Archived" formations didn't meet the bar visually and are kept for reference only.
`frost.py` (frost ferns on a window pane) is an earlier study, not in the table.

## References

`formation_meta.json` maps each formation to its references; `refs.json` holds them in full
(DOIs checked against Crossref where they exist; `cite_lookup.py` is the lookup tool).

- **avrami1939**: Avrami, M. (1939). Kinetics of phase change. I. General theory. J. Chem. Phys. 7, 1103–1112. https://doi.org/10.1063/1.1750380
- **bollada2023**: Bollada, P. C., P. K. Jimack, and A. M. Mullis (2023). Phase field modelling of hopper crystal growth in alloys. Sci. Rep. 13. https://doi.org/10.1038/s41598-023-38741-2
- **chopard1991**: Chopard, B., H. J. Herrmann, and T. Vicsek (1991). Structure and growth mechanism of mineral dendrites. Nature 353, 409–412. https://doi.org/10.1038/353409a0
- **cummins2018**: Cummins, C., M. Seale, A. Macente, et al. (2018). A separated vortex ring underlies the flight of the dandelion. Nature 562, 414–418. https://doi.org/10.1038/s41586-018-0604-2
- **ding2020**: Ding, B., E. L. Patterson, S. V. Holalu, et al. (2020). Two MYB proteins in a self-organizing activator-inhibitor system produce spotted pigmentation patterns. Curr. Biol. 30, 802–814. https://doi.org/10.1016/j.cub.2019.12.067
- **douady1992**: Douady, S., and Y. Couder (1992). Phyllotaxis as a physical self-organized growth process. Phys. Rev. Lett. 68, 2098–2101. https://doi.org/10.1103/PhysRevLett.68.2098
- **goehring2009**: Goehring, L., L. Mahadevan, and S. W. Morris (2009). Nonequilibrium scale selection mechanism for columnar jointing. PNAS 106, 387–392. https://doi.org/10.1073/pnas.0805132106
- **goldenfeld2006**: Goldenfeld, N., P. Y. Chan, and J. Veysey (2006). Dynamics of precipitation pattern formation at geothermal hot springs. Phys. Rev. Lett. 96, 254501. https://doi.org/10.1103/PhysRevLett.96.254501
- **granasy2005**: Gránásy, L., T. Pusztai, G. Tegze, J. A. Warren, and J. F. Douglas (2005). Growth and form of spherulites. Phys. Rev. E 72, 011605. https://doi.org/10.1103/PhysRevE.72.011605
- **gravner2009**: Gravner, J., and D. Griffeath (2009). Modeling snow-crystal growth: a three-dimensional mesoscopic approach. Phys. Rev. E 79, 011601. https://doi.org/10.1103/PhysRevE.79.011601
- **grotzinger1996**: Grotzinger, J. P., and D. H. Rothman (1996). An abiotic model for stromatolite morphogenesis. Nature 383, 423–425. https://doi.org/10.1038/383423a0
- **iben2006**: Iben, H. N., and J. F. O'Brien (2006). Generating surface crack patterns. Proc. ACM SIGGRAPH/Eurographics Symposium on Computer Animation, 177–185. Journal version: Graphical Models 71 (2009), 198–208. https://doi.org/10.1016/j.gmod.2008.12.005
- **ito2018**: Ito, T., K. Oyama, and K. Yoshida (2018). Direct observation of hydrangea blue-complex composed of 3-O-glucosyldelphinidin, Al3+ and 5-O-acylquinic acid by ESI-mass spectrometry. Molecules 23, 1424. https://doi.org/10.3390/molecules23061424
- **ito2019**: Ito, T., D. Aoki, K. Fukushima, and K. Yoshida (2019). Direct mapping of hydrangea blue-complex in sepal tissues of Hydrangea macrophylla. Sci. Rep. 9. https://doi.org/10.1038/s41598-019-41968-7
- **jablczynski1923**: Jabłczyński, K. (1923). La formation rythmique des précipités: les anneaux de Liesegang. Bull. Soc. Chim. France 33, 1592.
- **johnson1939**: Johnson, W. A., and R. F. Mehl (1939). Reaction kinetics in processes of nucleation and growth. Trans. AIME 135, 416–442.
- **kolmogorov1937**: Kolmogorov, A. N. (1937). On the statistical theory of metal crystallization. Izv. Akad. Nauk SSSR, Ser. Mat. 1(3), 355–359.
- **kondo2010**: Kondo, S., and T. Miura (2010). Reaction-diffusion model as a framework for understanding biological pattern formation. Science 329, 1616–1620. https://doi.org/10.1126/science.1179047
- **kroy2002**: Kroy, K., G. Sauermann, and H. J. Herrmann (2002). Minimal model for sand dunes. Phys. Rev. Lett. 88, 054301. https://doi.org/10.1103/PhysRevLett.88.054301
- **liang2011**: Liang, H., and L. Mahadevan (2011). Growth, geometry, and mechanics of a blooming lily. PNAS 108, 5516–5521. https://doi.org/10.1073/pnas.1007808108
- **pearson1993**: Pearson, J. E. (1993). Complex patterns in a simple system. Science 261, 189–192. https://doi.org/10.1126/science.261.5118.189
- **runions2005**: Runions, A., M. Fuhrer, B. Lane, P. Federl, A.-G. Rolland-Lagan, and P. Prusinkiewicz (2005). Modeling and visualization of leaf venation patterns. ACM Trans. Graph. 24, 702–711. https://doi.org/10.1145/1186822.1073251
- **sanders1964**: Sanders, J. V. (1964). Colour of precious opal. Nature 204, 1151–1153. https://doi.org/10.1038/2041151a0
- **sharon2002**: Sharon, E., B. Roman, M. Marder, G.-S. Shin, and H. L. Swinney (2002). Buckling cascades in free sheets. Nature 419, 579. https://doi.org/10.1038/419579a
- **short2005**: Short, M. B., J. C. Baygents, J. W. Beck, D. A. Stone, R. S. Toomey, and R. E. Goldstein (2005). Stalactite growth as a free-boundary problem: a geometric law and its Platonic ideal. Phys. Rev. Lett. 94, 018501. https://doi.org/10.1103/PhysRevLett.94.018501
- **vanderdrift1967**: van der Drift, A. (1967). Evolutionary selection, a principle governing growth orientation in vapour-deposited layers. Philips Res. Rep. 22, 267–288.
- **vignolini2015**: Vignolini, S., E. Moyroud, T. Hingant, et al. (2015). The flower of Hibiscus trionum is both visibly and measurably iridescent. New Phytol. 205, 97–101. https://doi.org/10.1111/nph.12958
- **vogel1979**: Vogel, H. (1979). A better way to construct the sunflower head. Math. Biosci. 44, 179–189. https://doi.org/10.1016/0025-5564(79)90080-4
- **wang1990**: Wang, Y., and E. Merino (1990). Self-organizational origin of agates: banding, fiber twisting, composition, and dynamic crystallization model. Geochim. Cosmochim. Acta 54, 1627–1638. https://doi.org/10.1016/0016-7037(90)90396-3
- **witten1981**: Witten, T. A., and L. M. Sander (1981). Diffusion-limited aggregation, a kinetic critical phenomenon. Phys. Rev. Lett. 47, 1400–1403. https://doi.org/10.1103/PhysRevLett.47.1400

## Licence

BSD 2-Clause (see `LICENSE`), as for the rest of greenwood-clock.
